# TeraCyte Dashboard

Live microscopy image dashboard with JWT auth, controlled polling, 256-bin histogram, local persistence, and CLAHE image processing.

---

## Quick Start

### Prerequisites

- Python 3.12+ and Node.js 20+
- (Optional) Docker & docker-compose

### Local Development

```bash
# 1. Backend
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows: Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # then fill in TERACYTE_USERNAME / TERACYTE_PASSWORD
uvicorn app.main:app --reload --port 8000

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173).

### Docker (production-like)

```bash
# copy and fill credentials first
copy backend/.env.example backend/.env

docker compose up --build
```

| Service | URL |
|---------|-----|
| Frontend (nginx) | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  Browser  (React 19 + TypeScript + TanStack Query)          │
│                                                             │
│  LoginPage ──► AuthProvider (JWT in sessionStorage)           │
│                    │                                         │
│                    ▼                                         │
│  Dashboard ◄── useSnapshot (TanStack Query, 5s refetch)     │
│    ├── ImageViewer  (Original / CLAHE toggle)               │
│    ├── MetricCards  (intensity · focus · classification)     │
│    ├── Histogram    (256-bin Recharts BarChart)              │
│    └── HistoryDrawer (paginated, click to view)             │
└─────────────────────────────────────────────────────────────┘
           │  HTTP (Vite proxy dev / nginx prod)
           ▼
┌─────────────────────────────────────────────────────────────┐
│  FastAPI Backend  (Python 3.12, uvicorn, 1 worker)          │
│                                                             │
│  Routers → Controllers → Services / Repositories           │
│                                                             │
│  SnapshotCache  ──  double-checked locking, TTL 4s          │
│  TeracyteClient ──  persistent httpx connection pool        │
│  ProcessingQueue── asyncio.Queue → CLAHE in thread pool     │
│  TokenAuthCache ──  /me validation cache, TTL 30s           │
│                                                             │
│  SQLite (WAL mode)   ◄── data/data.db  (Docker volume)     │
└─────────────────────────────────────────────────────────────┘
           │  HTTPS
           ▼
┌─────────────────────────────────────────────────────────────┐
│  TeraCyte Hosted API  (GCP Cloud Run)                       │
│  POST /api/auth/login   POST /api/auth/refresh              │
│  GET  /api/auth/me      GET  /api/image  GET /api/results   │
└─────────────────────────────────────────────────────────────┘
```

---

## Design Decisions & Tradeoffs

### Why polling instead of WebSockets?

The TeraCyte server exposes REST polling endpoints only — there is no WebSocket or SSE interface. Polling every 5 seconds was chosen as the simplest, most reliable integration strategy. The backend `/api/snapshot` endpoint coalesces concurrent browser polls through a 4-second TTL cache (double-checked locking) so upstream traffic stays constant regardless of how many tabs are open.

### Why SQLite instead of PostgreSQL?

The assignment requires zero-infrastructure local persistence. SQLite with WAL journal mode supports concurrent readers with a single writer — exactly the access pattern here (frequent reads, occasional new-image writes). A PostgreSQL migration would require only changing `DATABASE_URL` and removing `connect_args={"check_same_thread": False}`.

### Why sessionStorage instead of localStorage?

Tokens are persisted in `sessionStorage` so a page reload keeps the user signed in for the current tab. Unlike `localStorage`, the session is cleared when the tab closes. `localStorage` would survive browser restarts but is more exposed to long-lived XSS theft. The proactive refresh mechanism (15 s buffer before `expires_in`) compensates for the short 60 s access-token lifetime.

### Why CLAHE instead of simple histogram equalization?

Global histogram equalization stretches contrast across the entire image, which saturates bright regions and fails to reveal structure in low-contrast areas. CLAHE applies equalization locally in 8×8-pixel tiles with `clipLimit=2.0` to bound noise amplification. For microscopy images — which often have spatially varying brightness — this reveals cellular structure that global EQ would obscure.

### Why a single uvicorn worker?

The in-process `SnapshotCache` and `ImageProcessingQueue` are per-process. Multiple workers would each maintain an independent cache, causing redundant upstream fetches and duplicate CLAHE work. The single-worker constraint is documented in `docker-compose.yml`. The correct scale-out path is to extract the cache and queue to Redis/Redis Streams before increasing `UVICORN_WORKERS`.

### Why no Axios / TanStack Query in frontend?

Frontend uses TanStack Query (`@tanstack/react-query`) for snapshot polling — automatic refetch, background-refresh, and stale-while-revalidate semantics out of the box. The HTTP layer uses native `fetch` which is sufficient for this API surface; Axios would add ~50 KB for no functional gain.

### Resilience against TeraCyte's intentional fault injection

The TeraCyte assignment server deliberately injects failures to test client robustness:

| Failure type | Example | Handling |
|---|---|---|
| Simulated gateway error | `{"detail": "Simulated server error 504"}` | Auto-retry up to 2× (300 ms / 600 ms back-off) |
| Incomplete payload | `{"image_id": "img_xxx"}` — missing fields | `_parse()` catches `ValidationError` → `TeracyteClientError(502)` → retried |
| Malformed JSON | Truncated / invalid response body | `_parse()` catches `JSONDecodeError` → `TeracyteClientError(502)` → retried |
| Corrupt image PNG | Invalid base64 chars or bytes OpenCV cannot decode | CLAHE returns 422; frontend shows a placeholder instead of a broken `<img>` |
| Image/results ID mismatch | `/api/image` and `/api/results` return different IDs (mid-update race) | Parallel fetch retried up to 2× |

All four failure modes are handled transparently in the backend before the error reaches the browser. Only if all retries fail does a `502` propagate to the frontend, which shows a brief error banner and recovers automatically on the next 5-second poll.

---

## Project Structure

```
teracyte-dashboard/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, lifespan, CORS, request logging
│   │   ├── config.py            # Pydantic Settings (env-driven)
│   │   ├── models/
│   │   │   ├── database.py      # SQLAlchemy ORM, WAL setup, auto-migration
│   │   │   └── schemas.py       # Pydantic request/response models
│   │   ├── routers/             # HTTP layer only — parse, delegate, respond
│   │   │   ├── auth.py
│   │   │   ├── data.py
│   │   │   └── local.py
│   │   ├── controllers/         # Business logic, orchestration
│   │   │   ├── auth_controller.py
│   │   │   ├── data_controller.py
│   │   │   └── local_controller.py
│   │   ├── repositories/
│   │   │   └── image_repository.py   # All SQLAlchemy queries
│   │   ├── services/
│   │   │   ├── teracyte_client.py    # httpx connection pool
│   │   │   ├── snapshot_cache.py     # In-process TTL cache
│   │   │   ├── processing_queue.py   # asyncio.Queue + CLAHE worker
│   │   │   └── image_processing.py   # OpenCV CLAHE
│   │   └── utils/
│   │       ├── http.py          # Bearer extraction, error mapping
│   │       └── auth.py          # Token validation + 30s cache
│   ├── tests/
│   ├── requirements.txt
│   ├── .env.example
│   └── Dockerfile
├── frontend/
│   └── src/
│       ├── api/client.ts        # Typed fetch wrapper
│       ├── hooks/
│       │   ├── useAuth.tsx      # JWT context: login, logout, withAuth
│       │   └── usePolling.ts    # Legacy (replaced by TanStack Query)
│       ├── pages/
│       │   ├── LoginPage.tsx
│       │   └── DashboardPage.tsx
│       └── types/api.ts
├── data/                        # SQLite volume (gitignored except .gitkeep)
├── artifacts/                   # AI/MCP dev tool outputs
├── docker-compose.yml
└── README.md
```

---

## Local Database Schema

```sql
CREATE TABLE image_records (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    image_id             VARCHAR(64) UNIQUE NOT NULL,     -- natural key from API
    timestamp            DATETIME NOT NULL,
    intensity_average    FLOAT NOT NULL,
    focus_score          FLOAT NOT NULL,
    classification_label VARCHAR(64) NOT NULL,
    histogram_json       TEXT NOT NULL,                   -- JSON [256 ints]
    image_data_base64    TEXT,                            -- raw PNG, for CLAHE
    processed_image_base64 TEXT,                          -- CLAHE output cache
    created_at           DATETIME DEFAULT CURRENT_TIMESTAMP
);
-- Indexes: image_id (UNIQUE), timestamp, classification_label
```

Schema changes are applied automatically on startup via idempotent `ALTER TABLE ADD COLUMN` migrations in `database.py`.

---

## API Reference

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/auth/login` | — | Proxy login → TeraCyte |
| POST | `/api/auth/refresh` | — | Proxy token refresh |
| GET | `/api/auth/me` | Bearer | Proxy current user |
| GET | `/api/image` | Bearer | Proxy latest image |
| GET | `/api/results` | Bearer | Proxy metrics + histogram |
| GET | `/api/snapshot` | Bearer | Fetch both, persist if new, return combined |
| GET | `/api/history` | Bearer | Paginated local history (`limit`, `offset`) |
| GET | `/api/history/{image_id}/image` | Bearer | Persisted original image |
| GET | `/api/stats` | Bearer | SQL-aggregate stats |
| GET | `/api/process/{image_id}` | Bearer | CLAHE-processed PNG (cached) |
| GET | `/health` | — | `{"status":"ok"}` |

---

## Image Processing

**CLAHE** (Contrast Limited Adaptive Histogram Equalization) via OpenCV.

- Applied server-side; result cached in the DB so repeat requests are instant
- Background processing: new images are queued immediately after `/api/snapshot`; CLAHE runs in a thread pool via `asyncio.to_thread` to keep the event loop free
- Frontend shows an **Original / Processed** toggle; the processed image is lazy-fetched on first toggle click

Parameters: `clipLimit=2.0`, `tileGridSize=(8,8)` — tuned for microscopy images with localized contrast variation.

---

## Key Implementation Highlights

| Concern | Solution |
|---------|----------|
| Cache stampede prevention | Double-checked locking in `SnapshotCache` — single upstream call per 4s window regardless of concurrent requests |
| Refresh dedup | `refreshPromiseRef` in `useAuth` — concurrent 401s share one in-flight refresh promise |
| Proactive token refresh | `setInterval` checks `expires_in - 15s` buffer; no avoidable 401s |
| Blocking I/O off event loop | All SQLAlchemy calls wrapped in `asyncio.to_thread`; CLAHE in thread pool |
| SQLite concurrency | WAL journal mode — concurrent readers never block on a writer |
| 403 / session expiry | `withAuth` catches 403 and propagates to `logout()`; `usePolling` stops and redirects |

---

## Assumptions

1. The TeraCyte server is the single source of truth for images — no local image upload or editing.
2. Desktop-only layout (≥1024px) is acceptable per the assignment spec.
3. A single authenticated user per session; no multi-tenant or RBAC requirements.
4. The 60 s token expiry is intentional (assignment spec) — proactive refresh handles it transparently.

---

## Future Improvements

| Priority | Item |
|----------|------|
| High | Replace in-process cache/queue with Redis for horizontal scaling |
| High | Full Alembic migration history for schema evolution |
| Medium | WebSocket / SSE if the upstream API ever adds push support |
| Medium | Vitest + pytest CI on GitHub Actions |
| Medium | Export history as CSV |
| Low | Dark/light theme toggle |
| Low | Per-image metadata annotations |

---

## Running Tests

```bash
# Backend
cd backend
pytest tests/ -v

# Frontend
cd frontend
npm test
```

---

## License

MIT — home assignment submission.
