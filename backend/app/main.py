from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.models.database import init_db
from app.routers import auth, data, local
from app.services.processing_queue import processing_queue
from app.services.teracyte_client import teracyte_client

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    force=True,  # override any prior config (e.g. uvicorn's dictConfig)
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Startup: run migrations, open httpx pool, launch CLAHE worker.
    Shutdown: cancel worker, close pool.
    """
    await asyncio.to_thread(init_db)  # Alembic is sync — run off the event loop

    # Alembic's fileConfig resets root logger to WARNING — reapply our config.
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        force=True,
    )
    logger.info("Database initialised at %s", settings.database_url)

    await teracyte_client.start()

    worker_task = asyncio.create_task(processing_queue.run(), name="clahe-worker")
    logger.info("Application startup complete")

    yield

    logger.info("Shutting down…")
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        pass

    await teracyte_client.stop()
    logger.info("Shutdown complete")


app = FastAPI(
    title="TeraCyte Dashboard API",
    description="Proxy + local persistence for the TeraCyte API. JWT auth, snapshot cache, CLAHE.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth.router)
app.include_router(data.router)
app.include_router(local.router)


@app.middleware("http")
async def log_requests(request: Request, call_next) -> Response:
    """Log method, path, status and elapsed time. 4xx→WARNING, 5xx→ERROR, else→DEBUG."""
    t0 = time.perf_counter()
    response: Response = await call_next(request)
    elapsed_ms = (time.perf_counter() - t0) * 1000

    msg = "%s %s → %d  (%.0fms)", request.method, request.url.path, response.status_code, elapsed_ms

    if response.status_code >= 500:
        logger.error(*msg)
    elif response.status_code >= 400:
        logger.warning(*msg)
    else:
        logger.debug(*msg)

    return response


@app.get("/health", tags=["ops"])
def health() -> dict:
    return {"status": "ok", "version": app.version}
