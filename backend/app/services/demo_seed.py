"""Deterministic 400-guest Indian wedding dataset generator and idempotent seeder."""

from dataclasses import dataclass
import random
from typing import Optional
import uuid

from app.db.base import EventRepository
from app.models.api import SeedDemoResponse
from app.models.domain import (
    Event,
    Guest,
    GuestConflict,
    RsvpStatus,
    Side,
    TableShape,
    VenueTable,
    VenueZone,
)
from app.services.exceptions import NotFoundError

DEMO_NAMESPACE = uuid.UUID("7f3d5c20-8a11-4d4a-9b2a-1e9c4f202612")
DEFAULT_DEMO_SEED = 42


def get_demo_event_id(seed: int = DEFAULT_DEMO_SEED) -> str:
    """Return the deterministic UUID for the demo wedding event."""
    return str(uuid.uuid5(DEMO_NAMESPACE, f"demo-event:{seed}"))


def _det_uuid(scope: str) -> str:
    return str(uuid.uuid5(DEMO_NAMESPACE, scope))


@dataclass(frozen=True)
class _GroupBlueprint:
    group_id: str
    side: Side
    size: int
    surname: str
    vip_tier: int
    elderly_count: int
    wheelchair_count: int


_GROUP_BLUEPRINTS: tuple[_GroupBlueprint, ...] = (
    # Bride side (20 groups, 176 guests)
    _GroupBlueprint("Sharma Immediate Family", Side.BRIDE, 10, "Sharma", 3, 3, 1),
    _GroupBlueprint("Sharma Dada-Dadi Elders", Side.BRIDE, 8, "Sharma", 2, 6, 2),
    _GroupBlueprint("Nana-Nani Malhotra Elders", Side.BRIDE, 8, "Malhotra", 2, 6, 2),
    _GroupBlueprint("Bua & Fufaji (Delhi)", Side.BRIDE, 9, "Khanna", 1, 2, 0),
    _GroupBlueprint("Mama & Mami (Jaipur)", Side.BRIDE, 10, "Bhatia", 1, 2, 1),
    _GroupBlueprint("Mausi Family (Pune)", Side.BRIDE, 9, "Deshmukh", 1, 1, 0),
    _GroupBlueprint("Chacha & Chachi (Lucknow)", Side.BRIDE, 9, "Tandon", 1, 2, 0),
    _GroupBlueprint("Bride Cousins Squad", Side.BRIDE, 10, "Sharma", 1, 0, 0),
    _GroupBlueprint("Bride Extended Aunts", Side.BRIDE, 8, "Kapoor", 1, 3, 1),
    _GroupBlueprint("Bride School Friends", Side.BRIDE, 9, "Nair", 0, 0, 0),
    _GroupBlueprint("Bride College Hostel Gang", Side.BRIDE, 10, "Iyer", 0, 0, 0),
    _GroupBlueprint("Bride Design Studio Team", Side.BRIDE, 9, "Kulkarni", 0, 0, 0),
    _GroupBlueprint("Bride Architecture Peers", Side.BRIDE, 8, "Joshi", 0, 0, 0),
    _GroupBlueprint("Sharma Family Friends (South Delhi)", Side.BRIDE, 10, "Sethi", 1, 2, 0),
    _GroupBlueprint("Sharma Jaipur Neighbours", Side.BRIDE, 8, "Rathore", 0, 1, 0),
    _GroupBlueprint("Bride Dance Choreo Crew", Side.BRIDE, 8, "Menon", 0, 0, 0),
    _GroupBlueprint("Malhotra Mumbai Relatives", Side.BRIDE, 9, "Malhotra", 1, 1, 0),
    _GroupBlueprint("Bride NRI Cousins", Side.BRIDE, 8, "Chopra", 1, 0, 1),
    _GroupBlueprint("Sharma Temple Trust Guests", Side.BRIDE, 8, "Agrawal", 1, 3, 0),
    _GroupBlueprint("Bride Photography Circle", Side.BRIDE, 8, "Sen", 0, 0, 0),
    # Groom side (20 groups, 174 guests)
    _GroupBlueprint("Verma Immediate Family", Side.GROOM, 10, "Verma", 3, 3, 1),
    _GroupBlueprint("Verma Grandparents & Elders", Side.GROOM, 8, "Verma", 2, 6, 2),
    _GroupBlueprint("Tauji & Taiji (Chandigarh)", Side.GROOM, 9, "Verma", 2, 3, 1),
    _GroupBlueprint("Groom Mama Family (Amritsar)", Side.GROOM, 9, "Gill", 1, 2, 0),
    _GroupBlueprint("Groom Bua Family (Gurugram)", Side.GROOM, 9, "Bansal", 1, 1, 0),
    _GroupBlueprint("Groom Mausi Clan (Indore)", Side.GROOM, 8, "Patel", 1, 1, 0),
    _GroupBlueprint("Groom Cousins Crew", Side.GROOM, 10, "Verma", 1, 0, 0),
    _GroupBlueprint("Groom IIT Hostel Friends", Side.GROOM, 10, "Mehta", 0, 0, 0),
    _GroupBlueprint("Groom Engineering Colleagues", Side.GROOM, 9, "Rao", 0, 0, 0),
    _GroupBlueprint("Groom MBA Batchmates", Side.GROOM, 9, "Saxena", 0, 0, 0),
    _GroupBlueprint("Verma Business Associates", Side.GROOM, 9, "Singhania", 2, 1, 0),
    _GroupBlueprint("Verma Rotary Club Circle", Side.GROOM, 8, "Choudhary", 1, 3, 1),
    _GroupBlueprint("Groom Cricket Club", Side.GROOM, 8, "Tiwari", 0, 0, 0),
    _GroupBlueprint("Groom Childhood Friends", Side.GROOM, 9, "Ahuja", 0, 0, 0),
    _GroupBlueprint("Verma Bengaluru Team", Side.GROOM, 8, "Reddy", 0, 0, 0),
    _GroupBlueprint("Verma Ludhiana Relatives", Side.GROOM, 8, "Sood", 1, 2, 0),
    _GroupBlueprint("Groom Startup Founders Group", Side.GROOM, 9, "Bose", 1, 0, 0),
    _GroupBlueprint("Verma Family Mentors", Side.GROOM, 8, "Chatterjee", 1, 2, 1),
    _GroupBlueprint("Groom Abroad Friends", Side.GROOM, 8, "Dutta", 0, 0, 0),
    _GroupBlueprint("Verma Noida Neighbours", Side.GROOM, 8, "Mishra", 0, 1, 0),
    # Mutual guests (8 groups, 50 guests)
    _GroupBlueprint("Couple Mutual Bengaluru Circle", Side.MUTUAL, 8, "Pillai", 0, 0, 0),
    _GroupBlueprint("Couple Trekking Group", Side.MUTUAL, 6, "Negi", 0, 0, 0),
    _GroupBlueprint("VIP Wedding Patrons", Side.MUTUAL, 6, "Oberoi", 3, 2, 0),
    _GroupBlueprint("Senior Family Priests & Guides", Side.MUTUAL, 6, "Shastri", 2, 3, 0),
    _GroupBlueprint("Mutual Mumbai Friends", Side.MUTUAL, 6, "Parekh", 0, 0, 0),
    _GroupBlueprint("Couple Book & Film Club", Side.MUTUAL, 6, "Krishnamurthy", 0, 0, 0),
    _GroupBlueprint("Joint Family Doctors & Well-Wishers", Side.MUTUAL, 6, "Srivastava", 1, 2, 0),
    _GroupBlueprint("Couple Neighbours & Hosts", Side.MUTUAL, 6, "Goel", 0, 0, 0),
)

_FIRST_NAMES: tuple[str, ...] = (
    "Aarav",
    "Aditi",
    "Akshay",
    "Ananya",
    "Anirudh",
    "Anjali",
    "Arjun",
    "Ashok",
    "Bhavna",
    "Chetan",
    "Deepak",
    "Devika",
    "Divya",
    "Gaurav",
    "Harsh",
    "Indira",
    "Ishaan",
    "Jaya",
    "Kabir",
    "Kamala",
    "Karan",
    "Kavita",
    "Kiran",
    "Lakshmi",
    "Madhav",
    "Manish",
    "Meera",
    "Mohan",
    "Nandini",
    "Nikhil",
    "Nisha",
    "Omkar",
    "Pallavi",
    "Pranav",
    "Priya",
    "Raghav",
    "Rajesh",
    "Ramesh",
    "Rashi",
    "Ritika",
    "Rohan",
    "Roshni",
    "Sandeep",
    "Sanjay",
    "Shalini",
    "Siddharth",
    "Sneha",
    "Sunita",
    "Suresh",
    "Tanvi",
    "Usha",
    "Varun",
    "Vedant",
    "Vidya",
    "Vikram",
    "Yash",
)

_MEAL_TAGS: tuple[str, ...] = (
    "Vegetarian",
    "Vegetarian",
    "Vegetarian",
    "Jain",
    "Non-Veg",
    "Non-Veg",
    "Vegan",
    "Gluten-Free",
)

_CONFLICT_REASONS: tuple[str, ...] = (
    "Long-standing family property dispute",
    "Former business partners on strained terms",
    "Estranged cousins — avoid same table",
    "In-law disagreement from previous function",
    "Past college rivalry — keep separate",
)


def build_demo_zones() -> list[VenueZone]:
    """Build 5 realistic wedding banquet floor-plan zones."""
    return [
        VenueZone(
            zone_id="zone_mandap_front",
            name="Mandap Front (VIP Warm)",
            is_warm=True,
            near_draught=False,
            near_stage=True,
            is_accessible_route=True,
            x=60.0,
            y=60.0,
            width=480.0,
            height=220.0,
        ),
        VenueZone(
            zone_id="zone_royal_aisle",
            name="Royal Aisle (Wheelchair Accessible)",
            is_warm=True,
            near_draught=False,
            near_stage=False,
            is_accessible_route=True,
            x=60.0,
            y=300.0,
            width=480.0,
            height=240.0,
        ),
        VenueZone(
            zone_id="zone_grand_courtyard",
            name="Grand Courtyard (Center Hall)",
            is_warm=True,
            near_draught=False,
            near_stage=False,
            is_accessible_route=True,
            x=570.0,
            y=60.0,
            width=560.0,
            height=480.0,
        ),
        VenueZone(
            zone_id="zone_garden_pavilion",
            name="Garden Pavilion (Breezy)",
            is_warm=False,
            near_draught=True,
            near_stage=False,
            is_accessible_route=False,
            x=60.0,
            y=570.0,
            width=620.0,
            height=190.0,
        ),
        VenueZone(
            zone_id="zone_terrace_lounge",
            name="Terrace Lounge",
            is_warm=False,
            near_draught=True,
            near_stage=False,
            is_accessible_route=True,
            x=710.0,
            y=570.0,
            width=420.0,
            height=190.0,
        ),
    ]


def build_demo_tables(event_id: str, seed: int = DEFAULT_DEMO_SEED) -> list[VenueTable]:
    """Generate 44 deterministic banquet tables (total 440 seats)."""
    tables: list[VenueTable] = []
    idx = 1

    def add_grid(
        *,
        count: int,
        cols: int,
        start_x: float,
        start_y: float,
        step_x: float,
        step_y: float,
        zone_id: str,
        shape: TableShape,
        capacity: int,
        accessible: bool,
        warm: bool,
        draught_free: bool,
        vip_priority: int,
        prefix: str,
    ) -> None:
        nonlocal idx
        for i in range(count):
            col = i % cols
            row = i // cols
            tables.append(
                VenueTable(
                    table_id=_det_uuid(f"event:{event_id}:seed:{seed}:table:{idx}"),
                    event_id=event_id,
                    label=f"{prefix}-{idx:02d}",
                    capacity=capacity,
                    shape=shape,
                    x=start_x + col * step_x,
                    y=start_y + row * step_y,
                    zone_id=zone_id,
                    is_wheelchair_accessible=accessible,
                    is_warm_comfort=warm,
                    away_from_draughts=draught_free,
                    vip_priority=vip_priority,
                )
            )
            idx += 1

    # 8 Mandap Front VIP tables (4 rect head tables + 4 round VIP tables, 4 accessible)
    add_grid(
        count=8,
        cols=4,
        start_x=110.0,
        start_y=115.0,
        step_x=110.0,
        step_y=95.0,
        zone_id="zone_mandap_front",
        shape=TableShape.RECT,
        capacity=10,
        accessible=True,
        warm=True,
        draught_free=True,
        vip_priority=8,
        prefix="VIP",
    )

    # 10 Royal Aisle wheelchair-accessible warm tables
    add_grid(
        count=10,
        cols=5,
        start_x=105.0,
        start_y=350.0,
        step_x=95.0,
        step_y=105.0,
        zone_id="zone_royal_aisle",
        shape=TableShape.ROUND,
        capacity=10,
        accessible=True,
        warm=True,
        draught_free=True,
        vip_priority=5,
        prefix="AISLE",
    )

    # 16 Grand Courtyard center tables
    add_grid(
        count=16,
        cols=4,
        start_x=635.0,
        start_y=115.0,
        step_x=125.0,
        step_y=110.0,
        zone_id="zone_grand_courtyard",
        shape=TableShape.ROUND,
        capacity=10,
        accessible=False,
        warm=True,
        draught_free=True,
        vip_priority=3,
        prefix="HALL",
    )

    # 6 Garden Pavilion breezy tables
    add_grid(
        count=6,
        cols=6,
        start_x=110.0,
        start_y=655.0,
        step_x=95.0,
        step_y=85.0,
        zone_id="zone_garden_pavilion",
        shape=TableShape.ROUND,
        capacity=10,
        accessible=False,
        warm=False,
        draught_free=False,
        vip_priority=1,
        prefix="GARDEN",
    )

    # 4 Terrace Lounge tables
    add_grid(
        count=4,
        cols=4,
        start_x=760.0,
        start_y=655.0,
        step_x=95.0,
        step_y=85.0,
        zone_id="zone_terrace_lounge",
        shape=TableShape.ROUND,
        capacity=10,
        accessible=False,
        warm=False,
        draught_free=False,
        vip_priority=1,
        prefix="TERRACE",
    )

    return tables


def generate_demo_dataset(
    event_id: str, seed: int = DEFAULT_DEMO_SEED
) -> tuple[list[VenueTable], list[Guest], list[GuestConflict]]:
    """Deterministically generate 44 tables, 400 guests, and 15 conflicts."""
    rng = random.Random(seed)
    tables = build_demo_tables(event_id, seed=seed)

    guests: list[Guest] = []
    guest_seq = 0
    for grp in _GROUP_BLUEPRINTS:
        used_first_names: set[str] = set()
        for member_idx in range(grp.size):
            guest_seq += 1
            start_idx = (guest_seq * 7 + rng.randint(0, 15)) % len(_FIRST_NAMES)
            first = _FIRST_NAMES[start_idx]
            for offset in range(len(_FIRST_NAMES)):
                candidate = _FIRST_NAMES[(start_idx + offset) % len(_FIRST_NAMES)]
                if candidate not in used_first_names:
                    first = candidate
                    break
            used_first_names.add(first)

            elderly = member_idx < grp.elderly_count
            wheelchair = member_idx < grp.wheelchair_count
            meal_tag = _MEAL_TAGS[(guest_seq + rng.randint(0, 3)) % len(_MEAL_TAGS)]
            if elderly and meal_tag == "Non-Veg" and rng.random() < 0.5:
                meal_tag = "Vegetarian"

            guests.append(
                Guest(
                    guest_id=_det_uuid(f"event:{event_id}:seed:{seed}:guest:{guest_seq}"),
                    event_id=event_id,
                    name=f"{first} {grp.surname}",
                    side=grp.side,
                    group_id=grp.group_id,
                    rsvp_status=RsvpStatus.CONFIRMED,
                    is_elderly=elderly,
                    needs_wheelchair=wheelchair,
                    vip_tier=grp.vip_tier,
                    meal_tag=meal_tag,
                    notes="Front accessible seating preferred" if wheelchair else None,
                )
            )

    assert len(guests) == 400, f"Expected 400 guests, got {len(guests)}"

    # Deterministically assign 24 late_rsvp and 20 declined among non-VIP0/non-wheelchair or general pool
    eligible_indices = [
        i for i, g in enumerate(guests) if not g.needs_wheelchair and g.vip_tier < 3
    ]
    rng.shuffle(eligible_indices)
    for idx in eligible_indices[:24]:
        guests[idx].rsvp_status = RsvpStatus.LATE_RSVP
    for idx in eligible_indices[24:44]:
        guests[idx].rsvp_status = RsvpStatus.DECLINED

    # Generate 15 deterministic symmetric conflicts across confirmed guests in different groups
    confirmed_indices = [
        i for i, g in enumerate(guests) if g.rsvp_status == RsvpStatus.CONFIRMED
    ]
    rng.shuffle(confirmed_indices)

    conflicts: list[GuestConflict] = []
    seen_pairs: set[tuple[str, str]] = set()
    cursor_idx = 0
    conflict_seq = 0

    while len(conflicts) < 15 and cursor_idx + 1 < len(confirmed_indices):
        ga = guests[confirmed_indices[cursor_idx]]
        gb = guests[confirmed_indices[cursor_idx + 1]]
        cursor_idx += 2
        if ga.group_id == gb.group_id:
            continue
        pair = (ga.guest_id, gb.guest_id) if ga.guest_id < gb.guest_id else (gb.guest_id, ga.guest_id)
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        conflict_seq += 1
        conflicts.append(
            GuestConflict(
                conflict_id=_det_uuid(f"event:{event_id}:seed:{seed}:conflict:{conflict_seq}"),
                event_id=event_id,
                guest_a_id=pair[0],
                guest_b_id=pair[1],
                reason=_CONFLICT_REASONS[(conflict_seq - 1) % len(_CONFLICT_REASONS)],
            )
        )

    return tables, guests, conflicts


def seed_demo_wedding(
    repo: EventRepository,
    *,
    seed: int = DEFAULT_DEMO_SEED,
    event_id: Optional[str] = None,
) -> SeedDemoResponse:
    """Idempotently seed the 400-guest demo wedding without creating duplicates.

    - If ``event_id`` is omitted, uses the deterministic demo event UUID for ``seed``.
      Repeated calls return the existing demo event without duplicating guests/events.
    - If ``event_id`` is provided, seeds that existing event deterministically in place
      (replacing its tables, guests, and conflicts with deterministic IDs).
    """
    zones = build_demo_zones()

    if event_id is None:
        target_event_id = get_demo_event_id(seed=seed)
        existing_event = repo.get_event(target_event_id)
        if existing_event is not None:
            workspace = repo.get_event_workspace(target_event_id)
            assert workspace is not None
            return SeedDemoResponse(
                event_id=target_event_id,
                created=False,
                seed=seed,
                tables_count=len(workspace.tables),
                guests_count=len(workspace.guests),
                conflicts_count=len(workspace.conflicts),
                event=workspace.event,
            )

        event = repo.create_event(
            Event(
                event_id=target_event_id,
                name="Ananya & Rohan — Royal Jaipur Wedding",
                date="2026-12-20",
                venue_name="Rambagh Palace Courtyard & Mandap Hall",
                status="planning",
                zones=zones,
            )
        )
        created = True
    else:
        existing_event = repo.get_event(event_id)
        if existing_event is None:
            raise NotFoundError(f"Event '{event_id}' not found")
        if not existing_event.zones:
            existing_event = repo.update_event(existing_event.model_copy(update={"zones": zones}))
        target_event_id = event_id
        event = existing_event
        created = False

    tables, guests, conflicts = generate_demo_dataset(target_event_id, seed=seed)
    repo.put_tables(target_event_id, tables, replace=True)
    repo.replace_guests(target_event_id, guests)
    repo.replace_conflicts(target_event_id, conflicts)

    return SeedDemoResponse(
        event_id=target_event_id,
        created=created,
        seed=seed,
        tables_count=len(tables),
        guests_count=len(guests),
        conflicts_count=len(conflicts),
        event=event,
    )
