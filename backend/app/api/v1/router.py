from fastapi import APIRouter
from app.api.v1 import health
from app.api.v1 import auth
from app.api.v1 import users
from app.api.v1 import subscriptions

api_router = APIRouter()


api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)

api_router.include_router(subscriptions.router)