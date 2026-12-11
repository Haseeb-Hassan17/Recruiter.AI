"""Collects all route modules. Add new routers here as phases begin."""

from fastapi import APIRouter

from app.api.routes import health

api_router = APIRouter()
api_router.include_router(health.router)
