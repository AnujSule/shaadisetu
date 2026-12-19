"""Abstract repository interface compatible with DynamoDB single-table design."""

from abc import ABC, abstractmethod
from typing import Optional

from app.models.domain import (
    Event,
    EventWorkspace,
    Guest,
    GuestConflict,
    GuestFilter,
    PageResult,
    SeatAssignment,
    SeatingPlan,
    VenueLayoutSnapshot,
    VenueTable,
)


class EventRepository(ABC):
    """Persistence contract shared by InMemoryRepository and future DynamoDBRepository.

    Notes for DynamoDB parity:
    - List methods accept ``limit`` and ``cursor`` and return ``PageResult`` so callers
      handle DynamoDB ``LastEvaluatedKey`` pagination uniformly.
    - ``SeatAssignment`` records are stored and queried independently from
      ``SeatingPlan`` metadata (e.g. ``SK = ASSIGN#<plan_id>#<guest_id>``).
    """

    # --- Events ---
    @abstractmethod
    def create_event(self, event: Event) -> Event: ...

    @abstractmethod
    def get_event(self, event_id: str) -> Optional[Event]: ...

    @abstractmethod
    def update_event(self, event: Event) -> Event: ...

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
    ) -> SeatingPlan: ...

    @abstractmethod
    def get_plan(self, event_id: str, plan_id: str) -> Optional[SeatingPlan]: ...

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

    # --- Aggregated Workspace ---
    @abstractmethod
    def get_event_workspace(self, event_id: str) -> Optional[EventWorkspace]: ...
