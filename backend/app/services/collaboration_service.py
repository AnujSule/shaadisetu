"""Event-level RBAC, collaborator management, invitations, and ownership transfer."""

from datetime import datetime, timedelta, timezone
import re
from typing import Optional
import uuid

from app.config import Settings
from app.db.base import EventRepository
from app.models.domain import (
    AuditLogEntry,
    Event,
    EventInvitation,
    EventMember,
    EventRole,
    InvitationStatus,
    User,
)
from app.services.auth_service import format_actor
from app.services.exceptions import (
    ConflictError,
    DomainValidationError,
    ForbiddenError,
    NotFoundError,
)
from app.services.security import generate_opaque_token, hash_token

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ROLE_RANK: dict[EventRole, int] = {
    EventRole.VIEWER: 1,
    EventRole.PLANNER: 2,
    EventRole.ADMIN: 3,
    EventRole.OWNER: 4,
}


class CollaborationService:
    """Enforces event-level access control and manages collaborators and invitations."""

    def __init__(self, repo: EventRepository, settings: Settings) -> None:
        self._repo = repo
        self._settings = settings

    def require_event_role(
        self,
        event_id: str,
        user: Optional[User],
        minimum_role: EventRole,
    ) -> Optional[EventRole]:
        """Verify event exists and (when auth is enabled) user holds >= minimum_role."""
        if self._repo.get_event(event_id) is None:
            raise NotFoundError(f"Event '{event_id}' not found")
        if not self._settings.auth_enabled or user is None:
            return EventRole.OWNER
        member = self._repo.get_event_member(event_id, user.user_id)
        if member is None:
            raise ForbiddenError("You do not have access to this wedding event.")
        if ROLE_RANK[member.role] < ROLE_RANK[minimum_role]:
            raise ForbiddenError(
                f"Action requires '{minimum_role.value}' role or higher "
                f"(your role: '{member.role.value}')."
            )
        return member.role

    def _audit(
        self,
        *,
        event_id: str,
        entity_type: str,
        entity_id: str,
        action: str,
        actor: Optional[User],
        summary: str,
        details: Optional[dict[str, object]] = None,
    ) -> None:
        actor_label, actor_id = format_actor(actor)
        self._repo.record_audit_log(
            AuditLogEntry(
                event_id=event_id,
                entity_type=entity_type,
                entity_id=entity_id,
                action=action,
                actor=actor_label,
                actor_user_id=actor_id,
                summary=summary,
                details=details or {},
            )
        )

    def list_members(self, event_id: str) -> list[EventMember]:
        if self._repo.get_event(event_id) is None:
            raise NotFoundError(f"Event '{event_id}' not found")
        return self._repo.list_event_members(event_id)

    def list_invitations(self, event_id: str) -> list[EventInvitation]:
        if self._repo.get_event(event_id) is None:
            raise NotFoundError(f"Event '{event_id}' not found")
        now = datetime.now(timezone.utc)
        invitations = self._repo.list_event_invitations(event_id)
        result: list[EventInvitation] = []
        for inv in invitations:
            if inv.status == InvitationStatus.PENDING and inv.expires_at <= now:
                result.append(inv.model_copy(update={"status": InvitationStatus.EXPIRED}))
            else:
                result.append(inv)
        return result

    def create_invitation(
        self,
        event_id: str,
        *,
        inviter: User,
        inviter_role: EventRole,
        email: str,
        role: EventRole,
    ) -> tuple[EventInvitation, str]:
        clean_email = email.strip()
        if not _EMAIL_RE.match(clean_email):
            raise DomainValidationError(f"Invalid email address: '{email}'")
        if role == EventRole.OWNER:
            raise DomainValidationError(
                "Cannot invite someone directly as owner; use transfer-ownership instead."
            )
        if role == EventRole.ADMIN and inviter_role != EventRole.OWNER:
            raise ForbiddenError("Only the event owner can invite administrators.")

        with self._repo.transaction():
            event = self._repo.get_event(event_id, for_update=True)
            if event is None:
                raise NotFoundError(f"Event '{event_id}' not found")

            # Prevent inviting someone who is already a member.
            for member in self._repo.list_event_members(event_id):
                if (member.email or "").lower() == clean_email.lower():
                    raise ConflictError(
                        f"'{clean_email}' is already a collaborator on this event."
                    )

            now = datetime.now(timezone.utc)
            for existing in self._repo.list_event_invitations(event_id):
                if (
                    existing.email.lower() == clean_email.lower()
                    and existing.status == InvitationStatus.PENDING
                    and existing.expires_at > now
                ):
                    raise ConflictError(
                        f"A pending invitation already exists for '{clean_email}'."
                    )

            raw_token = generate_opaque_token(32)
            invitation = EventInvitation(
                invitation_id=str(uuid.uuid4()),
                event_id=event_id,
                event_name=event.name,
                email=clean_email,
                role=role,
                invited_by_user_id=inviter.user_id,
                invited_by_name=inviter.display_name,
                status=InvitationStatus.PENDING,
                expires_at=now + timedelta(hours=self._settings.invite_ttl_hours),
                created_at=now,
            )
            saved = self._repo.create_invitation(invitation, hash_token(raw_token))
            self._audit(
                event_id=event_id,
                entity_type="member",
                entity_id=saved.invitation_id,
                action="member.invited",
                actor=inviter,
                summary=f"Invited {clean_email} as {role.value}",
                details={"email": clean_email, "role": role.value},
            )
            return saved, raw_token

    def revoke_invitation(
        self,
        event_id: str,
        invitation_id: str,
        *,
        actor: User,
        actor_role: EventRole,
    ) -> EventInvitation:
        with self._repo.transaction():
            inv = self._repo.get_invitation(event_id, invitation_id)
            if inv is None:
                raise NotFoundError(
                    f"Invitation '{invitation_id}' not found for event '{event_id}'"
                )
            if inv.status != InvitationStatus.PENDING:
                raise DomainValidationError(
                    f"Cannot revoke invitation with status '{inv.status.value}'."
                )
            if inv.role == EventRole.ADMIN and actor_role != EventRole.OWNER:
                raise ForbiddenError(
                    "Only the event owner can revoke an administrator invitation."
                )
            updated = self._repo.update_invitation(
                inv.model_copy(update={"status": InvitationStatus.REVOKED})
            )
            self._audit(
                event_id=event_id,
                entity_type="member",
                entity_id=invitation_id,
                action="member.invitation_revoked",
                actor=actor,
                summary=f"Revoked invitation for {inv.email}",
                details={"email": inv.email, "role": inv.role.value},
            )
            return updated

    def update_member_role(
        self,
        event_id: str,
        target_user_id: str,
        *,
        new_role: EventRole,
        actor: User,
        actor_role: EventRole,
    ) -> EventMember:
        if new_role == EventRole.OWNER:
            raise DomainValidationError(
                "Use transfer-ownership to grant the owner role."
            )
        with self._repo.transaction():
            target = self._repo.get_event_member(event_id, target_user_id)
            if target is None:
                raise NotFoundError(
                    f"Member '{target_user_id}' not found on event '{event_id}'"
                )
            if target.role == EventRole.OWNER:
                raise DomainValidationError(
                    "Cannot change the owner's role directly; transfer ownership first."
                )
            if (
                (target.role == EventRole.ADMIN or new_role == EventRole.ADMIN)
                and actor_role != EventRole.OWNER
            ):
                raise ForbiddenError(
                    "Only the event owner can promote, demote, or modify administrators."
                )
            updated = self._repo.upsert_event_member(
                target.model_copy(update={"role": new_role})
            )
            self._audit(
                event_id=event_id,
                entity_type="member",
                entity_id=target_user_id,
                action="member.role_updated",
                actor=actor,
                summary=(
                    f"Changed {updated.display_name or target_user_id} role "
                    f"from {target.role.value} to {new_role.value}"
                ),
                details={
                    "previous_role": target.role.value,
                    "new_role": new_role.value,
                },
            )
            return updated

    def remove_member(
        self,
        event_id: str,
        target_user_id: str,
        *,
        actor: User,
        actor_role: Optional[EventRole],
    ) -> None:
        with self._repo.transaction():
            target = self._repo.get_event_member(event_id, target_user_id)
            if target is None:
                raise NotFoundError(
                    f"Member '{target_user_id}' not found on event '{event_id}'"
                )
            if target.role == EventRole.OWNER:
                raise DomainValidationError(
                    "Cannot remove the event owner; transfer ownership first."
                )
            is_self_leave = actor.user_id == target_user_id
            if not is_self_leave:
                if actor_role is None or ROLE_RANK[actor_role] < ROLE_RANK[EventRole.ADMIN]:
                    raise ForbiddenError(
                        "Only administrators or the owner can remove other collaborators."
                    )
                if target.role == EventRole.ADMIN and actor_role != EventRole.OWNER:
                    raise ForbiddenError(
                        "Only the event owner can remove an administrator."
                    )

            self._repo.delete_event_member(event_id, target_user_id)
            self._audit(
                event_id=event_id,
                entity_type="member",
                entity_id=target_user_id,
                action="member.left" if is_self_leave else "member.removed",
                actor=actor,
                summary=(
                    f"{target.display_name or target_user_id} left the event"
                    if is_self_leave
                    else f"Removed {target.display_name or target_user_id} from the event"
                ),
                details={"removed_role": target.role.value},
            )

    def transfer_ownership(
        self,
        event_id: str,
        new_owner_user_id: str,
        *,
        current_owner: User,
    ) -> Event:
        with self._repo.transaction():
            event = self._repo.get_event(event_id, for_update=True)
            if event is None:
                raise NotFoundError(f"Event '{event_id}' not found")
            current_member = self._repo.get_event_member(event_id, current_owner.user_id)
            if current_member is None or current_member.role != EventRole.OWNER:
                raise ForbiddenError("Only the current event owner can transfer ownership.")
            if new_owner_user_id == current_owner.user_id:
                raise DomainValidationError("You already own this event.")
            target_member = self._repo.get_event_member(event_id, new_owner_user_id)
            if target_member is None:
                raise NotFoundError(
                    f"Target user '{new_owner_user_id}' must already be a collaborator on this event."
                )

            now = datetime.now(timezone.utc)
            self._repo.upsert_event_member(
                target_member.model_copy(update={"role": EventRole.OWNER})
            )
            self._repo.upsert_event_member(
                current_member.model_copy(update={"role": EventRole.ADMIN})
            )
            updated_event = self._repo.update_event(
                event.model_copy(
                    update={
                        "owner_user_id": new_owner_user_id,
                        "version": event.version + 1,
                        "updated_at": now,
                    }
                ),
                expected_version=event.version,
            )
            self._audit(
                event_id=event_id,
                entity_type="event",
                entity_id=event_id,
                action="event.ownership_transferred",
                actor=current_owner,
                summary=(
                    f"Transferred ownership to "
                    f"{target_member.display_name or new_owner_user_id}"
                ),
                details={
                    "previous_owner_user_id": current_owner.user_id,
                    "new_owner_user_id": new_owner_user_id,
                    "version": updated_event.version,
                },
            )
            return updated_event
