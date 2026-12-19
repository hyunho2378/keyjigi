"""키 폐기와 한도 변경의 사람 실행 경로: 제공사 콘솔 바로가기와 절차서.

키지기는 이 두 행동을 제공사 API로 직접 실행하지 않는다. 승인 뒤에는 콘솔 주소와 단계별 절차를 결과로 돌려주고,
사용자가 콘솔에서 마친 뒤 키 상태(생존 검증)로 완료를 확인한다.
"""
from __future__ import annotations

CONSOLE = {
    "openai": {"keys": "https://platform.openai.com/api-keys",
               "limits": "https://platform.openai.com/settings/organization/limits", "name": "오픈AI"},
    "anthropic": {"keys": "https://console.anthropic.com/settings/keys",
                  "limits": "https://console.anthropic.com/settings/limits", "name": "앤트로픽"},
    "google": {"keys": "https://console.cloud.google.com/apis/credentials",
               "limits": "https://console.cloud.google.com/billing/budgets", "name": "구글"},
}
ALIASES = {"오픈AI": "openai", "앤트로픽": "anthropic", "구글": "google", "Google": "google", "OpenAI": "openai",
           "Anthropic": "anthropic"}


def manual_step(provider: str, key_id: str, action: str, limit_krw: str = "") -> dict:
    prov = ALIASES.get(provider, provider)
    c = CONSOLE.get(prov)
    if not c:
        return {"status": "manual", "console_url": "", "steps": [f"{provider} 콘솔에서 {key_id} 를 직접 처리한다"]}
    if action == "revoke_key":
        steps = [f"{c['name']} 키 화면을 연다: {c['keys']}",
                 f"새 키를 먼저 만들고, 배포 환경변수와 로컬 .env 의 {key_id} 값을 새 키로 바꾼다",
                 "배포를 다시 하고 주요 기능 1번씩 호출해 새 키로 동작하는지 확인한다",
                 f"옛 키 {key_id} 를 폐기(Delete 또는 Revoke)한다",
                 "키지기 키 상태 확인으로 옛 키가 죽었는지 확인한다"]
        url = c["keys"]
    else:
        steps = [f"{c['name']} 한도 화면을 연다: {c['limits']}",
                 f"월 한도를 {limit_krw or '정한 금액'}원에 맞는 금액으로 낮춘다", "알림 받을 주소를 확인한다"]
        url = c["limits"]
    return {"status": "manual", "console_url": url, "steps": steps}
