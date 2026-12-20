"""agent-core watch 명령."""
from __future__ import annotations

import json
import logging
import signal
from pathlib import Path

from ..masking import install_log_masking


def watch_main(a) -> None:
    from .api import build_service, create_app
    from .runtime import load_config
    from .watcher import run_in_thread

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    install_log_masking()
    from ..security.logsafe import install_log_sanitizer
    install_log_sanitizer()
    cfg = load_config(Path(a.config) if a.config else None)
    svc = build_service(cfg)
    from ..security.envaudit import audit_env
    exposed = audit_env()
    if exposed:  # 이름과 종류만 남긴다(값과 지문은 남기지 않는다)
        svc.store.audit("system", "security.env_exposure", "environ", {"names": [e["name"] for e in exposed]})
    only = [x for x in a.only.split(",") if x]
    print(f"# watch profile={svc.runner.profile.id} model={svc.runner.model_name} state={cfg['state_dir']}")
    if a.once:
        recovered = svc.watcher.start()
        res = svc.watcher.run_once(force=True, only=only or None)
        print(json.dumps({"recovered_inbox": recovered, **res}, ensure_ascii=False, indent=2, default=str))
        svc.store.audit("system", "watch.once", "watcher", {"polls": [p.get("status") for p in res["polls"]]})
        return
    if a.serve:
        import uvicorn
        run_in_thread(svc.watcher, a.tick)
        print(f"# API http://127.0.0.1:{a.port}  토큰 파일: {cfg['state_dir'] / 'api_token'}")
        from ..security.http_guard import guarded_h11_protocol
        # 로컬 전용. 머리글 시한(느린 요청), 동시 연결 상한, 유휴 연결 5초
        uvicorn.run(create_app(svc), host="127.0.0.1", port=a.port, log_level="warning", http=guarded_h11_protocol(),
                    limit_concurrency=128, timeout_keep_alive=5)
        svc.watcher.stop_event.set()
        return
    signal.signal(signal.SIGTERM, lambda *_: svc.watcher.stop_event.set())
    try:
        svc.watcher.run_forever(a.tick)
    except KeyboardInterrupt:
        svc.watcher.stop_event.set()
