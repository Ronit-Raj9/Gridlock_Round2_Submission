# backend/

Server-side for Praharī — **FastAPI** (the only backend; Streamlit dropped).

- **`precompute.py`** — frame builder + PURE re-solve helpers, re-used by the FastAPI `/frames`, `/optimize`, `/simulate` endpoints. Called by `ml/run_all.py` to write `frames.pkl`.
- **FastAPI service (to build, PRODUCTION_STACK.md §10):** wraps `ml/src` — routers `/forecast /optimize /divert /simulate /incidents /chat /stream /briefing`, Pydantic-AI agents → LiteLLM, SSE via sse-starlette. Add as `backend/main.py` + `backend/routers/`.

Imports the ML/OR core from `ml/src` (path-bootstrapped). Does NOT duplicate model/OR logic. Old Streamlit demo archived at `docs/archieve/streamlit_dashboard.py.bak`.

## Run

From the **project root** (`Round_2/`), using the aisehack env:

```bash
# 1. install the FastAPI stack on top of the ml/ env (one-time)
/home/raj/anaconda3/envs/aisehack/bin/pip install -r backend/requirements.txt

# 2. (optional) configure — defaults run fully offline
cp backend/.env.example backend/.env

# 3. run the API  (module is backend.main:app, started from ROOT)
/home/raj/anaconda3/envs/aisehack/bin/uvicorn backend.main:app --reload --port 8000
```

OpenAPI/Swagger at `http://localhost:8000/docs`. Artifacts (`ml/artifacts/*`) load
once at startup into `app.state.appctx`.

### Config (pydantic-settings, prefix `PRAHARI_`)

| var | default | meaning |
|---|---|---|
| `PRAHARI_ENV` | `contest` | environment label |
| `PRAHARI_ENABLE_LLM` | `false` | enable LLM (template fallback when off) |
| `PRAHARI_ENABLE_VALKEY` | `false` | use Valkey/redis cache (in-process when off) |
| `PRAHARI_CORS_ORIGINS` | `["*"]` | JSON list of allowed origins |
| `PRAHARI_VALKEY_URL` | `redis://localhost:6379` | Valkey URL |

### Read-side endpoints (Agent A)

| method | path | notes |
|---|---|---|
| GET | `/health` | `{status:"ok"}` |
| GET | `/ready` | `{ready:bool}` — true once artifacts loaded |
| GET | `/corridors` | `Corridor[]` (id,name,lat,lon,zone) |
| GET | `/forecast?date&shift` | LEARNED demand rows (λ_point, λ_upper, conf) |
| GET | `/frames?date` | precomputed replay frames, grouped by shift→p |
| GET | `/staffing?date&shift` | PRESCRIBED Erlang-C (officers, utilization, p_wait) |

`shift` is the API id **1/2/3** (06-14 / 14-22 / 22-06); mapped to internal 0/1/2.
`date` defaults to the first demo date; unknown dates → RFC-7807 `422`.

### Tests

```bash
/home/raj/anaconda3/envs/aisehack/bin/python -m pytest backend/tests -q
```
