from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config import settings
from app.db import Base, engine
from app.models import Account, User  # noqa: F401  (registers models)
from app.routers import accounts, groups, transfers, users


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def create_app() -> FastAPI:
    app = FastAPI(
        title="olla — pagos entre personas con contexto",
        description=(
            "Un mini sistema P2P para mover plata entre personas con el contexto "
            "que los bancos no entienden: cumpleaños, arriendo, cuentas divididas. "
            "Reto técnico HabiCapital — practicantes 2026-Q2."
        ),
        version="0.1.0",
    )

    @app.get("/", include_in_schema=False)
    def root() -> JSONResponse:
        return JSONResponse(
            {
                "app": settings.app_name,
                "currency": settings.currency,
                "docs": "/docs",
            }
        )

    @app.get("/health", tags=["meta"])
    def health() -> dict:
        return {"status": "ok"}

    app.include_router(users.router)
    app.include_router(accounts.router)
    app.include_router(transfers.router)
    app.include_router(groups.router)

    return app


init_db()
app = create_app()
