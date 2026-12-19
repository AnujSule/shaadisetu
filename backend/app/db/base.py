"""Abstract repository interface implemented by SQLAlchemyRepository and InMemoryRepository."""

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Optional

from app.models.domain import (
    AuditLogEntry,
    Event,
    EventInvitation,
    EventMember,
    EventRole,
    EventWorkspace,
    Guest,
    GuestConflict,
    GuestFilter,
    PageResult,
    SeatAssignment,
    SeatingPlan,
    User,
    UserSession,
    VenueLayoutSnapshot,
    VenueTable,
)


class EventRepository(ABC):
    """Persistence contract shared across SQLite, PostgreSQL, and InMemory backends.

    Notes:
    - List methods accept ``limit`` and ``cursor`` and return ``PageResult`` for uniform
      cursor pagination across backends.
    - ``SeatAssignment`` records are stored and queried independently from
      ``SeatingPlan`` metadata.
    - ``transaction()`` provides atomic ACID commit/rollback semantics (re-entrant via
      savepoints on relational backends) and row/write-lock protection for concurrent callers.
    """

    # --- Transaction & Health ---
    @abstractmethod
    def transaction(self) -> AbstractContextManager[None]: ...

    @abstractmethod
    def ping(self) -> bool: ...

    def alembic_revision(self) -> Optional[str]:
        return None

    def dispose(self) -> None:
        """Release underlying connection pools or file handles (no-op for memory)."""

    # --- Events ---
    @abstractmethod
    def create_event(self, event: Event) -> Event: ...

    @abstractmethod
    def get_event(self, event_id: str, *, for_update: bool = False) -> Optional[Event]: ...

    @abstractmethod
    def update_event(
        self, event: Event, *, expected_version: Optional[int] = None
    ) -> Event: ...

    @abstractmethod
    def list_events(
        self, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[Event]: ...

    # --- Tables ---
    @abstractmethod
    def put_tables(
        self, event_id: str, tables: list[VenueTable], *, replace: bool = False
    ) -> list[VenueTable]: ...

    @abstractmethod
    def upsert_table(self, table: VenueTable) -> VenueTable: ...

    @abstractmethod
    def get_table(self, event_id: str, table_id: str) -> Optional[VenueTable]: ...

    @abstractmethod
    def delete_table(self, event_id: str, table_id: str) -> bool: ...

    @abstractmethod
    def list_tables(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[VenueTable]: ...

    # --- Guests ---
    @abstractmethod
    def upsert_guest(self, guest: Guest) -> Guest: ...

    @abstractmethod
    def replace_guests(self, event_id: str, guests: list[Guest]) -> list[Guest]: ...

    @abstractmethod
    def get_guest(self, event_id: str, guest_id: str) -> Optional[Guest]: ...

    @abstractmethod
    def delete_guest(self, event_id: str, guest_id: str) -> bool: ...

    @abstractmethod
    def list_guests(
        self,
        event_id: str,
        *,
        limit: int = 100,
        cursor: Optional[str] = None,
        guest_filter: Optional[GuestFilter] = None,
    ) -> PageResult[Guest]: ...

    # --- Conflicts ---
    @abstractmethod
    def upsert_conflict(self, conflict: GuestConflict) -> GuestConflict: ...

    @abstractmethod
    def replace_conflicts(
        self, event_id: str, conflicts: list[GuestConflict]
    ) -> list[GuestConflict]: ...

    @abstractmethod
    def get_conflict(self, event_id: str, conflict_id: str) -> Optional[GuestConflict]: ...

    @abstractmethod
    def find_conflict_by_pair(
        self, event_id: str, guest_a_id: str, guest_b_id: str
    ) -> Optional[GuestConflict]: ...

    @abstractmethod
    def delete_conflict(self, event_id: str, conflict_id: str) -> bool: ...

    @abstractmethod
    def delete_conflicts_for_guest(self, event_id: str, guest_id: str) -> int: ...

    @abstractmethod
    def list_conflicts(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[GuestConflict]: ...

    # --- Plans & Individual Seat Assignments ---
    @abstractmethod
    def save_plan_and_assignments(
        self,
        plan: SeatingPlan,
        assignments: list[SeatAssignment],
        *,
        expected_revision: Optional[int] = None,
    ) -> SeatingPlan: ...

    @abstractmethod
    def get_plan(
        self, event_id: str, plan_id: str, *, for_update: bool = False
    ) -> Optional[SeatingPlan]: ...

    @abstractmethod
    def list_plans(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[SeatingPlan]: ...

    @abstractmethod
    def list_plan_assignments(
        self,
        event_id: str,
        plan_id: str,
        *,
        limit: int = 100,
        cursor: Optional[str] = None,
    ) -> PageResult[SeatAssignment]: ...

    @abstractmethod
    def get_assignment(
        self, event_id: str, plan_id: str, guest_id: str
    ) -> Optional[SeatAssignment]: ...

    @abstractmethod
    def upsert_assignment(self, assignment: SeatAssignment) -> SeatAssignment: ...

    @abstractmethod
    def delete_plan_assignments_for_table(
        self, event_id: str, table_id: str
    ) -> dict[str, int]: ...

    @abstractmethod
    def recount_plan_assignments(self, event_id: str) -> None: ...

    # --- Venue Layout Snapshots ---
    @abstractmethod
    def save_layout_snapshot(
        self, snapshot: VenueLayoutSnapshot
    ) -> VenueLayoutSnapshot: ...

    @abstractmethod
    def get_layout_snapshot(
        self, event_id: str, snapshot_id: str
    ) -> Optional[VenueLayoutSnapshot]: ...

    @abstractmethod
    def list_layout_snapshots(
        self, event_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[VenueLayoutSnapshot]: ...

    @abstractmethod
    def delete_layout_snapshot(self, event_id: str, snapshot_id: str) -> bool: ...

    # --- Audit History ---
    @abstractmethod
    def record_audit_log(self, entry: AuditLogEntry) -> AuditLogEntry: ...

    @abstractmethod
    def list_audit_logs(
        self,
        event_id: str,
        *,
        limit: int = 100,
        cursor: Optional[str] = None,
        entity_type: Optional[str] = None,
        action: Optional[str] = None,
    ) -> PageResult[AuditLogEntry]: ...

    # --- Users & Sessions ---
    @abstractmethod
    def create_user(self, user: User, password_hash: str) -> User: ...

    @abstractmethod
    def get_user(self, user_id: str) -> Optional[User]: ...

    @abstractmethod
    def get_user_by_email_with_hash(self, email: str) -> Optional[tuple[User, str]]: ...

    @abstractmethod
    def create_session(self, session_record: UserSession) -> UserSession: ...

    @abstractmethod
    def get_active_session(
        self, token_hash: str, *, now: datetime
    ) -> Optional[tuple[UserSession, User]]: ...

    @abstractmethod
    def revoke_session(self, token_hash: str, *, revoked_at: datetime) -> bool: ...

    @abstractmethod
    def revoke_user_sessions(self, user_id: str, *, revoked_at: datetime) -> int: ...

    # --- Event Membership & Invitations ---
    @abstractmethod
    def list_events_for_user(
        self, user_id: str, *, limit: int = 100, cursor: Optional[str] = None
    ) -> PageResult[tuple[Event, EventRole]]: ...

    @abstractmethod
    def upsert_event_member(self, member: EventMember) -> EventMember: ...

    @abstractmethod
    def get_event_member(self, event_id: str, user_id: str) -> Optional[EventMember]: ...

    @abstractmethod
    def list_event_members(self, event_id: str) -> list[EventMember]: ...

    @abstractmethod
    def delete_event_member(self, event_id: str, user_id: str) -> bool: ...

    @abstractmethod
    def create_invitation(
        self, invitation: EventInvitation, token_hash: str
    ) -> EventInvitation: ...

    @abstractmethod
    def get_invitation(
        self, event_id: str, invitation_id: str
    ) -> Optional[EventInvitation]: ...

    @abstractmethod
    def get_invitation_by_token_hash(
        self, token_hash: str, *, for_update: bool = False
    ) -> Optional[EventInvitation]: ...

    @abstractmethod
    def update_invitation(self, invitation: EventInvitation) -> EventInvitation: ...

    @abstractmethod
    def list_event_invitations(self, event_id: str) -> list[EventInvitation]: ...

    @abstractmethod
    def list_pending_invitations_for_email(
        self, email: str, *, now: datetime
    ) -> list[EventInvitation]: ...

    # --- Aggregated Workspace ---
    @abstractmethod
    def get_event_workspace(self, event_id: str) -> Optional[EventWorkspace]: ...
