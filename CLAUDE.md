# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

`paqueteria-ia`: last-mile logistics platform for a Mexican parcel company (semester academic project). Code, identifiers, comments, API messages and docs are in **Spanish**. Commits follow Conventional Commits, with Spanish descriptions.

The README describes the target system. Four API services exist (`auth`, `pedidos`, `tracking`, `chatbot`) plus `web`, the HTML frontend. API gateway, Redis pub/sub, routing (OR-Tools), the delivery service and push/WhatsApp notifications are not implemented (`web` covers notices, metrics, reports and route ordering in a simple form). The README mentions a `develop` branch (Git Flow), but the repo currently has only `main`.

## Commands

Full stack (from the repo root):

```sh
cp .env.example .env                                   # replace the CHANGE_ME values
docker compose up --build -d --wait                    # web + 4 services + 2 PostgreSQL + MongoDB
docker compose exec auth python manage.py seed_demo    # one user per role, password = DEMO_PASSWORD
```

Ports: web 8000, auth 8001, pedidos 8002, tracking 8003, chatbot 8004. All serve `/health/`; the APIs also serve `/api/docs/` (Swagger) and `/api/schema/`.

Per service (each is an independent project; run from `services/<service>/`):

```sh
pip install -r requirements-dev.txt
USE_SQLITE=true pytest                                       # USE_SQLITE matters for auth and pedidos
USE_SQLITE=true pytest tests/test_health.py                  # one file
USE_SQLITE=true pytest tests/test_health.py -k <name>        # one test
ruff check . && black --check . && isort --check .           # lint, as CI runs it (line length 100)
```

From the repo root:

```sh
python3 scripts/humo_web.py <DEMO_PASSWORD> [URL]       # log in as each role (default http://localhost:8000)
PYTHON=python scripts/export_openapi.sh    # regenerate docs/api/*.yaml; needs every service's deps in that interpreter
npx newman run postman/Entregable-2.postman_collection.json \
  -e postman/Entregable-2-local.postman_environment.json --env-var "demo_password=<DEMO_PASSWORD>"
```

Google Cloud (Cloud Run + Cloud SQL + MongoDB Atlas), from the repo root with `gcloud` logged in:

```sh
cp .env.gcp.example .env.gcp            # PROYECTO, MONGO_URI; never commit it
scripts/desplegar_gcp.sh                 # APIs, IAM, secrets, Cloud SQL, then the 5 services
scripts/desplegar_gcp.sh web             # redeploy only some services
scripts/desplegar_gcp.sh semilla         # demo users via a Cloud Run job (DEMO_PASSWORD)
```

Service URLs are the deterministic `https://<servicio>-<número de proyecto>.<región>.run.app`; the script wires them into each service's env. `web` runs with `WEB_DETRAS_DE_PROXY=true` (without it, CSRF rejects every form behind Cloud Run's HTTPS). The APIs are public and rely on JWT. Login throttling in `auth` is per IP, and every call from `web` arrives with the same one, so on Cloud Run the limit is shared by all users.

CI (`.github/workflows/services.yml`, Python 3.14) runs lint + pytest per service, then an e2e job: compose up, `seed_demo`, newman. An API behaviour change therefore usually touches the service tests, the Postman collection and `docs/api/`.

## Architecture

Monorepo of Django + DRF microservices under `services/`. Each has its own Dockerfile, requirements, `pyproject.toml`, settings package (`<service>/`) and app (`<service>_api/`). There is **no shared library**.

| Service | Storage | Data access |
|---|---|---|
| auth | PostgreSQL | Django ORM, custom `User` with `rol`, simplejwt with refresh blacklist |
| pedidos | PostgreSQL | Django ORM, `ModelViewSet`s |
| tracking | MongoDB | `pymongo` directly: `Repository` in `mongo.py`, generic `MongoViewSet` in `views.py` |
| chatbot | MongoDB | `pymongo` directly, plain `APIView`s |
| web | none | Django views + templates; calls the APIs with `requests` |

The Mongo services set `DATABASES = {}` and have no Django models or `contrib.auth`; their tests swap the client for `mongomock`. Services never read each other's databases; cross-service references are plain integer ids (`usuario_id`, `repartidor_id`, `pedido_id`).

### Auth across services

- `auth` signs HS256 JWTs with `JWT_SIGNING_KEY`, adding `email` and `role` claims (`TokenConRolSerializer`). The other services validate locally with the same key, with no call to `auth`, and build a lightweight `TokenUser` from the claims.
- `authentication.py` is **copied** in `pedidos`, `tracking` and `chatbot` (they differ only in the OpenAPI `target_class`). Apply fixes to all three.
- Roles: `cliente`, `repartidor`, `operador`, `gerente`, `admin_sistema`. Role sets are redeclared in each service's `permissions.py` / `views.py`.
- Row scoping: in pedidos, `AlcanceClienteMixin` limits `cliente` to its own records (via `Cliente.usuario_id`) and `repartidor` to assigned orders (no access to clientes/direcciones; orders carry nested read-only address and recipient data). A `cliente` may create its own ficha (`clientes/me/`), addresses and orders. In tracking, a `repartidor` reads and writes only its own records. In chatbot, non-staff only see their own conversations.

### Pedidos lifecycle

`Pedido.TRANSICIONES` defines the valid state changes. They go through `POST /api/pedidos/{id}/cambiar-estado/`, which also writes `HistorialEstado` in the same transaction.

### Chatbot

`views.ChatView` → provider from `llm.get_provider()` (`LLM_PROVIDER=mock`, rule-based and offline, or `gemini`) → tools in `services.py`, which call pedidos and tracking over HTTP.

- pedidos is queried with the **user's own token**, so its permissions apply. For location, the chatbot first verifies the order that way, then mints a 60 s token with role `servicio`, which tracking accepts only for `GET ubicaciones/ultima`. Keep that order.
- The model never supplies order data itself; it comes from the tools.
- A tool is registered in `HERRAMIENTAS` and `DECLARACIONES` (`escalar_a_humano` is handled inside `Ejecutor`). `MockProvider` needs its own rule to reach a new tool.
- A provider exception escalates the conversation to a human. Escalated conversations no longer call the LLM.
- `LLM_TIMEOUT_SECONDS` must stay below the gunicorn `--timeout` in the chatbot Dockerfile.

### Web

`services/web` has no database: JWTs live in a signed-cookie session. All HTTP goes through `web_app/api.py` (token refresh, error mapping); `middleware.py` turns unhandled API errors into pages. Views are split by role under `web_app/views/`, guarded by `requiere_rol`; the APIs remain the real authorization. `dominio.TRANSICIONES` mirrors `Pedido.TRANSICIONES`. Tests replace `requests.request` with the fake `Backend` in `tests/conftest.py`, so an API response shape change must be reflected there.

- Navigation per role lives in `sesion.NAVEGACION`: groups of sections, each listing the URL names that mark it active, so a new detail or form screen must be added to its section. Cliente and repartidor use `base_movil.html` (bottom tabs); the other roles use `base_panel.html` (grouped sidebar). `/cuenta/` is shared by all roles.
- Styles are split under `templates/estilos/` and inlined by `base.html` (no static files). Icons are an SVG sprite in `parciales/iconos.html`, used with `{% icono "nombre" %}`.
- The palette is built on the indigo `#525AFF` (variables `--i50`…`--i950` in `estilos/base.css`). The artifact "Plataforma paqueteria-ia" shows the previous design.

## Configuration

All secrets come from the environment. The root `.env` feeds docker compose; each service has its own `.env.example` listing its variables. A new variable also has to be passed through in `docker-compose.yml`.
