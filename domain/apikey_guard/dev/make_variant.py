"""dev 변형 세트(새 사건 종류 흉내) 생성기.

dev 사건 가운데 일부의 사건 종류(source) 이름을 규칙이 모르는 이름으로 바꿔 domain/apikey_guard/dev_variant/ 에 쓴다.
규칙 엔진은 사건 종류로 규칙을 고르므로(akg_engine._dispatch), 이름이 바뀐 사건은 처음 보는 사건 종류 경로(_unknown)로 간다.
원문(payload)과 정답은 그대로다. 그래서 같은 사건을 규칙이 아는 이름일 때와 모르는 이름일 때 비교해 일반화를 잰다.

- 고르는 법: 사건 번호의 sha256("variant:" + 번호) 를 10으로 나눈 나머지가 3 미만이고, 바꿀 종류(RENAME)에 든 사건.
  사건 내용과 정답을 보지 않고 정한다.
- 정답 파일(labels.jsonl)은 dev 정답을 그대로 옮기고, 이름을 바꾼 사건에는 tags 에 "renamed", "orig:<원래 종류>" 를 더한다.
- 다시 만들 때: python3 domain/apikey_guard/dev/make_variant.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).parent
DEV = HERE
OUT = HERE.parent / "dev_variant"

# 원래 종류 -> 규칙이 모르는 새 이름(제공사나 도구가 새 형식으로 보낸 알림처럼)
RENAME = {
    "secret_scan": "leak_feed",
    "usage_snapshot": "billing_digest",
    "external_alert": "partner_warning",
    "deprecation_notice": "model_lifecycle_bulletin",
    "platform_notice": "vendor_security_bulletin",
    "alert_tick": "reminder_tick",
}


def picked(event_id: str) -> bool:
    return int(hashlib.sha256(f"variant:{event_id}".encode()).hexdigest(), 16) % 10 < 3


def build(src: Path = DEV, out: Path = OUT) -> list[str]:
    if out.exists():
        shutil.rmtree(out)
    (out / "events").mkdir(parents=True)
    renamed = []
    for f in sorted((src / "events").glob("*.json")):
        ev = json.loads(f.read_text(encoding="utf-8"))
        if ev["source"] in RENAME and picked(ev["id"]):
            ev["orig_source"] = ev["source"]
            ev["source"] = RENAME[ev["source"]]
            renamed.append(ev["id"])
        (out / "events" / f.name).write_text(json.dumps(ev, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rows = []
    for line in (src / "labels.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        if d["id"] in renamed:
            d["tags"] = list(d.get("tags") or []) + ["renamed", f"orig:{d.get('source')}"]
            d["source"] = RENAME[d["source"]]
        rows.append(json.dumps(d, ensure_ascii=False))
    (out / "labels.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (out / "renamed.json").write_text(json.dumps({"rename": RENAME, "events": renamed}, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
    (out / "README.md").write_text(
        "# dev 변형 세트(새 사건 종류 흉내)\n\n"
        "`domain/apikey_guard/dev/make_variant.py` 가 만든다. dev 사건 가운데 사건 번호 해시로 고른 "
        f"{len(renamed)}건의 사건 종류 이름을 규칙이 모르는 이름으로 바꿨다. 원문과 정답은 dev 와 같다.\n\n"
        "- 바꾼 이름: " + ", ".join(f"{k} 를 {v}" for k, v in RENAME.items()) + "\n"
        "- 바꾼 사건: renamed.json, 정답 tags 의 renamed\n"
        "- 채점: `agent-core holdout --set dev_variant` 요약의 renamed 줄이 바꾼 사건만의 정답 수다\n",
        encoding="utf-8")
    return renamed


if __name__ == "__main__":
    ids = build()
    print(f"변형 세트: {len(ids)}건 이름 변경 -> {OUT}")
    print(", ".join(ids))
