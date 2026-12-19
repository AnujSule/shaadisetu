"""Collaboration endpoints: members, role management, invitations, ownership, and WebSockets."""

from fastapi import (
    APIRouter,
    Depends,
    Response,
    WebSocket,
    WebSocketDisconnect,
    status,
)

from app.api.v1.deps import (
    get_auth_service,
    get_collaboration_service,
    require_current_user,
    require_event_admin,
    require_event_owner,
    require_event_viewer,
)
from app.config import Settings, get_settings
from app.models.api import (
    EventInvitationsResponse,
    EventMembersResponse,
    InviteCreateRequest,
    InviteCreateResponse,
    MemberRoleUpdateRequest,
    TransferOwnershipRequest,
)
from app.models.domain import (
    EntityId,
    Event,
    EventInvitation,
    EventMember,
    EventRole,
    User,
)
from app.services.auth_service import AuthService, format_actor
from app.services.collaboration_service import CollaborationService
from app.services.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.services.realtime import broadcaster

router = APIRouter(prefix="/events/{event_id}", tags=["collaboration"])


@router.get("/members", response_model=EventMembersResponse)
def list_event_members(
    event_id: EntityId,
    _role: EventRole = Depends(require_event_viewer),
    collab: CollaborationService = Depends(get_collaboration_service),
) -> EventMembersResponse:
    """List collaborators and roles on an event (viewer+)."""
    return EventMembersResponse(items=collab.list_members(event_id))


@router.get("/invitations", response_model=EventInvitationsResponse)
def list_event_invitations(
    event_id: EntityId,
    _role: EventRole = Depends(require_event_admin),
    collab: CollaborationService = Depends(get_collaboration_service),
) -> EventInvitationsResponse:
    """List invitations for an event (admin/owner)."""
    return EventInvitationsResponse(items=collab.list_invitations(event_id))


@router.post(
    "/invitations",
    response_model=InviteCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_event_invitation(
    event_id: EntityId,
    payload: InviteCreateRequest,
    actor_role: EventRole = Depends(require_event_admin),
    current_user: User = Depends(require_current_user),
    collab: CollaborationService = Depends(get_collaboration_service),
) -> InviteCreateResponse:
    """Invite another organizer by email and role (returns raw token once)."""
    invitation, raw_token = collab.create_invitation(
        event_id,
        inviter=current_user,
        inviter_role=actor_role,
        email=payload.email,
        role=payload.role,
    )
    label, uid = format_actor(current_user)
    broadcaster.publish_sync(
        event_id, change_type="member.updated", actor=label, actor_user_id=uid
    )
    return InviteCreateResponse(invitation=invitation, invite_token=raw_token)


@router.delete(
    "/invitations/{invitation_id}",
    response_model=EventInvitation,
)
def revoke_event_invitation(
    event_id: EntityId,
    invitation_id: EntityId,
    actor_role: EventRole = Depends(require_event_admin),
    current_user: User = Depends(require_current_user),
    collab: CollaborationService = Depends(get_collaboration_service),
) -> EventInvitation:
    """Revoke a pending collaborator invitation (admin/owner)."""
    updated = collab.revoke_invitation(
        event_id,
        invitation_id,
        actor=current_user,
        actor_role=actor_role,
    )
    label, uid = format_actor(current_user)
    broadcaster.publish_sync(
        event_id, change_type="member.updated", actor=label, actor_user_id=uid
    )
    return updated


@router.patch("/members/{user_id}", response_model=EventMember)
def update_event_member_role(
    event_id: EntityId,
    user_id: EntityId,
    payload: MemberRoleUpdateRequest,
    actor_role: EventRole = Depends(require_event_admin),
    current_user: User = Depends(require_current_user),
    collab: CollaborationService = Depends(get_collaboration_service),
) -> EventMember:
    """Change a collaborator's role (owner required for admin role changes)."""
    updated = collab.update_member_role(
        event_id,
        user_id,
        new_role=payload.role,
        actor=current_user,
        actor_role=actor_role,
    )
    label, uid = format_actor(current_user)
    broadcaster.publish_sync(
        event_id, change_type="member.updated", actor=label, actor_user_id=uid
    )
    return updated


@router.delete("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_event_member(
    event_id: EntityId,
    user_id: EntityId,
    actor_role: EventRole = Depends(require_event_viewer),
    current_user: User = Depends(require_current_user),
    collab: CollaborationService = Depends(get_collaboration_service),
) -> Response:
    """Remove a collaborator (or allow a non-owner member to leave)."""
    collab.remove_member(
        event_id,
        user_id,
        actor=current_user,
        actor_role=actor_role,
    )
    label, uid = format_actor(current_user)
    broadcaster.disconnect_user_from_event(event_id, user_id, code=4403)
    broadcaster.publish_sync(
        event_id, change_type="member.updated", actor=label, actor_user_id=uid
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/transfer-ownership", response_model=Event)
def transfer_event_ownership(
    event_id: EntityId,
    payload: TransferOwnershipRequest,
    _role: EventRole = Depends(require_event_owner),
    current_user: User = Depends(require_current_user),
    collab: CollaborationService = Depends(get_collaboration_service),
) -> Event:
    """Transfer event ownership to an existing collaborator (previous owner becomes admin)."""
    updated = collab.transfer_ownership(
        event_id,
        payload.new_owner_user_id,
        current_owner=current_user,
    )
    label, uid = format_actor(current_user)
    broadcaster.publish_sync(
        event_id,
        change_type="event.updated",
        actor=label,
        actor_user_id=uid,
        details={"version": updated.version},
    )
    return updated


@router.websocket("/ws")
async def event_collaboration_websocket(
    websocket: WebSocket,
    event_id: str,
    settings: Settings = Depends(get_settings),
    auth_service: AuthService = Depends(get_auth_service),
    collab: CollaborationService = Depends(get_collaboration_service),
) -> None:
    """Authenticated real-time collaboration channel broadcasting committed changes."""
    token = websocket.query_params.get("token")
    auth_source = "query" if token else None
    if not token:
        auth_header = websocket.headers.get("authorization")
        if auth_header:
            parts = auth_header.strip().split(None, 1)
            if len(parts) == 2 and parts[0].lower() == "bearer":
                token = parts[1].strip()
                auth_source = "bearer"
    if not token:
        token = websocket.cookies.get(settings.session_cookie_name)
        if token:
            auth_source = "cookie"

    # Guard against Cross-Site WebSocket Hijacking (CSWSH) for cookie-auth handshakes.
    if auth_source == "cookie":
        origin = websocket.headers.get("origin")
        if origin and origin not in settings.cors_origins:
            await websocket.close(code=4403)
            return

    try:
        user = (
            auth_service.authenticate_token(token)
            if settings.auth_enabled
            else (
                auth_service.authenticate_token(token)
                if token
                else None
            )
        )
        collab.require_event_role(event_id, user, EventRole.VIEWER)
    except UnauthorizedError:
        await websocket.close(code=4401)
        return
    except (ForbiddenError, NotFoundError):
        await websocket.close(code=4403)
        return

    await websocket.accept()
    broadcaster.register(
        event_id, websocket, user_id=(user.user_id if user is not None else None)
    )
    try:
        while True:
            # Keep socket alive; ignore client messages (all mutations go through REST).
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        broadcaster.unregister(event_id, websocket)
