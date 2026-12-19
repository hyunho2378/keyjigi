"""보안 명령: python -m agent_core.security <명령>

  add-key       --label L --provider P --env-file F [--var V] --mine   키 파일에서 값을 읽어 보관소에 등록(값은 출력하지 않는다)
  keys                                                                  등록한 이름표 목록(지문 앞 12자리, 끝 4자리)
  verify        --label L                                               생존 3상태 검증(읽기 전용, 비용 0 엔드포인트)
  revoke-record --label L --accepted 0|1 [--status N]                   제공사 폐기 요청 결과 기록(1단계)
  revoke-confirm --label L [--attempts N] [--interval S]                재검증으로 실제 죽음 확인(2단계)
  remove-key    --label L                                               보관소에서 지우기
  rotate-token                                                          로컬 API 토큰 회전(새 값은 0600 파일에만)
  env-audit                                                             환경변수 노출과 비밀 파일 권한 점검
  plain-scan    --label L PATH...                                       등록한 키 평문이 파일에 남았는지 찾기(건수만 출력)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .envaudit import audit_env, audit_files
from .http_guard import TokenManager
from .liveness import LivenessChecker, result_dict
from .state import SecurityDB
from .vault import Vault, VaultError, read_env_file_value


def _state_dir(a) -> Path:
    if a.state_dir:
        return Path(a.state_dir)
    from ..live.runtime import load_config
    return load_config(None)["state_dir"]


def _out(x) -> None:
    print(json.dumps(x, ensure_ascii=False, indent=2, default=str))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m agent_core.security")
    ap.add_argument("--state-dir")
    ap.add_argument("--vault-dir")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add-key")
    s.add_argument("--label", required=True)
    s.add_argument("--provider", required=True)
    s.add_argument("--env-file", required=True)
    s.add_argument("--var")
    s.add_argument("--mine", action="store_true", help="내 키임을 확인한다(없으면 등록하지 않는다)")
    sub.add_parser("keys")
    for name in ("verify", "remove-key"):
        sub.add_parser(name).add_argument("--label", required=True)
    s = sub.add_parser("revoke-record")
    s.add_argument("--label", required=True)
    s.add_argument("--accepted", type=int, choices=(0, 1), required=True)
    s.add_argument("--status", type=int)
    s = sub.add_parser("revoke-confirm")
    s.add_argument("--label", required=True)
    s.add_argument("--attempts", type=int, default=3)
    s.add_argument("--interval", type=float, default=20.0)
    sub.add_parser("rotate-token")
    sub.add_parser("env-audit")
    s = sub.add_parser("plain-scan")
    s.add_argument("--label", required=True)
    s.add_argument("paths", nargs="+")
    a = ap.parse_args(argv)

    sd = _state_dir(a)
    vault = Vault(Path(a.vault_dir) if a.vault_dir else sd / "vault")
    try:
        if a.cmd == "add-key":
            var = a.var or {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "google": "GEMINI_API_KEY"}[a.provider]
            rec = vault.add(a.label, a.provider, read_env_file_value(Path(a.env_file), var), owner_confirmed=a.mine)
            _out({"label": rec.label, "provider": rec.provider, "backend": rec.backend, "fingerprint12": rec.fingerprint_sha256[:12]})
        elif a.cmd == "keys":
            _out([{"label": r.label, "provider": r.provider, "backend": r.backend, "fingerprint12": r.fingerprint_sha256[:12]}
                  for r in vault.records()])
        elif a.cmd == "remove-key":
            vault.delete(a.label)
            _out({"removed": a.label})
        elif a.cmd in ("verify", "revoke-record", "revoke-confirm"):
            db = SecurityDB(sd / "security.sqlite")
            chk = LivenessChecker(vault, db)
            if a.cmd == "verify":
                _out(result_dict(chk.check(a.label, "cli")))
            elif a.cmd == "revoke-record":
                _out(chk.record_revocation(a.label, accepted=bool(a.accepted), provider_status=a.status))
            else:
                _out(chk.confirm_revocation(a.label, a.attempts, a.interval))
        elif a.cmd == "rotate-token":
            TokenManager(sd / "api_token").rotate()
            _out({"rotated": True, "token_file": str(sd / "api_token")})
        elif a.cmd == "env-audit":
            _out({"env": audit_env(), "files": audit_files([sd / "api_token", sd / "webhook_secret", sd / "security.sqlite",
                                                             *Path(os.path.expanduser("~/.config/keyjigi")).glob("*.env")])})
        elif a.cmd == "plain-scan":
            hits = 0
            with vault.get(a.label) as sv:
                needle = sv.reveal().encode()
                for root in a.paths:
                    for p in ([Path(root)] if Path(root).is_file() else Path(root).rglob("*")):
                        if p.is_file() and needle in p.read_bytes():
                            hits += 1
                needle = b""
            _out({"label": a.label, "files_with_plaintext": hits})
            return 1 if hits else 0
    except VaultError as e:
        print(f"보관소 오류: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
