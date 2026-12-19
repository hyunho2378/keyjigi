"""결과물 화면 그리기 점검용 서버. 도메인 결과물이 아직 없을 때 run_schema.md 형식의 가짜 결과물 3종을 돌려준다.

실행: .venv/bin/python app/tests/fixture_server.py  (APP_PORT 기본 7450). 시연과 채점에는 쓰지 않는다.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("APP_PORT", "7450")
import server  # noqa: E402

RUNBOOK = """# gemini-prod 키 교체 절차서

| 항목 | 값 |
|---|---|
| 키 | gemini-prod(끝 4자리 9f2c) |
| 저장 위치 | Railway 환경변수, 로컬 .env, GitHub Actions 비밀값 |

## 순서

1. 새 키 발급과 한도 설정
2. 저장 위치 3곳 교체
3. 재배포
4. 옛 키 폐기
5. 노출 구간 사용량 내려받기

## 확인 항목

- 재배포 뒤 오류율
- 옛 키로 들어온 요청 **0건**
"""
PR = """# gpt-4o 종료(2027. 1. 14.) 대응 모델 교체

- 호출 파일: `src/llm.ts` 12번째 줄
- 문서에만 있는 언급 제외: `README.md`
"""
DIFF = """diff --git a/src/llm.ts b/src/llm.ts
--- a/src/llm.ts
+++ b/src/llm.ts
@@ -10,4 +10,4 @@
 import { MODEL } from './config';
-const model = 'gpt-4o';
+const model = MODEL;
 export async function ask(q) {
"""
hours = [300, 280, 310, 290, 40000, 38000, 41000, 300, 320, 310, 290, 300]
COST = "# gemini-prod 비용 원인 보고\n\n| 시각 | 지출(원) | 평소(원) |\n|---|---|---|\n" + "\n".join(
    f"| 12. 18. {h:02d}:00 | {v:,} | 300 |" for h, v in zip(range(0, 12), hours)) + "\n\n## 결론\n\n새벽 4시부터 3시간 동안 평소의 133배 지출이 났다.\n"

EV = {"id": "E01", "at": "2026-12-18T04:00:00+09:00", "title": "새벽 Gemini 1시간 4만 원", "series": []}


def fake():
    def it(kind, title, content, fmt="md", diff=None):
        o = {"kind": kind, "title": title, "path": "", "format": fmt, "content": content}
        if diff:
            o["diff"] = diff
        return {"kind": "action", "event_id": "E01", "profile": "A", "tool": "revoke_key", "args": {"key_id": "gemini-prod"},
                "params": {"key_id": "폐기할 키"}, "approval": "approve", "sent": True, "event": EV, "final": {}, "outputs": [o]}
    return {"items": [it("runbook", "gemini-prod 키 교체 절차서", RUNBOOK), it("pr_draft", "모델 교체 PR 초안", PR, diff=DIFF),
                      it("cost_report", "gemini-prod 비용 원인 보고", COST)]}


server.api_artifacts = fake
if __name__ == "__main__":
    server.main()
