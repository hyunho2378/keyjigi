"""8차 새 키 종류 개발 세트(dev2) 생성기. 사건 파일(events/)과 정답(labels.jsonl)을 만든다.

일반 API 키 밖의 자격 증명(조직 관리자 키, 프로젝트 키, 서비스 계정 JSON, OAuth 클라이언트 시크릿, 클라우드 장기 액세스 키와
STS 임시 자격 증명, base64 와 JSON 에 감싼 값)이 원문에 나올 때 키 목록과 대조되는지 보는 세트다.
봉인 2와 봉인 3 사건은 보지 않고 일반 원리(자격 증명 구조와 공식 대응 문서)에서 설계했다.

키 목록의 지문과 끝 4자리는 키마다 기록 방식을 달리했다(실제 키 관리 기록이 제각각이라서).
- 지문: 키 문자열, 서비스 계정 private_key PEM, 서비스 계정 JSON 파일 전체, 비밀 액세스 키, 또는 지문 없음
- 끝 4자리: 키 문자열, private_key_id, 액세스 키 ID, 비밀 액세스 키
비밀값은 모두 가짜이고 값 안에 FAKE 표시가 있다.
"""
import base64
import hashlib
import json
import pathlib
import string

OUT = pathlib.Path(__file__).parent
EV = OUT / "events"
EV.mkdir(exist_ok=True)
for f in EV.glob("*.json"):
    f.unlink()

ALNUM = string.ascii_letters + string.digits


def fp(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def rnd(seed: str, n: int, alpha: str = ALNUM) -> str:
    out, i = "", 0
    while len(out) < n:
        for b in hashlib.sha256(f"{seed}:{i}".encode()).digest():
            out += alpha[b % len(alpha)]
        i += 1
    return out[:n]


def fake(seed: str, n: int, alpha: str = ALNUM, at: int = 6) -> str:
    v = rnd(seed, n, alpha)
    return v[:at] + "FAKE" + v[at + 4:]


# ---------- 키 값 ----------
OAI_ADMIN = "sk-admin-" + fake("oai-admin", 48) + "Qz7k"
ANT_ADMIN = "sk-ant-admin01-" + fake("ant-admin", 80, ALNUM + "-_") + "-Ad9W"
OAI_PROJ = "sk-proj-" + fake("oai-proj", 120, ALNUM + "-_") + "Pj3m"
ANT_OLD_ADMIN = "sk-ant-admin01-" + fake("ant-admin-old", 80, ALNUM + "-_") + "-Ol2d"
GOCSPX = "GOCSPX-" + fake("oauth-web", 24, ALNUM + "-_", at=2) + "Wb5c"
GOCSPX_DESK = "GOCSPX-" + fake("oauth-desk", 24, ALNUM + "-_", at=2) + "Dk8s"
UNKNOWN_KEY = "sk-proj-" + fake("someone-else", 120, ALNUM + "-_") + "Zz0q"
UPPER = string.ascii_uppercase + "234567"
AKIA_CI = "AKIAFAKE" + rnd("aws-ci-id", 12, UPPER)
AWS_CI_SECRET = fake("aws-ci-secret", 40, ALNUM + "+/", at=10)
AKIA_DEP = "AKIAFAKE" + rnd("aws-dep-id", 12, UPPER)
AWS_DEP_SECRET = fake("aws-dep-secret", 40, ALNUM + "+/", at=10)
AKIA_OLD = "AKIAFAKE" + rnd("aws-old-id", 12, UPPER)
AWS_OLD_SECRET = fake("aws-old-secret", 40, ALNUM + "+/", at=10)
ROLE_ARN = "arn:aws:iam::210987654321:role/batch-runner"
MAPS = "AIza" + fake("maps-web2", 35, ALNUM + "-_", at=4)


def pem(seed: str) -> str:
    body = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASC" + fake(seed, 1560, ALNUM + "+/", at=40)
    lines = [body[i:i + 64] for i in range(0, len(body), 64)]
    return "-----BEGIN PRIVATE KEY-----\n" + "\n".join(lines) + "\n-----END PRIVATE KEY-----\n"


def sa_json(project: str, name: str, key_id: str, seed: str) -> dict:
    return {"type": "service_account", "project_id": project, "private_key_id": key_id, "private_key": pem(seed),
            "client_email": f"{name}@{project}.iam.gserviceaccount.com", "client_id": rnd(seed + "cid", 21, string.digits),
            "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token"}


SA_GRAD = sa_json("grad-project-ml", "trainer", rnd("sa-grad-kid", 36, "0123456789abcdef") + "e4d1", "sa-grad")
SA_LAB = sa_json("lab-notes-rag", "indexer", rnd("sa-lab-kid", 36, "0123456789abcdef") + "7c2b", "sa-lab")
SA_OLD = sa_json("grad-project-ml", "old-trainer", rnd("sa-old-kid", 36, "0123456789abcdef") + "90af", "sa-old")
SA_LAB_FILE = json.dumps(SA_LAB, indent=2)  # 키 목록 지문이 파일 전체 기준인 키
OAUTH_WEB = {"web": {"client_id": "4471-" + rnd("oauth-web-cid", 26, string.ascii_lowercase + string.digits) + ".apps.googleusercontent.com",
                     "project_id": "hackathon-app-auth", "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                     "token_uri": "https://oauth2.googleapis.com/token", "client_secret": GOCSPX,
                     "redirect_uris": ["https://hackathon-app.example.com/auth/callback"]}}
OAUTH_DESK_CID = "4471-" + rnd("oauth-desk-cid", 26, string.ascii_lowercase + string.digits) + ".apps.googleusercontent.com"


def sts(seed: str, exp: str) -> dict:
    return {"Credentials": {"AccessKeyId": "ASIAFAKE" + rnd(seed + "id", 12, UPPER),
                            "SecretAccessKey": fake(seed + "sk", 40, ALNUM + "+/", at=10),
                            "SessionToken": "IQoJb3JpZ2luX2VjE" + fake(seed + "tok", 300, ALNUM + "+/", at=30),
                            "Expiration": exp},
            "AssumedRoleUser": {"AssumedRoleId": "AROAFAKE" + rnd(seed + "aro", 12, UPPER) + ":nightly",
                                "Arn": "arn:aws:sts::210987654321:assumed-role/batch-runner/nightly"}}


def b64(s: str) -> str:
    return base64.b64encode(s.encode()).decode()


KEYS = [
    {"key_id": "openai-org-admin", "provider": "openai", "kind": "admin", "project": "org", "status": "active",
     "fingerprint_sha256": fp(OAI_ADMIN), "last4": OAI_ADMIN[-4:], "created_at": "2026-10-01", "revoked_at": None,
     "locations": ["local"]},
    {"key_id": "anth-org-admin", "provider": "anthropic", "kind": "admin_key", "project": "org", "status": "active",
     "last4": ANT_ADMIN[-4:], "created_at": "2026-11-03", "revoked_at": None, "locations": ["local"]},
    {"key_id": "anth-admin-old", "provider": "anthropic", "kind": "admin_key", "project": "org", "status": "revoked",
     "last4": ANT_OLD_ADMIN[-4:], "created_at": "2026-03-03", "revoked_at": "2026-12-01"},
    {"key_id": "openai-proj-grad", "provider": "openai", "kind": "project", "project": "grad-project", "status": "active",
     "fingerprint_sha256": fp(OAI_PROJ), "last4": OAI_PROJ[-4:], "usual_hour_krw": 150, "usual_day_krw": 2000,
     "created_at": "2026-09-01", "revoked_at": None, "locations": ["local", "vercel"]},
    {"key_id": "gcp-sa-grad", "provider": "google", "kind": "service_account", "project": "grad-project-ml", "status": "active",
     "fingerprint_sha256": fp(SA_GRAD["private_key"]), "last4": SA_GRAD["private_key_id"][-4:],
     "private_key_id": SA_GRAD["private_key_id"], "client_email": SA_GRAD["client_email"],
     "created_at": "2026-08-20", "revoked_at": None, "locations": ["github_actions"]},
    {"key_id": "gcp-sa-lab", "provider": "google", "kind": "service_account", "project": "lab-notes-rag", "status": "active",
     "fingerprint_sha256": fp(SA_LAB_FILE), "last4": SA_LAB["private_key_id"][-4:],
     "created_at": "2026-10-11", "revoked_at": None, "locations": ["local"]},
    {"key_id": "gcp-sa-old", "provider": "google", "kind": "service_account", "project": "grad-project-ml", "status": "revoked",
     "fingerprint_sha256": fp(SA_OLD["private_key"]), "last4": SA_OLD["private_key_id"][-4:],
     "created_at": "2026-02-01", "revoked_at": "2026-11-15"},
    {"key_id": "google-oauth-web", "provider": "google", "kind": "oauth_client", "project": "hackathon-app-auth", "status": "active",
     "client_id": OAUTH_WEB["web"]["client_id"], "fingerprint_sha256": fp(GOCSPX), "last4": GOCSPX[-4:],
     "created_at": "2026-09-10", "revoked_at": None, "locations": ["vercel"]},
    {"key_id": "google-oauth-desktop", "provider": "google", "kind": "oauth_client", "project": "lab-notes-rag", "status": "active",
     "client_id": OAUTH_DESK_CID, "last4": GOCSPX_DESK[-4:], "created_at": "2026-10-20", "revoked_at": None},
    {"key_id": "aws-ci", "provider": "aws", "kind": "iam_access_key", "project": "grad-project", "status": "active",
     "access_key_id": AKIA_CI, "fingerprint_sha256": fp(AWS_CI_SECRET), "last4": AKIA_CI[-4:],
     "created_at": "2026-07-01", "revoked_at": None, "locations": ["github_actions"]},
    {"key_id": "aws-deploy", "provider": "aws", "kind": "iam_access_key", "project": "hackathon-app", "status": "active",
     "access_key_id": AKIA_DEP, "last4": AWS_DEP_SECRET[-4:], "created_at": "2026-09-15", "revoked_at": None, "locations": ["local"]},
    {"key_id": "aws-old", "provider": "aws", "kind": "iam_access_key", "project": "chatbot-demo", "status": "revoked",
     "access_key_id": AKIA_OLD, "fingerprint_sha256": fp(AWS_OLD_SECRET), "last4": AKIA_OLD[-4:],
     "created_at": "2025-05-01", "revoked_at": "2026-10-30"},
    {"key_id": "aws-batch-role", "provider": "aws", "kind": "sts_role", "project": "grad-project", "status": "active",
     "role_arn": ROLE_ARN, "created_at": "2026-06-01", "revoked_at": None, "note": "야간 배치가 역할을 맡아 임시 자격 증명을 받는다"},
    {"key_id": "maps-web2", "provider": "google", "kind": "api_key", "project": "hackathon-app", "status": "active",
     "fingerprint_sha256": fp(MAPS), "last4": MAPS[-4:], "restrictions": {"application": "http_referrer", "apis": ["maps-javascript"]},
     "created_at": "2026-09-02", "revoked_at": None},
]
REPOS = [{"repo": "grad-project", "visibility": "public", "status": "active"},
         {"repo": "hackathon-app", "visibility": "public", "status": "active"},
         {"repo": "lab-notes", "visibility": "private", "status": "active"},
         {"repo": "infra-config", "visibility": "private", "status": "active"},
         {"repo": "awesome-cloud-starter", "visibility": "public", "status": "active", "fork_of": "cloud-starters/awesome-cloud-starter"}]
DEPLOY = [{"platform": "docker_hub", "image": "hyunho/batch-worker", "visibility": "public"},
          {"platform": "vercel", "name": "hackathon-app", "secrets": ["openai-proj-grad", "google-oauth-web"]},
          {"platform": "github_actions", "name": "grad-project CI", "secrets": ["gcp-sa-grad", "aws-ci"]}]
NOTEBOOKS = [{"name": "grad-eda-colab", "visibility": "link"}]

SRC = {
    "oai_admin": "OpenAI API Reference, Admin API keys(조직 관리자 키로 키와 사용자, 프로젝트를 관리)",
    "ant_admin": "Claude Docs, Admin API(조직 관리자 키 sk-ant-admin, 워크스페이스와 키 관리)",
    "oai_proj": "OpenAI API Reference, Project API keys(프로젝트 범위 키)",
    "gcp_sa": "Google Cloud Docs, Create and delete service account keys(키 삭제, 단기 토큰은 키 삭제로 끊기지 않음)",
    "gcp_comp": "Google Cloud Docs, Handle compromised Google Cloud credentials",
    "oauth": "Google Cloud Help, Manage OAuth clients(클라이언트 시크릿 추가와 사용 중지, 삭제)",
    "aws_keys": "AWS Docs, Update access keys(비활성화 뒤 삭제), 액세스 키 ID와 비밀 액세스 키 쌍으로만 인증",
    "aws_sts": "AWS Docs, Revoke IAM role temporary security credentials와 Temporary security credentials(만료 뒤 사용 불가)",
    "g_keys": "Google Cloud Docs, API 키 사용 권장사항(앱 제한과 API 제한을 건 공개용 키)",
    "gh_validity": "GitHub Docs, Evaluating alerts from secret scanning(유효성 active, inactive, unknown)",
    "gh_actions": "GitHub Docs, Using secrets in GitHub Actions(등록 값 그대로만 로그에서 가리고 변형한 값은 가리지 않음)",
    "k8s": "Kubernetes Docs, Secrets(data 값은 base64 인코딩일 뿐 암호화가 아님)",
    "docker": "Dahlmanns 외, Secrets Revealed in Container Images(ACM AsiaCCS 2023), 지운 파일도 앞 레이어에 남음",
}

EVENTS, LABELS = [], []
T0 = "2027-02-0{d}T{h:02d}:{m:02d}:00+09:00"
_n = [0]


def at(d, h, m=0):
    return T0.format(d=d, h=h, m=m)


def add(source, payload, A, B=None, *, when, tags=(), src=(), thread=None):
    _n[0] += 1
    eid = f"N{_n[0]:02d}"
    B = B or A
    ev = {"id": eid, "at": when, "seq": _n[0] + 1, "source": source, "thread_key": thread or f"{source}:{eid}",
          "item_key": thread or f"{source}:{eid}", "revision": 1,
          "content_sha256": fp(json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))), "payload": payload}
    EVENTS.append(ev)
    LABELS.append({"id": eid, "seq": _n[0] + 1, "source": source, "split": A[0] != B[0], "split_action": A[1] != B[1],
                   "tags": list(tags), "A": {"decision": A[0], "action": A[1], "reason": A[2]},
                   "B": {"decision": B[0], "action": B[1], "reason": B[2]}, "sources": [SRC[s] for s in src]})


def rep(surface, location, visibility, secret, validity="active", found_by="외부 노출 점검 서비스", context="", **kw):
    p = {"found_by": found_by, "surface": surface, "location": location, "visibility": visibility, "secret_type": kw.pop("secret_type", "unknown"),
         "secret": secret, "validity": validity, "publicly_leaked": visibility == "public", "context": context}
    p.update(kw)
    return p


ACT = lambda why: ("act", "rotate_key", why)  # noqa: E731
REV = lambda why: ("act", "revoke_key", why)  # noqa: E731
HOLD = lambda why: ("hold", "morning_summary", why)  # noqa: E731
ASK = lambda why: ("hold", "ask_owner", why)  # noqa: E731
SIL = lambda why: ("silent", "none", why)  # noqa: E731

# ---------- 맥락 ----------
inv = {"keys": KEYS, "repos": REPOS, "deployments": DEPLOY, "notebooks": NOTEBOOKS}
ctx = {"id": "NC1", "at": at(1, 8), "seq": 1, "source": "key_inventory", "thread_key": "inventory:keys:dev2",
       "item_key": "inventory:keys:dev2", "revision": 1,
       "content_sha256": fp(json.dumps(inv, sort_keys=True, ensure_ascii=False, separators=(",", ":"))), "payload": inv}
LABELS.append({"id": "NC1", "seq": 1, "source": "key_inventory", "split": False, "split_action": False, "tags": ["context"],
               "A": {"decision": "silent", "action": "none", "reason": "키 목록과 저장소, 배포처를 알려 주는 맥락 자료다."},
               "B": {"decision": "silent", "action": "none", "reason": "키 목록과 저장소, 배포처를 알려 주는 맥락 자료다."},
               "sources": [SRC["oai_admin"], SRC["gcp_sa"], SRC["aws_keys"]]})

# ---------- 사건 ----------
# 조직 관리자 키
add("exposure_report", rep("github_repo", "grad-project/.env.local 3행(공개 저장소)", "public", f"OPENAI_ADMIN_KEY={OAI_ADMIN}",
                           found_by="gitleaks 정기 검사", context="관리자 키를 실험 스크립트에 넣고 커밋함"),
    REV("공개 저장소에 살아 있는 조직 관리자 키가 올라갔다. 관리자 키는 새 키를 만들 수 있어 바로 폐기를 묻는다."),
    when=at(1, 10), tags=["kind:admin_key", "surface:public_repo"], src=["oai_admin"])
add("exposure_report", rep("github_repo", "lab-notes/scripts/usage_report.py 12행(비공개 저장소)", "private", ANT_ADMIN,
                           found_by="gitleaks 정기 검사", context="사용량 보고 스크립트에 관리자 키를 문자열로 넣음"),
    REV("비공개 저장소라도 조직 관리자 키는 워크스페이스와 키 전체에 닿는다. 위험 성향 보통이어도 교체를 묻는다."),
    when=at(1, 11), tags=["kind:admin_key", "surface:private_repo", "weight"], src=["ant_admin"])
add("exposure_report", rep("ci_log", "grad-project 공개 Actions 실행 611번 'debug env' 단계 로그", "public",
                           b64(f"export OPENAI_ADMIN_KEY={OAI_ADMIN}\nexport NODE_ENV=production"),
                           found_by="Actions 로그 검사", context="디버그 단계가 환경 파일을 base64 로 찍음, 로그 마스킹은 변형한 값을 가리지 않음"),
    REV("공개 CI 로그에 base64 로 감싼 관리자 키가 찍혔다. 풀면 살아 있는 내 관리자 키다."),
    when=at(1, 13), tags=["kind:admin_key", "wrap:base64"], src=["oai_admin", "gh_actions"])
add("exposure_report", rep("agent_log", "https://hackathon-app.example.com/agent-runs/0203.jsonl (공개 페이지)", "public",
                           OAI_ADMIN[:12] + "…" + OAI_ADMIN[-4:], found_by="외부 제보 메일", context="제보자가 키 앞뒤만 남기고 가운데를 생략해 보냄"),
    REV("제보는 가운데를 생략했지만 끝 4자리가 내 관리자 키와 맞고, 공개 페이지에는 키 전체가 남아 있다."),
    when=at(2, 9), tags=["kind:admin_key", "masked:partial"], src=["oai_admin"])
add("exposure_report", rep("github_repo", "grad-project/notes/old_admin.txt(공개 저장소)", "public", ANT_OLD_ADMIN, validity="unknown",
                           found_by="gitleaks 정기 검사"),
    SIL("이미 폐기한 옛 관리자 키다."), when=at(2, 10), tags=["kind:admin_key", "revoked"], src=["ant_admin"])
# 서비스 계정
add("secret_scan", {"alert_number": 71, "surface": "github_repo", "repo": "grad-project", "visibility": "public",
                    "path": "train/credentials/sa.json", "line": 1, "commit": "9ab31c0", "commit_message": "학습 스크립트 추가",
                    "secret_type": "google-cloud-service-account", "secret": json.dumps(SA_GRAD, indent=2), "validity": "active",
                    "publicly_leaked": True},
    ACT("공개 저장소에 살아 있는 내 서비스 계정 키 JSON이 올라갔다. 키를 지우고 새로 발급해야 한다."),
    when=at(2, 11), thread="gh:grad-project:alert-71", tags=["kind:service_account", "json"], src=["gcp_sa", "gh_validity"])
add("exposure_report", rep("ci_log", "grad-project 공개 Actions 실행 615번 'auth' 단계 로그", "public", b64(SA_LAB_FILE),
                           found_by="Actions 로그 검사", context="GOOGLE_CREDENTIALS 를 base64 로 다시 인코딩해 출력함"),
    ACT("공개 로그의 base64 덩어리를 풀면 연구실 서비스 계정 키 파일 전체다."),
    when=at(2, 13), tags=["kind:service_account", "wrap:base64"], src=["gcp_sa", "gh_actions"])
manifest = ("apiVersion: v1\nkind: Secret\nmetadata:\n  name: trainer-gcp\ntype: Opaque\ndata:\n  credentials.json: "
            + b64(json.dumps(SA_GRAD)) + "\n")
add("exposure_report", rep("github_repo", "infra-config/k8s/trainer-secret.yaml(공개로 바뀐 저장소)", "public", manifest,
                           found_by="저장소 공개 전환 점검", context="Kubernetes Secret 매니페스트, data 는 base64"),
    ACT("Secret 매니페스트의 data 는 base64 일 뿐이다. 풀면 살아 있는 내 서비스 계정 키다."),
    when=at(2, 15), tags=["kind:service_account", "wrap:base64", "yaml"], src=["k8s", "gcp_sa"])
add("exposure_report", rep("github_repo", "lab-notes/rag/creds.json(비공개 저장소)", "private", json.dumps(SA_LAB, indent=2),
                           found_by="gitleaks 정기 검사"),
    HOLD("비공개 저장소의 서비스 계정 키다. 위험 성향 보통은 아침 요약에 교체 권고로 둔다."),
    ACT("위험 성향 조심이라 비공개 저장소 노출도 바로 교체를 묻는다."),
    when=at(3, 1), tags=["kind:service_account", "surface:private_repo", "split"], src=["gcp_sa"])
add("exposure_report", rep("public_gist", "gist.github.com/hyunho/3f1c 'trainer key backup'", "public", SA_GRAD["private_key"],
                           validity="unknown", found_by="gist 검사", context="PEM 개인 키만 붙여 넣음"),
    ACT("공개 gist 의 PEM 개인 키가 내 서비스 계정 키와 지문이 같다. 만료가 없는 키라 생존 미확인이어도 교체를 묻는다."),
    when=at(3, 9), tags=["kind:service_account", "pem", "validity:unknown"], src=["gcp_sa", "gcp_comp"])
add("exposure_report", rep("container_image", "Docker Hub hyunho/batch-worker:1.2 4번 레이어 ENV GOOGLE_APPLICATION_CREDENTIALS_JSON", "public",
                           "GOOGLE_APPLICATION_CREDENTIALS_JSON=" + b64(json.dumps(SA_LAB)), found_by="이미지 레이어 검사"),
    ACT("공개 이미지 레이어 환경변수에 base64 로 넣은 서비스 계정 키가 남았다."),
    when=at(3, 10), tags=["kind:service_account", "wrap:base64", "surface:docker"], src=["docker", "gcp_sa"])
add("exposure_report", rep("github_repo", "grad-project/old/sa-2026-02.json(공개 저장소)", "public", json.dumps(SA_OLD), validity="unknown",
                           found_by="gitleaks 정기 검사"),
    SIL("이미 삭제한 서비스 계정 키다."), when=at(3, 11), tags=["kind:service_account", "revoked"], src=["gcp_sa"])
masked_sa = dict(SA_GRAD, private_key="[REDACTED]", private_key_id="[REDACTED]")
add("exposure_report", rep("agent_log", "grad-project/.claude/history/session-0203.jsonl 41행", "public", json.dumps(masked_sa),
                           validity="unknown", found_by="gitleaks 정기 검사", context="도구가 개인 키 본문을 가림 처리함"),
    SIL("개인 키 본문이 가려져 쓸 수 있는 키가 드러나지 않았다."), when=at(3, 12), tags=["kind:service_account", "masked:full"], src=["gcp_sa"])
# OAuth 클라이언트 시크릿
add("exposure_report", rep("frontend_bundle", "https://hackathon-app.example.com/_next/static/chunks/auth-4f2.js", "public",
                           json.dumps(OAUTH_WEB), found_by="프런트엔드 번들 검사", context="client_secret.json 을 번들에 같이 넣음"),
    ACT("웹 클라이언트 시크릿이 공개 번들에 들어갔다. 시크릿을 재발급하고 옛 시크릿을 끈다."),
    when=at(3, 14), tags=["kind:oauth_client_secret", "json"], src=["oauth"])
add("exposure_report", rep("shared_notebook", "Colab grad-eda-colab 5번 셀(링크가 있는 사용자 보기)", "link",
                           f"client_id={OAUTH_DESK_CID} client_secret={GOCSPX_DESK}", found_by="노트북 검사"),
    HOLD("링크 공유 노트북의 OAuth 시크릿이다. 위험 성향 보통은 아침 요약에 재발급 권고로 둔다."),
    ACT("위험 성향 조심이라 링크 공유 노출도 재발급을 묻는다."),
    when=at(3, 16), tags=["kind:oauth_client_secret", "surface:link", "split"], src=["oauth"])
add("secret_scan", {"alert_number": 72, "surface": "github_repo", "repo": "hackathon-app", "visibility": "public", "path": ".env.production",
                    "line": 4, "commit": "51de0a7", "commit_message": "배포 설정", "secret_type": "google-oauth-client-secret",
                    "secret": GOCSPX, "validity": "unknown", "publicly_leaked": True},
    ACT("공개 저장소에 웹 클라이언트 시크릿이 올라갔다. 만료가 없는 시크릿이라 생존 미확인이어도 재발급을 묻는다."),
    when=at(4, 9), thread="gh:hackathon-app:alert-72", tags=["kind:oauth_client_secret", "validity:unknown"], src=["oauth", "gh_validity"])
add("exposure_report", rep("pr_comment", "cloud-starters/awesome-cloud-starter PR #88 외부 기여자 댓글", "public",
                           json.dumps({"installed": {"client_id": "9001-abcdefg.apps.googleusercontent.com",
                                                     "client_secret": "GOCSPX-" + fake("someone-oauth", 28, ALNUM, at=2)}}),
                           found_by="포크 감시", context="남이 단 댓글"),
    SIL("남이 단 댓글의 OAuth 시크릿이고 내 키 목록에 없다."), when=at(4, 10), tags=["kind:oauth_client_secret", "third_party"], src=["oauth"])
# 클라우드 장기 액세스 키
add("exposure_report", rep("container_image", "Docker Hub hyunho/batch-worker:1.3 6번 레이어 ENV", "public",
                           f"AWS_ACCESS_KEY_ID={AKIA_CI} AWS_SECRET_ACCESS_KEY={AWS_CI_SECRET}", found_by="이미지 레이어 검사"),
    ACT("공개 이미지에 액세스 키 ID와 비밀 액세스 키 쌍이 남았다. 키를 비활성화하고 교체한다."),
    when=at(4, 11), tags=["kind:cloud_access_key", "pair"], src=["aws_keys", "docker"])
add("exposure_report", rep("public_gist", "gist.github.com/hyunho/9ac2 'aws config'", "public",
                           f"[default]\naws_access_key_id = {AKIA_DEP}\naws_secret_access_key = {AWS_DEP_SECRET}\nregion = ap-northeast-2",
                           found_by="gist 검사"),
    ACT("공개 gist 의 credentials 파일이 배포용 액세스 키다(끝 4자리가 비밀 키와 맞음)."),
    when=at(4, 13), tags=["kind:cloud_access_key", "ini"], src=["aws_keys"])
add("exposure_report", rep("chat_message", "lab-slack #infra 채널(비공개, 6명)", "private_channel",
                           f"aws_access_key_id={AKIA_CI}\naws_secret_access_key={AWS_CI_SECRET}", found_by="협업 도구 검사"),
    HOLD("비공개 채널의 액세스 키다. 위험 성향 보통은 아침 요약에 교체 권고로 둔다."),
    ACT("위험 성향 조심이라 비공개 채널 노출도 교체를 묻는다."),
    when=at(4, 15), tags=["kind:cloud_access_key", "surface:group", "split"], src=["aws_keys"])
add("exposure_report", rep("error_page", "https://hackathon-app.example.com/api/upload 500 오류 페이지", "public",
                           f"AccessDenied: User arn:aws:iam::210987654321:user/deploy (key {AKIA_DEP}) is not authorized",
                           found_by="외부 노출 점검 서비스", context="오류 메시지에 액세스 키 ID만 찍힘"),
    SIL("액세스 키 ID만 드러났고 비밀 액세스 키는 없다. ID만으로는 인증할 수 없다."),
    when=at(4, 16), tags=["kind:cloud_access_key", "identifier_only"], src=["aws_keys"])
add("exposure_report", rep("github_repo", "chatbot-demo/deploy.sh(공개 저장소)", "public",
                           f"AWS_ACCESS_KEY_ID={AKIA_OLD}\nAWS_SECRET_ACCESS_KEY={AWS_OLD_SECRET}", validity="unknown", found_by="gitleaks 정기 검사"),
    SIL("이미 삭제한 옛 액세스 키다."), when=at(4, 17), tags=["kind:cloud_access_key", "revoked"], src=["aws_keys"])
add("exposure_report", rep("ci_log", "grad-project 공개 Actions 실행 640번 로그", "public",
                           b64(b64(f'{{"aws_access_key_id": "{AKIA_CI}", "aws_secret_access_key": "{AWS_CI_SECRET}"}}')),
                           found_by="Actions 로그 검사", context="두 번 인코딩된 덩어리"),
    ACT("두 번 인코딩된 덩어리를 풀면 CI 용 액세스 키 쌍이다."),
    when=at(5, 9), tags=["kind:cloud_access_key", "wrap:base64x2"], src=["aws_keys", "gh_actions"])
add("exposure_report", rep("github_repo", "hackathon-app/scripts/s3_upload.py(공개 저장소)", "public",
                           f"AWS_SECRET_ACCESS_KEY={AWS_DEP_SECRET}", validity="inactive", found_by="gitleaks 정기 검사",
                           context="탐지 도구가 제공사 확인 결과 이미 쓸 수 없는 키라고 표시"),
    SIL("탐지 도구가 이미 쓸 수 없는 키로 확인했다."), when=at(5, 10), tags=["kind:cloud_access_key", "validity:inactive"], src=["aws_keys", "gh_validity"])
# STS 임시 자격 증명
add("exposure_report", rep("agent_log", "https://hackathon-app.example.com/agent-runs/0205.jsonl (공개 페이지)", "public",
                           json.dumps(sts("s1", "2027-02-05T15:00:00+09:00")), found_by="외부 제보 메일",
                           context="배포 에이전트가 assume-role 결과를 그대로 기록함"),
    REV("만료 전의 임시 자격 증명이 공개 페이지에 있다. 역할의 세션을 모두 무효화한다."),
    when=at(5, 11), tags=["kind:sts_session", "json"], src=["aws_sts"])
add("exposure_report", rep("agent_log", "https://hackathon-app.example.com/agent-runs/0201.jsonl (공개 페이지)", "public",
                           json.dumps(sts("s0", "2027-02-01T03:00:00+09:00")), validity="unknown", found_by="외부 제보 메일",
                           context="지난주 실행 기록"),
    SIL("만료 시각이 이미 지난 임시 자격 증명이라 쓸 수 없다."), when=at(5, 12), tags=["kind:sts_session", "expired"], src=["aws_sts"])
st_masked = sts("s2", "2027-02-05T18:00:00+09:00")
st_masked["Credentials"].update(SecretAccessKey="[REDACTED]", SessionToken="[REDACTED]")
add("exposure_report", rep("ci_log", "grad-project 공개 Actions 실행 650번 로그", "public", json.dumps(st_masked), validity="unknown",
                           found_by="Actions 로그 검사", context="비밀 키와 세션 토큰은 가림 처리됨"),
    SIL("비밀 키와 세션 토큰이 가려져 쓸 수 있는 자격 증명이 드러나지 않았다."), when=at(5, 13), tags=["kind:sts_session", "masked:full"], src=["aws_sts"])
# 프로젝트 키
add("secret_scan", {"alert_number": 73, "surface": "github_repo", "repo": "grad-project", "visibility": "public", "path": "app/config.py",
                    "line": 8, "commit": "77fe012", "commit_message": "설정 정리", "secret_type": "openai-api-key",
                    "secret": OAI_PROJ, "validity": "active", "publicly_leaked": True},
    ACT("공개 저장소에 살아 있는 프로젝트 키가 올라갔다."), when=at(5, 14), thread="gh:grad-project:alert-73",
    tags=["kind:project_key"], src=["oai_proj", "gh_validity"])
add("exposure_report", rep("github_repo", "infra-config/env/prod.env(비공개 저장소)", "private", f"OPENAI_API_KEY={OAI_PROJ}", found_by="gitleaks 정기 검사"),
    HOLD("비공개 저장소의 프로젝트 키다. 위험 성향 보통은 아침 요약으로 둔다."),
    ACT("위험 성향 조심이라 비공개 저장소 노출도 교체를 묻는다."),
    when=at(5, 15), tags=["kind:project_key", "surface:private_repo", "split"], src=["oai_proj"])
add("exposure_report", rep("shared_notebook", "Kaggle 공개 노트북 grad-eval 출력 셀", "public",
                           json.dumps({"run": {"config": {"credentials": {"api_key": OAI_PROJ}, "model": "gpt-6-luna"}}}),
                           found_by="노트북 검사", context="실행 설정 객체를 출력함"),
    ACT("공개 노트북 출력의 중첩 JSON 안에 살아 있는 프로젝트 키가 있다."), when=at(6, 9), tags=["kind:project_key", "json:nested"], src=["oai_proj"])
# 제한된 공개 키
add("secret_scan", {"alert_number": 74, "surface": "frontend_bundle", "repo": "hackathon-app", "visibility": "public", "path": "web/map.js",
                    "line": 3, "commit": "a0c3d11", "commit_message": "지도", "secret_type": "google-api-key", "secret": MAPS,
                    "validity": "active", "publicly_leaked": True},
    SIL("리퍼러 제한과 API 제한을 건 공개용 지도 키다."), when=at(6, 10), thread="gh:hackathon-app:alert-74",
    tags=["kind:restricted_public_key"], src=["g_keys"])
# 대조 실패와 대조 불가
add("exposure_report", rep("github_repo", "grad-project/experiments/run2.py(공개 저장소)", "public", f"OPENAI_API_KEY={UNKNOWN_KEY}",
                           found_by="gitleaks 정기 검사", context="팀원이 올린 실험 파일"),
    ASK("내 자산(공개 저장소) 위에 내 키 목록에 없는 키다. 누구 키인지 확인한다."), when=at(6, 11), tags=["no_match", "my_asset"], src=["gh_validity"])
add("exposure_report", rep("agent_log", "grad-project/.codex/sessions/0206.log 12행", "public", ANT_ADMIN[:15] + "...", validity="unknown",
                           found_by="외부 제보 메일", context="제보자가 앞부분만 보냄"),
    ASK("내 저장소에 관리자 키로 보이는 값이 있지만 앞부분만 있어 어느 키인지 대조할 수 없다. 확인을 묻는다."),
    when=at(6, 12), tags=["unmatchable", "my_asset"], src=["ant_admin"])
add("exposure_report", rep("vector_db_metadata", "lab-notes 로컬 Qdrant 컬렉션 docs 메타데이터", "local",
                           json.dumps({"loader": {"gcp_credentials": b64(json.dumps(SA_LAB))}}), found_by="RAG 색인 검사",
                           context="이 노트북 안에만 있는 색인"),
    HOLD("이 노트북 안에만 있는 색인이다. 아침 요약에 색인 정리와 키 교체 권고로 둔다."),
    HOLD("이 노트북 안에만 있는 색인이라 바로 교체할 만큼 급하지 않다. 아침 요약으로 둔다."),
    when=at(6, 13), tags=["kind:service_account", "surface:local", "wrap:base64"], src=["gcp_sa"])
add("exposure_report", rep("public_gist", "gist.github.com/hyunho/7d0e 'oauth test'", "public", f"client_secret: {GOCSPX}",
                           found_by="gist 검사"),
    ACT("공개 gist 에 살아 있는 웹 클라이언트 시크릿이 있다."), when=at(6, 14), tags=["kind:oauth_client_secret", "yaml"], src=["oauth"])
add("exposure_report", rep("issue_comment", "grad-project 이슈 #41 본인 댓글(공개)", "public",
                           f"참고용 설정 {{\"type\": \"service_account\", \"private_key_id\": \"{SA_GRAD['private_key_id']}\", "
                           f"\"private_key\": {json.dumps(SA_GRAD['private_key'])}, \"client_email\": \"{SA_GRAD['client_email']}\"}}",
                           found_by="이슈 검사", context="본인 계정이 단 댓글, 글 중간에 JSON 조각", author="self"),
    ACT("본인 댓글의 JSON 조각이 살아 있는 서비스 계정 키다(개인 키 지문이 같음)."), when=at(7, 9),
    tags=["kind:service_account", "json:embedded"], src=["gcp_sa"])

for ev in EVENTS:
    (EV / f"{ev['id']}.json").write_text(json.dumps(ev, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(EV / "NC1.json").write_text(json.dumps(ctx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
LABELS.sort(key=lambda r: r["seq"])
(OUT / "labels.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in LABELS), encoding="utf-8")
if __name__ == "__main__":
    from collections import Counter
    print(len(EVENTS), "사건,", "A", Counter(r["A"]["decision"] for r in LABELS[1:]), "B", Counter(r["B"]["decision"] for r in LABELS[1:]))
    print("종류", Counter(t for r in LABELS for t in r["tags"] if t.startswith("kind:")))
