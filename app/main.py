import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import Base, engine
from app.modules.finance import models as finance_models  # noqa: F401
from app.modules.finance.router import router as finance_router
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.identity.router import router as identity_router

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = FastAPI(title=settings.app_name, version="0.1.0", description="API de finanzas personales en MXN")
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip()],
                   allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE"],
                   allow_headers=["Authorization", "Content-Type"])
app.include_router(identity_router, prefix=settings.api_v1_prefix)
app.include_router(finance_router, prefix=settings.api_v1_prefix)


@app.on_event("startup")
def create_development_schema() -> None:
    # Solo bootstrap local; despliegues deben aplicar Alembic explícitamente.
    if settings.app_env == "development":
        Base.metadata.create_all(bind=engine)


@app.get("/health/live", tags=["Operación"])
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["Operación"])
def readiness() -> dict[str, str]:
    from sqlalchemy import text

    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ready"}
