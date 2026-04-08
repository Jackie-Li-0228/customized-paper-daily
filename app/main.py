import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response

from app.api.router import api_router
from app.db.base import init_db
from app.tasks.scheduler import build_scheduler

logging.basicConfig(level=logging.INFO)
scheduler = build_scheduler()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if not scheduler.running:
        scheduler.start()
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)


app = FastAPI(
    title="customized-paper-daily",
    version="0.1.0",
    lifespan=lifespan,
)
app.include_router(api_router)
WEB_DIR = Path(__file__).resolve().parent / "web"


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


@app.get("/healthz")
def healthcheck():
    return {"status": "ok"}
