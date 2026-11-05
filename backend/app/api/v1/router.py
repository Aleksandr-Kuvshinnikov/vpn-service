"""Корневой роутер API версии v1: объединяет роутеры всех разделов."""

from fastapi import APIRouter

from app.api.v1 import app_version, auth, health, internal, me, payments, plans

api_router = APIRouter()


api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(me.router)
api_router.include_router(plans.router)
api_router.include_router(app_version.router)
api_router.include_router(internal.router)
api_router.include_router(payments.router)
