# TeraCyte Dashboard — Implementation Roadmap

## Phase 1: Core Auth & Polling ✅

- [x] FastAPI proxy for all TeraCyte auth + data endpoints
- [x] Pydantic schemas for request/response typing
- [x] SQLite schema + persistence service
- [x] `/api/snapshot` combined fetch + persist-on-new
- [x] Frontend auth context with login form
- [x] Token refresh interceptor (401 → refresh → retry once)
- [x] Proactive refresh before `expires_in`
- [x] Refresh dedup lock (in-flight promise reuse)
- [x] Protected route guard (App shows Login vs Dashboard)

## Phase 2: Dashboard UI ✅

- [x] Desktop layout (min-width 1024px)
- [x] Live image viewer with `image_id` + timestamp header
- [x] Metrics cards: intensity_average, focus_score, classification_label
- [x] 256-bin histogram chart (Recharts BarChart)
- [x] Poll `/api/snapshot` every 5s; skip render when `image_id` unchanged
- [x] Loading / error / reconnecting states with exponential backoff

## Phase 3: History & Stats ✅

- [x] History slide-out panel fed by `/api/history` (paginated)
- [x] Click history row → load snapshot + fetch image via `/api/history/{id}/image`
- [x] Stats widget: total images, avg intensity, avg focus, classification breakdown
- [x] SQL aggregates for stats (no full-table scan)
- [ ] Seed `data/data.db` with sample rows for demo submission

## Phase 4: Image Processing ✅

- [x] Backend CLAHE endpoint (`/api/process/{image_id}`)
- [x] Background CLAHE queue + DB cache
- [x] Original / Processed toggle in UI (live + history)
- [x] Lazy-fetch processed image on toggle

## Phase 5: Polish & Deliverables 🔄

- [x] Visual design (dark microscopy theme)
- [x] Transitions for new image arrival (flash animation)
- [x] Docker-compose (nginx frontend + multi-worker backend)
- [x] Architecture diagram in README
- [x] Bearer auth on local DB routes
- [x] `.env.example` (no credentials in source)
- [x] 403 handling (backend + frontend)
- [ ] Include `data/data.db` or SQL dump in repo
- [ ] Screenshots / optional demo video

## Phase 6: Bonus — AI-Driven Dev Tools

- [ ] Generate dependency graph (artifacts/dependency-graph.dot)
- [ ] Run lint (ruff + eslint) and save reports to artifacts/
- [ ] Add GitHub Actions CI (lint + typecheck)
- [ ] Document MCP artifacts in README

## Testing Checklist

- [x] Login with credentials succeeds
- [x] Access token expiry triggers silent refresh (proactive + reactive)
- [x] Refresh failure redirects to login with message
- [x] New `image_id` updates image, metrics, histogram
- [x] Same `image_id` does not flicker UI
- [x] History grows only on new images
- [x] History row click shows persisted image
- [x] CLAHE toggle shows visibly different image
- [x] Desktop layout; mobile shows "desktop only" message
- [ ] `docker compose up` works from clean clone
- [ ] Basic pytest + Vitest suite
