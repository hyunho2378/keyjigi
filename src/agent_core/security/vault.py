"""비밀값 보관소. 키는 이름표(label)로만 부르고, 값은 쓰는 순간에만 꺼낸다.

- 기본 저장소는 macOS 키체인(`security` 명령)이다. 값은 명령 인자가 아닌 표준 입력(`security -i`)으로 넘겨
  프로세스 목록(ps)에 나타나지 않는다(kingfisher docs/REVOCATION_PROVIDERS.md:69-71 의 인자 노출 주의를 따름).
- 키체인을 쓸 수 없으면(macOS 아님, 샌드박스, 잠김) 권한 0600 파일(폴더 0700)로 대신한다.
- 등록부(keys.json, 0600)에는 이름표, 제공사, 지문(SHA256), 끝 4자리, 소유 확인만 남는다. 값은 없다.
- 꺼낸 값은 SecretValue(bytearray)에 담기고, with 블록이 끝나면 0으로 덮어쓴다. repr 과 str 은 가린 표기다.
"""
from __future__ import annotations

import json
import os
import re
import shutil
# 키체인 명령(security)만 고정 인자로 부른다
import subprocess  # nosec B404
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .detect import fingerprint

SERVICE = "keyjigi"
LABEL_RX = re.compile(r"^[a-z0-9][a-z0-9._-]{1,62}$")
VALUE_RX = re.compile(r"^[A-Za-z0-9._\-]{16,512}$")
PROVIDERS = ("openai", "anthropic", "google")


class VaultError(Exception):
    pass


class SecretValue:
    """비밀값 1개. 값은 bytearray 로만 들고 있고, 쓰고 나면 0으로 덮는다."""

    __slots__ = ("_buf", "label")

    def __init__(self, buf: bytearray, label: str = ""):
        self._buf, self.label = buf, label

    def reveal(self) -> str:
        if not self._buf:
            raise VaultError("이미 지운 값")
        return self._buf.decode()

    @property
    def fingerprint(self) -> str:
        return fingerprint(self._buf)

    def wipe(self) -> None:
        for i in range(len(self._buf)):
            self._buf[i] = 0
        self._buf = bytearray()

    def __enter__(self) -> "SecretValue":
        return self

    def __exit__(self, *exc) -> None:
        self.wipe()

    def __repr__(self) -> str:
        return f"SecretValue(label={self.label!r}, value=***)"

    __str__ = __repr__

    def __reduce__(self):
        raise TypeError("SecretValue 는 직렬화하지 않는다")


@dataclass
class KeyRecord:
    label: str
    provider: str
    fingerprint_sha256: str
    last4: str
    backend: str
    owner_confirmed: bool
    created_at: str
    origin: str = "user_registered"   # user_registered 만 생존 검증 대상이다(발견된 남의 키는 등록하지 않는다)


def _write_private(path: Path, data: bytes) -> None:
    """0600 으로 만든 임시 파일에 쓰고 원자적으로 바꾼다(쓰는 중 다른 권한으로 보이는 순간이 없다)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


class FileBackend:
    name = "file0600"

    def __init__(self, root: Path):
        self.root = Path(root)

    def _p(self, label: str) -> Path:
        return self.root / f"{label}.secret"

    def available(self) -> bool:
        return True

    def put(self, label: str, value: bytearray) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)  # nosemgrep  디렉터리 0700(소유자만)
        _write_private(self._p(label), bytes(value))

    def get(self, label: str) -> bytearray:
        p = self._p(label)
        if not p.exists():
            raise VaultError(f"없는 이름표 {label}")
        mode = p.stat().st_mode & 0o777
        if mode & 0o077:
            raise VaultError(f"{label} 파일 권한 {oct(mode)} 이 0600 보다 넓다")
        return bytearray(p.read_bytes())

    def delete(self, label: str) -> None:
        p = self._p(label)
        if p.exists():
            size = p.stat().st_size
            with open(p, "r+b") as f:  # 지우기 전에 덮어쓴다
                f.write(b"\0" * size)
                f.flush()
                os.fsync(f.fileno())
            p.unlink()


def _run_security(args: list[str], stdin: bytes | None = None) -> subprocess.CompletedProcess:
    exe = shutil.which("security") or "/usr/bin/security"
    # 고정 실행 파일(security)과 고정 하위 명령만. 값은 stdin 으로만 넘긴다
    return subprocess.run([exe, *args], input=stdin, capture_output=True, timeout=15, check=False)  # nosec B603 # nosemgrep


class KeychainBackend:
    """macOS 키체인. 값은 `security -i` 의 표준 입력으로만 넘긴다."""
    name = "keychain"

    def __init__(self, service: str = SERVICE, keychain: str | None = None, runner=_run_security):
        self.service, self.keychain, self.run = service, keychain, runner
        self._ok: bool | None = None

    def _kc(self) -> list[str]:
        return [self.keychain] if self.keychain else []

    def available(self) -> bool:
        if self._ok is None:
            if sys.platform != "darwin" and self.run is _run_security:
                self._ok = False
            else:
                probe = bytearray(b"keyjigi-probe-" + os.urandom(6).hex().encode())
                try:
                    self.put("__probe__", probe)
                    got = self.get("__probe__")
                    self._ok = got == probe
                    self.delete("__probe__")
                except (VaultError, OSError, subprocess.SubprocessError):
                    self._ok = False
        return self._ok

    def put(self, label: str, value: bytearray) -> None:
        if not VALUE_RX.match(value.decode(errors="replace")):
            raise VaultError("키체인에 넣을 수 없는 글자가 있다")
        kc = f' "{self.keychain}"' if self.keychain else ""
        line = bytearray(f'add-generic-password -U -s "{self.service}" -a "{label}" -w "'.encode())
        line += value + f'"{kc}\n'.encode()
        try:
            cp = self.run(["-i"], stdin=bytes(line))
        finally:
            for i in range(len(line)):
                line[i] = 0
        if cp.returncode != 0 or b"returned" in (cp.stderr or b""):
            raise VaultError("키체인 저장 실패")

    def get(self, label: str) -> bytearray:
        cp = self.run(["find-generic-password", "-s", self.service, "-a", label, "-w", *self._kc()])
        if cp.returncode != 0:
            raise VaultError(f"키체인에 없는 이름표 {label}")
        out = bytearray(cp.stdout)
        while out and out[-1:] in (b"\n", b"\r"):
            out.pop()
        return out

    def delete(self, label: str) -> None:
        self.run(["delete-generic-password", "-s", self.service, "-a", label, *self._kc()])


class Vault:
    """이름표로만 부르는 키 보관소."""

    def __init__(self, root: Path, backend=None):
        self.root = Path(root)
        self.registry_path = self.root / "keys.json"
        self._backend = backend

    @property
    def backend(self):
        """첫 사용 때 고른다: KEYJIGI_VAULT=auto|keychain 이고 키체인이 동작하면 키체인, 아니면 0600 파일."""
        if self._backend is None:
            want = os.getenv("KEYJIGI_VAULT", "auto")
            kc = KeychainBackend()
            self._backend = kc if want in ("auto", "keychain") and kc.available() else FileBackend(self.root / "secrets")
        return self._backend

    # ----- 등록부 -----
    def _load(self) -> dict:
        if not self.registry_path.exists():
            return {}
        return json.loads(self.registry_path.read_text(encoding="utf-8"))

    def _save(self, reg: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)  # nosemgrep  디렉터리 0700(소유자만)
        _write_private(self.registry_path, json.dumps(reg, ensure_ascii=False, indent=2).encode())

    def records(self) -> list[KeyRecord]:
        return [KeyRecord(**r) for r in self._load().values()]

    def record(self, label: str) -> KeyRecord:
        r = self._load().get(label)
        if not r:
            raise VaultError(f"등록되지 않은 이름표 {label}")
        return KeyRecord(**r)

    # ----- 등록, 꺼내기, 지우기 -----
    def add(self, label: str, provider: str, value: bytearray, *, owner_confirmed: bool) -> KeyRecord:
        """사용자가 자기 키라고 확인한 값만 등록한다. 넘겨받은 bytearray 는 저장 뒤 0으로 덮는다."""
        try:
            if not owner_confirmed:
                raise VaultError("자기 키 확인(owner_confirmed) 없이 등록하지 않는다")
            if not LABEL_RX.match(label):
                raise VaultError("이름표는 소문자, 숫자, 점, 밑줄, 붙임표 2~63자")
            if provider not in PROVIDERS:
                raise VaultError(f"제공사는 {PROVIDERS} 중 하나")
            if not VALUE_RX.match(value.decode(errors="replace")):
                raise VaultError("키 형식이 아니다")
            self.backend.put(label, value)
            rec = KeyRecord(label=label, provider=provider, fingerprint_sha256=fingerprint(value),
                            last4=value[-4:].decode(), backend=self.backend.name, owner_confirmed=True,
                            created_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
            reg = self._load()
            reg[label] = asdict(rec)
            self._save(reg)
            return rec
        finally:
            for i in range(len(value)):
                value[i] = 0

    def get(self, label: str) -> SecretValue:
        rec = self.record(label)
        backend = self.backend if rec.backend == self.backend.name else (
            FileBackend(self.root / "secrets") if rec.backend == FileBackend.name else KeychainBackend())
        buf = backend.get(label)
        if fingerprint(buf) != rec.fingerprint_sha256:
            for i in range(len(buf)):
                buf[i] = 0
            raise VaultError(f"{label} 값이 등록 지문과 다르다")
        return SecretValue(buf, label)

    def delete(self, label: str) -> None:
        self.backend.delete(label)
        reg = self._load()
        reg.pop(label, None)
        self._save(reg)

    def owns_fingerprint(self, fp: str) -> str | None:
        """지문이 등록된 내 키면 이름표를, 아니면 None. 발견된 값이 내 키인지 가를 때 값 없이 지문만 쓴다."""
        for r in self.records():
            if r.fingerprint_sha256 == fp and r.owner_confirmed:
                return r.label
        return None


def read_env_file_value(path: Path, var: str) -> bytearray:
    """KEY=VALUE 파일에서 값 1개를 bytearray 로 읽는다. 파일 권한이 0600 보다 넓으면 거절한다."""
    p = Path(path).expanduser()
    mode = p.stat().st_mode & 0o777
    if mode & 0o077:
        raise VaultError(f"{p.name} 권한 {oct(mode)} 이 0600 보다 넓다")
    raw = bytearray(p.read_bytes())
    try:
        for line in bytes(raw).splitlines():
            k, sep, v = line.partition(b"=")
            if sep and k.strip().decode() == var:
                return bytearray(v.strip().strip(b"'\""))
        raise VaultError(f"{var} 없음")
    finally:
        for i in range(len(raw)):
            raw[i] = 0
