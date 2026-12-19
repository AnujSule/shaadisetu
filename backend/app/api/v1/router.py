"""Root router for API v1."""

from fastapi import APIRouter

from app.api.v1.audit import router as audit_router
from app.api.v1.auth import router as auth_router
from app.api.v1.collaboration import router as collaboration_router
from app.api.v1.conflicts import router as conflicts_router
from app.api.v1.events import router as events_router
from app.api.v1.guests import router as guests_router
from app.api.v1.health import router as health_router
from app.api.v1.layout import router as layout_router
from app.api.v1.optimize import router as optimize_router
from app.api.v1.venue import router as venue_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(events_router)
api_v1_router.include_router(collaboration_router)
api_v1_router.include_router(venue_router)
api_v1_router.include_router(layout_router)
api_v1_router.include_router(guests_router)
api_v1_router.include_router(conflicts_router)
api_v1_router.include_router(optimize_router)
api_v1_router.include_router(audit_router)
