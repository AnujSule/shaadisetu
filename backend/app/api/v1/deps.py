"""Shared FastAPI dependencies for auth, RBAC, and service construction."""

from typing import Optional

from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.db import EventRepository, get_repository
from app.models.domain import EntityId, EventRole, User
from app.services.auth_service import AuthService
from app.services.collaboration_service import CollaborationService
from app.services.event_service import EventService
from app.services.exceptions import ForbiddenError, UnauthorizedError
from app.services.optimization_service import OptimizationService

_MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def get_auth_service(
    repo: EventRepository = Depends(get_repository),
    settings: Settings = Depends(get_settings),
) -> AuthService:
    return AuthService(repo, settings)


def get_collaboration_service(
    repo: EventRepository = Depends(get_repository),
    settings: Settings = Depends(get_settings),
) -> CollaborationService:
    return CollaborationService(repo, settings)


def _extract_token_with_source(
    request: Request, settings: Settings
) -> tuple[Optional[str], Optional[str]]:
    auth_header = request.headers.get("authorization")
    if auth_header:
        parts = auth_header.strip().split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            token = parts[1].strip()
            if token:
                return token, "bearer"
    cookie_token = request.cookies.get(settings.session_cookie_name)
    if cookie_token and cookie_token.strip():
        return cookie_token.strip(), "cookie"
    return None, None


def _check_cookie_csrf_origin(
    request: Request, settings: Settings, source: Optional[str]
) -> None:
    if source != "cookie" or request.method.upper() not in _MUTATING_METHODS:
        return
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins:
        raise ForbiddenError(f"Cross-origin state-changing request blocked for origin '{origin}'.")


def extract_session_token(request: Request, settings: Settings) -> Optional[str]:
    """Read opaque session token from Authorization Bearer header or HttpOnly cookie."""
    token, _source = _extract_token_with_source(request, settings)
    return token


def get_optional_current_user(
    request: Request,
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> Optional[User]:
    """Return the authenticated User, or None when auth is disabled (local/test mode)."""
    token, source = _extract_token_with_source(request, settings)
    _check_cookie_csrf_origin(request, settings, source)
    if not settings.auth_enabled:
        if token:
            try:
                return auth_service.authenticate_token(token)
            except UnauthorizedError:
                return None
        return None
    return auth_service.authenticate_token(token)


def require_current_user(
    request: Request,
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> User:
    """Require a valid authenticated user session regardless of auth_enabled toggle."""
    token, source = _extract_token_with_source(request, settings)
    _check_cookie_csrf_origin(request, settings, source)
    return auth_service.authenticate_token(token)


def _make_role_dependency(minimum_role: EventRole):
    def _check_role(
        event_id: EntityId,
        user: Optional[User] = Depends(get_optional_current_user),
        collab: CollaborationService = Depends(get_collaboration_service),
    ) -> Optional[EventRole]:
        return collab.require_event_role(event_id, user, minimum_role)

    return _check_role


require_event_viewer = _make_role_dependency(EventRole.VIEWER)
require_event_planner = _make_role_dependency(EventRole.PLANNER)
require_event_admin = _make_role_dependency(EventRole.ADMIN)
require_event_owner = _make_role_dependency(EventRole.OWNER)


def get_event_service(
    repo: EventRepository = Depends(get_repository),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> EventService:
    """Construct an EventService bound to the active repository and actor."""
    return EventService(repo, actor=current_user)


def get_optimization_service(
    repo: EventRepository = Depends(get_repository),
    current_user: Optional[User] = Depends(get_optional_current_user),
) -> OptimizationService:
    """Construct an OptimizationService bound to the active repository and actor."""
    return OptimizationService(repo, actor=current_user)
