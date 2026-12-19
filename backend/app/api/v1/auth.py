"""Authentication, session management, and personal invitation acceptance endpoints."""

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.v1.deps import (
    extract_session_token,
    get_auth_service,
    require_current_user,
)
from app.config import Settings, get_settings
from app.models.api import (
    AcceptInvitationRequest,
    AuthMeResponse,
    AuthSessionResponse,
    EventInvitationsResponse,
    LoginRequest,
    RegisterRequest,
)
from app.models.domain import EventMember, User
from app.services.auth_service import AuthService
from app.services.exceptions import UnauthorizedError
from app.services.realtime import broadcaster

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )


@router.post(
    "/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_account(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthSessionResponse:
    """Register a new organizer account, create a session, and set an HttpOnly cookie."""
    user, token, expires_at = auth_service.register(
        email=payload.email,
        display_name=payload.display_name,
        password=payload.password,
        user_agent=request.headers.get("user-agent"),
    )
    _set_session_cookie(response, token, settings)
    return AuthSessionResponse(user=user, token=token, expires_at=expires_at)


@router.post("/login", response_model=AuthSessionResponse)
def login_account(
    payload: LoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthSessionResponse:
    """Authenticate with email and password and issue an opaque server-side session."""
    user, token, expires_at = auth_service.login(
        email=payload.email,
        password=payload.password,
        user_agent=request.headers.get("user-agent"),
    )
    _set_session_cookie(response, token, settings)
    return AuthSessionResponse(user=user, token=token, expires_at=expires_at)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout_account(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> Response:
    """Revoke the active session on the server and clear the session cookie."""
    token = extract_session_token(request, settings)
    if token:
        try:
            user = auth_service.authenticate_token(token)
            broadcaster.disconnect_user(user.user_id, code=4401)
        except UnauthorizedError:
            pass
    auth_service.logout(token)
    out = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_session_cookie(out, settings)
    return out


@router.get("/me", response_model=AuthMeResponse)
def get_me(
    current_user: User = Depends(require_current_user),
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthMeResponse:
    """Return the authenticated organizer profile and pending invitations."""
    pending = auth_service.list_pending_invitations(current_user)
    return AuthMeResponse(
        user=current_user,
        auth_enabled=settings.auth_enabled,
        pending_invitations=pending,
    )


@router.get("/invitations", response_model=EventInvitationsResponse)
def list_my_invitations(
    current_user: User = Depends(require_current_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> EventInvitationsResponse:
    """List pending, unexpired event invitations addressed to the current user."""
    return EventInvitationsResponse(
        items=auth_service.list_pending_invitations(current_user)
    )


@router.post("/invitations/accept", response_model=EventMember)
def accept_invitation(
    payload: AcceptInvitationRequest,
    current_user: User = Depends(require_current_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> EventMember:
    """Accept an invitation token matching the signed-in user's email address."""
    return auth_service.accept_invitation(current_user, raw_token=payload.token)
