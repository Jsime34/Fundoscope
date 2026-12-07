"""FastAPI application. Run with: uv run uvicorn fundoscope.api.main:app --reload --port 8020

The background job worker (FR-13) starts and stops with the app. When the web app is built
(`frontend/dist`, always in the Docker image), the app serves it too, compressed like the API.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from fundoscope import __version__
from fundoscope.api import jobs as jobs_api
from fundoscope.api.history import router as history_router
from fundoscope.api.valley import router as valley_router
from fundoscope.api.web import serve_web_app
from fundoscope.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Run the job worker while the app runs."""
    worker = jobs_api.make_worker()
    worker.start()
    app.state.worker = worker
    yield
    worker.stop()
    del app.state.worker


app = FastAPI(title="Fundoscope API", version=__version__, lifespan=lifespan)
# Text (JSON, the web app's scripts) shrinks to a quarter or less: it matters on a phone (FR-15).
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)
app.include_router(history_router)
app.include_router(jobs_api.router)
app.include_router(valley_router)


@app.exception_handler(OperationalError)
def database_unavailable(request: Request, exc: OperationalError) -> JSONResponse:
    """The database is down (or unreachable): say so instead of a bare 500."""
    return JSONResponse(
        status_code=503,
        content={"detail": "The database isn't available. Is the PostGIS container running?"},
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Last: the web app answers every GET that no route above answers.
serve_web_app(app, get_settings().web_dir)
