from fastapi import FastAPI
from app.api.v1.router import api_router
from contextlib import asynccontextmanager
from app.db.session import engine
from app.api.errors import register_exceptions_handlers



@asynccontextmanager
async def lifespan(app: FastAPI):
    """Освобождает пул соеденения с бд"""
    yield
    await engine.dispose()


app = FastAPI(title= "VPN Service", lifespan=lifespan)

app.include_router(api_router, prefix="/api/v1")

register_exceptions_handlers(app)

