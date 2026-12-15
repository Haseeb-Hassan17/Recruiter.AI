"""Collects all route modules. Add new routers here as phases begin."""

from fastapi import APIRouter

from app.api.routes import candidates, health, jobs, me

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(me.router)
api_router.include_router(jobs.router)
api_router.include_router(candidates.router)
