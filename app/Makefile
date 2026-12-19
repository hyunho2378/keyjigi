# 키지기 화면. agent-core 폴더에서 `make -C app app` 또는 이 폴더에서 `make app`
ROOT := ..
UV := $(shell command -v uv 2>/dev/null || echo $(HOME)/.local/bin/uv)
unexport VIRTUAL_ENV

.PHONY: app web dev

# 빌드된 화면(web/dist)이 저장소에 들어 있어 Node 없이 바로 뜬다. 화면 코드를 고쳤으면 make web
app:
	@test -f web/dist/index.html || $(MAKE) web
	cd $(ROOT) && $(UV) run --no-sync python app/server.py

web:
	cd web && npm ci --no-audit --no-fund && npm run build

# 화면 개발: API 서버와 Vite 개발 서버(5174)를 함께 띄운다
dev:
	cd $(ROOT) && $(UV) run --no-sync python app/server.py & cd web && npm run dev
