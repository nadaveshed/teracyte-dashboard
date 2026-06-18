# TeraCyte Dashboard

A live microscopy dashboard for the TeraCyte home assignment. You log in, the app polls the hosted API for new images, shows metrics and a histogram, keeps a local history in SQLite, and lets you flip between the original frame and a CLAHE-processed version.

Stack: **FastAPI** backend (thin proxy + persistence), **React + TypeScript** frontend, **Docker** for a one-command run.

---

## Running it

**Prerequisites:** Python 3.12+, Node 20+, or just Docker.

### Local dev

```bash
# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # add your TERACYTE_USERNAME / TERACYTE_PASSWORD
uvicorn app.main:app --reload --port 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

App: http://localhost:5173 (Vite proxies `/api` → backend on 8000).

### Docker

```bash
copy backend\.env.example backend\.env   # fill in credentials
docker compose up --build
```

| What | URL |
|------|-----|
| Frontend | http://localhost:5173 |
| API | http://localhost:8000 |
| Swagger | http://localhost:8000/docs |

The DB lives in a Docker volume (`db_data`). First run starts empty — leave it polling for a minute or two and history will populate.

---

## How it's wired

```
Browser (React)
  Login → AuthProvider (JWT in sessionStorage, auto-refresh)
  Dashboard → TanStack Query polls /api/snapshot every 5s
    image + metrics + histogram + history drawer
        │
        ▼
FastAPI (1 uvicorn worker)
  routers → controllers → services / repositories
  SnapshotCache (4s TTL)     — one upstream fetch even with many tabs
  TeracyteClient (httpx)     — connection pool to the hosted API
  ProcessingQueue            — CLAHE in a background thread
  SQLite (WAL)               — history, stats, processed image cache
        │
        ▼
TeraCyte hosted API (GCP Cloud Run)
```

I added a combined **`GET /api/snapshot`** endpoint that fetches `/api/image` and `/api/results` in parallel, checks the IDs match, persists new rows, and returns everything in one response. The frontend only talks to that instead of juggling two calls itself.

---

## A few choices I made

**Polling, not WebSockets** — the assignment API is REST-only. Five-second polling with TanStack Query felt like the right fit. The backend cache (4s TTL, double-checked lock) means ten open tabs still only hit TeraCyte once per window.

**SQLite** — zero extra infrastructure, WAL mode handles our read-heavy pattern fine. Swapping to Postgres later is mostly a `DATABASE_URL` change.

**sessionStorage for tokens** — survives F5, clears when you close the tab. I refresh proactively ~15s before the 60s access token expires so you rarely see a 401 in normal use.

**CLAHE over global histogram equalization** — microscopy images have uneven brightness. CLAHE (`clipLimit=2.0`, 8×8 tiles) brings out detail in flat regions without blowing out bright areas.

**Single uvicorn worker** — the in-memory cache and CLAHE queue are per-process. More workers = duplicate upstream calls. Scale-out would need Redis for shared state first.

**fetch, not Axios** — the API surface is small; native fetch + a thin wrapper is enough.

---

## Dealing with the flaky upstream API

The TeraCyte server intentionally throws bad responses (504s, missing fields, corrupt PNGs, mismatched image/results IDs). That's part of the assignment — they want to see how you handle it.

On the backend I retry transient 5xx up to twice with a short backoff, re-fetch on image/results ID mismatch, and turn malformed JSON into a 502 instead of crashing. Corrupt images fail CLAHE gracefully (422) and the UI shows a placeholder instead of a broken `<img>`.

If something still slips through, the dashboard shows a short error banner and recovers on the next poll.

---

## Project layout

```
backend/app/
  main.py              — FastAPI app, lifespan, logging
  routers/             — HTTP only
  controllers/         — business logic
  repositories/        — SQL queries
  services/            — TeraCyte client, cache, CLAHE queue
  models/              — SQLAlchemy + Pydantic schemas

frontend/src/
  api/client.ts        — typed fetch wrapper
  hooks/AuthProvider   — login, logout, withAuth, token refresh
  hooks/useSnapshot    — TanStack Query polling
  pages/               — LoginPage, DashboardPage
```

Migrations run automatically on startup via Alembic (`alembic upgrade head` in the lifespan hook).

---

## Database

One table, `image_records`, keyed by `image_id` from the API:

```sql
CREATE TABLE image_records (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    image_id               VARCHAR(64) UNIQUE NOT NULL,
    timestamp              DATETIME NOT NULL,
    intensity_average      FLOAT NOT NULL,
    focus_score            FLOAT NOT NULL,
    classification_label   VARCHAR(64) NOT NULL,
    histogram_json         TEXT NOT NULL,
    image_data_base64      TEXT,
    processed_image_base64 TEXT,
    created_at             DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

New images are inserted with `INSERT OR IGNORE` so duplicates are cheap. Stats (`/api/stats`) use SQL aggregates — no loading every row into memory.

---

## API

| Method | Path | Notes |
|--------|------|-------|
| POST | `/api/auth/login` | Proxies to TeraCyte |
| POST | `/api/auth/refresh` | Proxies to TeraCyte |
| GET | `/api/auth/me` | Proxies to TeraCyte |
| GET | `/api/image` | Proxies to TeraCyte |
| GET | `/api/results` | Proxies to TeraCyte |
| GET | `/api/snapshot` | Parallel fetch + persist + combined response |
| GET | `/api/history` | Local DB, paginated |
| GET | `/api/history/{id}/image` | Stored original PNG |
| GET | `/api/stats` | AVG / COUNT / GROUP BY |
| GET | `/api/process/{id}` | CLAHE result (cached after first run) |
| GET | `/health` | `{"status":"ok"}` |

All protected routes expect `Authorization: Bearer <token>`.

---

## Image processing

CLAHE runs server-side with OpenCV. When a new image lands, it goes into an `asyncio.Queue` and gets processed in a thread pool so the API stays responsive. The result is saved in the DB — toggling "Processed" on the frontend is instant after the first time.

---

## Tests

```bash
cd backend && pytest tests/ -v
cd frontend && npm test
```

Backend covers auth utils, image repository, and CLAHE. Frontend covers the API client and auth flow (login, refresh dedup, 403 logout).

---

## Assumptions

- TeraCyte is the only image source — no upload, no editing.
- Desktop only (≥1024px viewport), per the assignment spec.
- Single user per session, no RBAC.
- Short token lifetime is intentional; refresh handles it.

---

## If I had more time

- Redis for cache/queue so multiple workers actually help
- GitHub Actions CI
- CSV export from history
- Push updates if the upstream API ever adds WebSocket/SSE

---

MIT — home assignment submission.
