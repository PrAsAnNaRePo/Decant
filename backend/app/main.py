from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.auth.apis import router as auth_router
from app.admin import ensure_first_admin
from app.clickhouse import connect
from app.db import SessionLocal
from app.evals.apis import overview_router as eval_overview_router
from app.evals.apis import router as evals_router
from app.keys.apis import router as keys_router
from app.projects.apis import router as projects_router
from app.datasets.apis import router as datasets_router
from app.settings import settings
from app.traces.apis import router as traces_router

log = logging.getLogger(__name__)
SESSION_MAX_AGE_SECONDS = 7 * 24 * 60 * 60


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with SessionLocal() as session:
        await ensure_first_admin(
            session, settings.admin_email, settings.admin_password, settings.admin_name
        )
    clickhouse = None
    try:
        clickhouse = await connect()
    except Exception as exc:
        log.warning("ClickHouse unavailable at startup: %s", exc)
    app.state.clickhouse = clickhouse
    try:
        yield
    finally:
        if clickhouse is not None:
            await clickhouse.close()


app = FastAPI(title="Decant API", lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    session_cookie="decant_session",
    same_site="lax",
    https_only=settings.cookie_secure,
    max_age=SESSION_MAX_AGE_SECONDS,
)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(projects_router, prefix="/api/v1")
app.include_router(keys_router, prefix="/api/v1")
app.include_router(traces_router, prefix="/api/v1")
app.include_router(evals_router, prefix="/api/v1")
app.include_router(eval_overview_router, prefix="/api/v1")
app.include_router(datasets_router, prefix="/api/v1")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
