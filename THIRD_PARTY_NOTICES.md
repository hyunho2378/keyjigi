# 서드파티 출처

이 저장소의 코드는 MIT 라이선스(`LICENSE`)다. 아래 구성 요소는 각 원저작자의 라이선스를 따른다.

## 저장소에 포함한 파일

| 구성 요소 | 위치 | 라이선스 | 원문 |
|-|-|-|-|
| Pretendard 1.3.9 가변 글꼴(길형진) | `app/web/public/fonts/PretendardVariable.woff2`, `app/web/dist/fonts/` | SIL Open Font License 1.1 | `app/web/public/fonts/Pretendard-LICENSE.txt` |
| gitleaks 기본 탐지 규칙 | `domain/apikey_guard/data/gitleaks.toml` | MIT | `domain/apikey_guard/data/gitleaks.LICENSE` |

## 설치 때 받는 의존성(저장소에 넣지 않음)

| 구성 요소 | 라이선스 |
|-|-|
| deepagents, langchain-anthropic, langchain-openai, langchain-ollama, langgraph-checkpoint-sqlite(LangChain) | MIT |
| fastapi, uvicorn, python-dotenv, pyyaml | MIT, BSD-3-Clause |
| react, react-dom, react-router-dom, vite | MIT |
| lucide-react | ISC |

전체 Python 의존성 목록과 버전은 `docs/sbom.cdx.json`(CycloneDX 1.6)과 `requirements.lock.txt`에 있다. 화면 빌드 결과(`app/web/dist/`)에는 react, react-dom, react-router-dom, lucide-react가 묶여 들어간다.
