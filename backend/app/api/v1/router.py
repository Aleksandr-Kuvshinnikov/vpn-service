"""Корневой роутер API версии v1: объединяет роутеры всех разделов."""

from fastapi import APIRouter

from app.api.v1 import auth, health, internal, payments, subscriptions, users

api_router = APIRouter()


api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(subscriptions.router)
api_router.include_router(internal.router)
api_router.include_router(payments.router)
