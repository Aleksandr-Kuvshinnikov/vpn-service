from fastapi import FastAPI
from app.api.v1.router import api_router
from contextlib import asynccontextmanager
from app.db.session import engine




@asynccontextmanager
async def lifespan(app: FastAPI):

    yield
    await engine.dispose()


app = FastAPI(title= "VPN Service", lifespan=lifespan)

app.include_router(api_router, prefix="/api/v1")


