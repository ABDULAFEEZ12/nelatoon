"""Nelavista Animation Studio - web backend.

Run from the project root:
    uvicorn backend.app.main:app --port 8000
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api.routes import router
from .config import ROOT, get_settings
from .services.pipeline import Pipeline

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.pipeline = Pipeline(settings)
    logging.getLogger("nelavista").info("data=%s ai=%s render=%s", settings.data_dir, settings.ai_provider,
                                        settings.render_provider)
    yield


app = FastAPI(title="Nelavista Animation Studio", lifespan=lifespan)
app.include_router(router)
app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
