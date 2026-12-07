"""FastAPI application entry for XianWen."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from xianwen.web.routes import router

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="XianWen", version="0.1.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(router)


@app.get("/health")
def health() -> dict[str, str]:
    """Return a fixed health payload for smoke checks and CI."""
    return {"status": "ok", "service": "xianwen"}
