"""비밀값 보관: 이름표 참조, 0600 파일, 키체인 표준 입력, 메모리 수명, 환경변수 노출 점검."""
from __future__ import annotations

import os
import pickle
import stat
import subprocess
from types import SimpleNamespace

import pytest

from sechelp import fake_key, write_env
from agent_core.security.envaudit import audit_env, audit_files, child_env
from agent_core.security.vault import FileBackend, KeychainBackend, SecretValue, Vault, VaultError, read_env_file_value


def _vault(tmp_path):
    return Vault(tmp_path / "vault", backend=FileBackend(tmp_path / "vault" / "secrets"))


def test_file_backend_modes_and_label_only(tmp_path):
    v = _vault(tmp_path)
    key = fake_key()
    rec = v.add("anth-me", "anthropic", bytearray(key.encode()), owner_confirmed=True)
    sec = tmp_path / "vault" / "secrets" / "anth-me.secret"
    assert stat.S_IMODE(sec.stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "vault" / "secrets").stat().st_mode) == 0o700
    assert stat.S_IMODE(v.registry_path.stat().st_mode) == 0o600
    assert key not in v.registry_path.read_text()  # 등록부에는 지문과 끝 4자리만
    assert rec.last4 == key[-4:] and len(rec.fingerprint_sha256) == 64
    with v.get("anth-me") as sv:
        assert sv.reveal() == key


def test_registration_requires_owner_and_valid_label(tmp_path):
    v = _vault(tmp_path)
    with pytest.raises(VaultError):
        v.add("found-key", "anthropic", bytearray(fake_key().encode()), owner_confirmed=False)
    with pytest.raises(VaultError):
        v.add("../etc/passwd", "anthropic", bytearray(fake_key().encode()), owner_confirmed=True)
    with pytest.raises(VaultError):
        v.add("ok-label", "aws", bytearray(fake_key().encode()), owner_confirmed=True)
    with pytest.raises(VaultError):
        v.get("never-registered")


def test_input_buffer_is_wiped_after_add(tmp_path):
    v = _vault(tmp_path)
    buf = bytearray(fake_key().encode())
    v.add("wipe-me", "anthropic", buf, owner_confirmed=True)
    assert set(buf) == {0}


def test_secret_value_lifetime_and_repr():
    key = fake_key()
    sv = SecretValue(bytearray(key.encode()), "x")
    assert key not in repr(sv) and key not in str(sv) and "***" in repr(sv)
    with pytest.raises(TypeError):
        pickle.dumps(sv)
    buf = sv._buf
    with sv:
        assert sv.reveal() == key
    assert set(buf) == {0}
    with pytest.raises(VaultError):
        sv.reveal()


def test_tampered_file_is_rejected(tmp_path):
    v = _vault(tmp_path)
    v.add("tamper", "anthropic", bytearray(fake_key().encode()), owner_confirmed=True)
    p = tmp_path / "vault" / "secrets" / "tamper.secret"
    p.write_bytes(fake_key().encode())
    with pytest.raises(VaultError):
        v.get("tamper")
    os.chmod(p, 0o644)
    with pytest.raises(VaultError):
        FileBackend(tmp_path / "vault" / "secrets").get("tamper")


def test_delete_overwrites_and_unregisters(tmp_path):
    v = _vault(tmp_path)
    v.add("gone", "openai", bytearray(fake_key("openai").encode()), owner_confirmed=True)
    v.delete("gone")
    assert not (tmp_path / "vault" / "secrets" / "gone.secret").exists()
    assert v.records() == []


def test_env_file_reader_refuses_wide_permissions(tmp_path):
    key = fake_key()
    p = write_env(tmp_path / "k.env", "ANTHROPIC_API_KEY", key)
    assert bytes(read_env_file_value(p, "ANTHROPIC_API_KEY")).decode() == key
    os.chmod(p, 0o644)
    with pytest.raises(VaultError):
        read_env_file_value(p, "ANTHROPIC_API_KEY")


def test_keychain_value_never_in_argv():
    """키체인 저장은 값을 명령 인자가 아닌 표준 입력으로만 넘긴다(ps 에 보이지 않는다)."""
    key = fake_key()
    calls = []
    store: dict = {}

    def runner(args, stdin=None):
        calls.append({"args": list(args), "stdin": stdin})
        if args[0] == "-i":
            store["v"] = stdin.split(b' -w "')[1].split(b'"')[0]
            return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        if args[0] == "find-generic-password":
            return SimpleNamespace(returncode=0, stdout=store["v"] + b"\n", stderr=b"")
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
    kc = KeychainBackend(runner=runner)
    kc.put("anth-me", bytearray(key.encode()))
    assert bytes(kc.get("anth-me")).decode() == key
    assert all(key not in " ".join(c["args"]) for c in calls)
    assert key.encode() in calls[0]["stdin"]


def test_keychain_unavailable_falls_back_to_file(tmp_path, monkeypatch):
    def failing(args, stdin=None):
        return SimpleNamespace(returncode=1, stdout=b"", stderr=b"add-generic-password: returned 100001")
    monkeypatch.setenv("KEYJIGI_VAULT", "auto")
    import agent_core.security.vault as vmod
    monkeypatch.setattr(vmod, "_run_security", failing)
    monkeypatch.setattr(vmod.KeychainBackend.__init__, "__defaults__", (vmod.SERVICE, None, failing))
    v = Vault(tmp_path / "v")
    assert v.backend.name == "file0600"


def test_env_audit_reports_names_not_values():
    key = fake_key("openai")
    env = {"OPENAI_API_KEY": key, "PATH": "/usr/bin", "MY_TOKEN": "abcd" + "efgh" + "1234" + "5678", "HOME": "/Users/x",
           "NOTES": f"copy {key}"}
    rep = audit_env(env)
    names = {r["name"]: r["kind"] for r in rep}
    assert names == {"OPENAI_API_KEY": "secret_value", "MY_TOKEN": "secret_name", "NOTES": "secret_value"}
    assert key not in repr(rep)
    kid = child_env(env)
    assert set(kid) == {"PATH", "HOME"}


def test_file_permission_audit(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_text("x")
    b.write_text("y")
    os.chmod(a, 0o600)
    os.chmod(b, 0o644)
    assert [r["path"] for r in audit_files([a, b])] == [str(b)]


def test_git_connector_child_env_has_no_secrets(monkeypatch, tmp_path):
    from agent_core.live.connectors import git_commits
    key = fake_key()
    monkeypatch.setenv("ANTHROPIC_API_KEY", key)
    seen = {}
    real = subprocess.run

    def spy(cmd, **kw):
        seen["env"] = kw.get("env")
        return real(cmd, **kw)
    monkeypatch.setattr(git_commits.subprocess, "run", spy)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    git_commits._git(tmp_path, "status", "--short")
    assert seen["env"] is not None and "ANTHROPIC_API_KEY" not in seen["env"] and key not in repr(seen["env"])
