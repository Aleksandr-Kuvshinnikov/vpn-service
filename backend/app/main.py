from fastapi import FastAPI
from app.api.v1.router import api_router
from contextlib import asynccontextmanager
from app.db.session import engine
from app.api.errors import register_exceptions_handlers
from app.integrations.remnawave.client import create_remnawave_http
from app.core.config import settings

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.remnawave_http = create_remnawave_http(settings)
    yield
    await app.state.remnawave_http.aclose()
    await engine.dispose()


app = FastAPI(title= "VPN Service", lifespan=lifespan)

app.include_router(api_router, prefix="/api/v1")

register_exceptions_handlers(app)

