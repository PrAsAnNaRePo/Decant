from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.responses import Response
from decant_shared.models import ApiKey

from cache import rate_limit
from proxy import Gateway, ROUTES


@asynccontextmanager
async def lifespan(app: FastAPI):
    gateway = Gateway()
    app.state.gateway = gateway
    gateway.tracer.start()
    try:
        yield
    finally:
        await gateway.tracer.stop()
        await gateway.client.aclose()


app = FastAPI(title="Decant LLM Gateway", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post(ROUTES["chat"].path, name=ROUTES["chat"].name)
async def chat_completions(request: Request, key: ApiKey = Depends(rate_limit)) -> Response:
    return await request.app.state.gateway.handle(request, ROUTES["chat"], str(key.project_id))


@app.post(ROUTES["responses"].path, name=ROUTES["responses"].name)
async def responses(request: Request, key: ApiKey = Depends(rate_limit)) -> Response:
    return await request.app.state.gateway.handle(request, ROUTES["responses"], str(key.project_id))


@app.post(ROUTES["messages"].path, name=ROUTES["messages"].name)
async def messages(request: Request, key: ApiKey = Depends(rate_limit)) -> Response:
    return await request.app.state.gateway.handle(request, ROUTES["messages"], str(key.project_id))