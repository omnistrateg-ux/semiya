from __future__ import annotations

from fastapi import FastAPI

from app.api.routers import api_router

app = FastAPI(title="Семейная ячейка — MVP-1", version="0.1.0")
app.include_router(api_router)


@app.get("/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok"}
