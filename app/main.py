from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routers import api_router
from app.core.config import get_settings
from app.modules.family_auth.service import avatars_dir

WEB_DIR = Path(__file__).resolve().parent / "web"

app = FastAPI(title="Семейная ячейка — MVP-1", version="0.1.0")
app.include_router(api_router)

# Веб-интерфейс: лёгкий SPA без сборки, отдаётся самим приложением.
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
# Загруженные аватары (каталог создаётся при старте).
app.mount(
    "/media/avatars", StaticFiles(directory=avatars_dir()), name="avatars"
)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/sw.js", include_in_schema=False)
def service_worker() -> FileResponse:
    # Service worker обязан отдаваться с корня — иначе его scope будет /static/.
    return FileResponse(WEB_DIR / "sw.js", media_type="application/javascript")


@app.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/meta/config", tags=["meta"])
def meta_config() -> dict[str, str]:
    """Публичная конфигурация для фронтенда (адрес для инвайт-ссылок и QR)."""
    return {"base_url": get_settings().base_url}
