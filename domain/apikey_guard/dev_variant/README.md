# dev 변형 세트(새 사건 종류 흉내)

`domain/apikey_guard/dev/make_variant.py` 가 만든다. dev 사건 가운데 사건 번호 해시로 고른 36건의 사건 종류 이름을 규칙이 모르는 이름으로 바꿨다. 원문과 정답은 dev 와 같다.

- 바꾼 이름: secret_scan 를 leak_feed, usage_snapshot 를 billing_digest, external_alert 를 partner_warning, deprecation_notice 를 model_lifecycle_bulletin, platform_notice 를 vendor_security_bulletin, alert_tick 를 reminder_tick
- 바꾼 사건: renamed.json, 정답 tags 의 renamed
- 채점: `agent-core holdout --set dev_variant` 요약의 renamed 줄이 바꾼 사건만의 정답 수다
