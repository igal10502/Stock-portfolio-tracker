"""FastAPI app: creates the tables on startup and mounts the pages.

Run locally with:  uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.db import init_db
from app.routes import dashboard, holdings, import_export


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Stock Portfolio & Dividend Tracker", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
app.include_router(dashboard.router)
app.include_router(holdings.router)
app.include_router(import_export.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
