"""Authentication, session management, and invitation acceptance service."""

from datetime import datetime, timedelta, timezone
import re
from typing import Optional
import uuid

from app.config import Settings
from app.db.base import EventRepository
from app.models.domain import (
    AuditLogEntry,
    EventInvitation,
    EventMember,
    EventRole,
    InvitationStatus,
    User,
    UserSession,
)
from app.services.exceptions import (
    DomainValidationError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from app.services.security import (
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Dummy hash verified on unknown emails to equalize response timing.
_DUMMY_PASSWORD_HASH = hash_password("shaadisetu-timing-equalizer-placeholder")


def format_actor(user: Optional[User]) -> tuple[str, Optional[str]]:
    """Format an audit actor label and optional user ID."""
    if user is None:
        return "system", None
    return f"{user.display_name} ({user.email})", user.user_id


class AuthService:
    """Manages organizer registration, scrypt login, opaque sessions, and invites."""

    def __init__(self, repo: EventRepository, settings: Settings) -> None:
        self._repo = repo
        self._settings = settings

    @staticmethod
    def _normalize_email(email: str) -> str:
        cleaned = email.strip()
        if not _EMAIL_RE.match(cleaned):
            raise DomainValidationError(f"Invalid email address: '{email}'")
        return cleaned

    def _issue_session(
        self, user: User, *, user_agent: Optional[str] = None
    ) -> tuple[str, datetime]:
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(hours=self._settings.session_ttl_hours)
        raw_token = generate_opaque_token(32)
        session_record = UserSession(
            token_hash=hash_token(raw_token),
            user_id=user.user_id,
            user_agent=(user_agent[:255] if user_agent else None),
            created_at=now,
            expires_at=expires_at,
            last_seen_at=now,
        )
        self._repo.create_session(session_record)
        return raw_token, expires_at

    def register(
        self,
        *,
        email: str,
        display_name: str,
        password: str,
        user_agent: Optional[str] = None,
    ) -> tuple[User, str, datetime]:
        normalized_email = self._normalize_email(email)
        clean_name = display_name.strip()
        if not clean_name:
            raise DomainValidationError("Display name must not be empty.")
        if len(password) < 8:
            raise DomainValidationError("Password must be at least 8 characters long.")
        if len(password) > 256:
            raise DomainValidationError("Password must be at most 256 characters long.")

        now = datetime.now(timezone.utc)
        pw_hash = hash_password(password)
        user = User(
            user_id=str(uuid.uuid4()),
            email=normalized_email,
            display_name=clean_name,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        with self._repo.transaction():
            created_user = self._repo.create_user(user, pw_hash)
            raw_token, expires_at = self._issue_session(
                created_user, user_agent=user_agent
            )
            return created_user, raw_token, expires_at

    def login(
        self,
        *,
        email: str,
        password: str,
        user_agent: Optional[str] = None,
    ) -> tuple[User, str, datetime]:
        found = self._repo.get_user_by_email_with_hash(email.strip())
        if found is None:
            verify_password(password, _DUMMY_PASSWORD_HASH)
            raise UnauthorizedError("Invalid email or password.")
        user, stored_hash = found
        if not user.is_active or not verify_password(password, stored_hash):
            raise UnauthorizedError("Invalid email or password.")
        raw_token, expires_at = self._issue_session(user, user_agent=user_agent)
        return user, raw_token, expires_at

    def logout(self, raw_token: Optional[str]) -> None:
        if not raw_token:
            return
        self._repo.revoke_session(
            hash_token(raw_token), revoked_at=datetime.now(timezone.utc)
        )

    def authenticate_token(self, raw_token: Optional[str]) -> User:
        if not raw_token:
            raise UnauthorizedError("Authentication required.")
        result = self._repo.get_active_session(
            hash_token(raw_token), now=datetime.now(timezone.utc)
        )
        if result is None:
            raise UnauthorizedError("Session is invalid or has expired.")
        _session, user = result
        return user

    def list_pending_invitations(self, user: User) -> list[EventInvitation]:
        return self._repo.list_pending_invitations_for_email(
            user.email, now=datetime.now(timezone.utc)
        )

    def accept_invitation(self, user: User, *, raw_token: str) -> EventMember:
        if not raw_token or not raw_token.strip():
            raise DomainValidationError("Invitation token is required.")
        now = datetime.now(timezone.utc)
        token_digest = hash_token(raw_token.strip())
        expired_invitation: Optional[EventInvitation] = None
        with self._repo.transaction():
            invitation = self._repo.get_invitation_by_token_hash(
                token_digest, for_update=True
            )
            if invitation is None:
                raise NotFoundError("Invitation token was not found.")
            if invitation.status == InvitationStatus.REVOKED:
                raise DomainValidationError("This invitation has been revoked.")
            if invitation.status == InvitationStatus.ACCEPTED:
                raise DomainValidationError("This invitation has already been accepted.")
            if invitation.expires_at <= now:
                # Commit the expired status instead of rolling it back via exception.
                self._repo.update_invitation(
                    invitation.model_copy(update={"status": InvitationStatus.EXPIRED})
                )
                expired_invitation = invitation
            else:
                if invitation.email.lower() != user.email.lower():
                    raise ForbiddenError(
                        "This invitation was issued to a different email address."
                    )

                existing = self._repo.get_event_member(invitation.event_id, user.user_id)
                if existing is None:
                    member = self._repo.upsert_event_member(
                        EventMember(
                            event_id=invitation.event_id,
                            user_id=user.user_id,
                            role=invitation.role,
                            invited_by_user_id=invitation.invited_by_user_id,
                            joined_at=now,
                        )
                    )
                else:
                    member = existing

                self._repo.update_invitation(
                    invitation.model_copy(
                        update={
                            "status": InvitationStatus.ACCEPTED,
                            "accepted_by_user_id": user.user_id,
                            "accepted_at": now,
                        }
                    )
                )
                actor_label, actor_id = format_actor(user)
                self._repo.record_audit_log(
                    AuditLogEntry(
                        event_id=invitation.event_id,
                        entity_type="member",
                        entity_id=user.user_id,
                        action="member.joined",
                        actor=actor_label,
                        actor_user_id=actor_id,
                        summary=f"{user.display_name} accepted invitation as {member.role.value}",
                        details={
                            "invitation_id": invitation.invitation_id,
                            "role": member.role.value,
                        },
                    )
                )
                return member

        if expired_invitation is not None:
            raise DomainValidationError("This invitation has expired.")
        raise DomainValidationError("Invitation could not be accepted.")
