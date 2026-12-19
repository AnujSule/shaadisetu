"""Top-down venue floor-plan geometry: footprints, overlap tests and placement rules.

Coordinate convention (shared with the frontend canvas):
- ``VenueTable.x`` / ``VenueTable.y`` is the table **centre**.
- ``VenueZone.x`` / ``VenueZone.y`` and ``VenueFixture.x`` / ``VenueFixture.y`` are
  the **top-left corner** of the un-rotated rectangle.
- ``rotation_deg`` rotates clockwise about the element's own centre.

Overlap detection uses each element's rotation-aware axis-aligned bounding box.
That is deliberately conservative: a rotated rectangle never escapes its AABB, so
the check never misses a true overlap, and the small extra margin on diagonally
rotated tables keeps circulation space between them.
"""

from dataclasses import dataclass
import math

from app.models.api import LayoutIssue
from app.models.domain import (
    TableShape,
    VenueFixture,
    VenueTable,
    VenueZone,
    default_table_footprint,
)

# Elements may touch but must not visibly interpenetrate; tolerance absorbs float noise.
OVERLAP_TOLERANCE = 0.5


@dataclass(frozen=True)
class Box:
    """Axis-aligned bounding box in canvas units."""

    min_x: float
    min_y: float
    max_x: float
    max_y: float

    @property
    def width(self) -> float:
        return self.max_x - self.min_x

    @property
    def height(self) -> float:
        return self.max_y - self.min_y


def _rotated_extent(width: float, height: float, rotation_deg: float) -> tuple[float, float]:
    """Return the AABB extent of a ``width`` x ``height`` rectangle rotated by an angle."""
    if not rotation_deg:
        return (width, height)
    rad = math.radians(rotation_deg)
    cos_a = abs(math.cos(rad))
    sin_a = abs(math.sin(rad))
    return (
        width * cos_a + height * sin_a,
        width * sin_a + height * cos_a,
    )


def table_footprint(table: VenueTable) -> tuple[float, float]:
    """Resolve a table's effective (width, height), filling in shape/capacity defaults."""
    default_w, default_h = default_table_footprint(table.shape, table.capacity)
    return (
        float(table.width) if table.width is not None else default_w,
        float(table.height) if table.height is not None else default_h,
    )


def table_box(table: VenueTable) -> Box:
    """Rotation-aware bounding box of a table, centred on ``(table.x, table.y)``."""
    width, height = table_footprint(table)
    if table.shape in (TableShape.ROUND, TableShape.OVAL):
        # Rotating an ellipse about its centre never grows its own axes for a circle,
        # and for an oval the conservative extent is the same formula as a rectangle.
        ext_w, ext_h = (
            (width, height)
            if table.shape == TableShape.ROUND
            else _rotated_extent(width, height, table.rotation_deg)
        )
    else:
        ext_w, ext_h = _rotated_extent(width, height, table.rotation_deg)
    half_w, half_h = ext_w / 2.0, ext_h / 2.0
    return Box(table.x - half_w, table.y - half_h, table.x + half_w, table.y + half_h)


def fixture_box(fixture: VenueFixture) -> Box:
    """Rotation-aware bounding box of a fixture anchored at its top-left corner."""
    cx = fixture.x + fixture.width / 2.0
    cy = fixture.y + fixture.height / 2.0
    ext_w, ext_h = _rotated_extent(fixture.width, fixture.height, fixture.rotation_deg)
    return Box(cx - ext_w / 2.0, cy - ext_h / 2.0, cx + ext_w / 2.0, cy + ext_h / 2.0)


def zone_box(zone: VenueZone) -> Box:
    """Bounding box of a venue zone anchored at its top-left corner."""
    return Box(zone.x, zone.y, zone.x + zone.width, zone.y + zone.height)


def boxes_overlap(a: Box, b: Box, *, tolerance: float = OVERLAP_TOLERANCE) -> bool:
    """True when two boxes interpenetrate by more than ``tolerance`` on both axes."""
    return (
        a.min_x < b.max_x - tolerance
        and b.min_x < a.max_x - tolerance
        and a.min_y < b.max_y - tolerance
        and b.min_y < a.max_y - tolerance
    )


def box_within_bounds(box: Box, venue_width: float, venue_height: float) -> bool:
    """True when a box lies fully inside the venue canvas."""
    return (
        box.min_x >= -OVERLAP_TOLERANCE
        and box.min_y >= -OVERLAP_TOLERANCE
        and box.max_x <= venue_width + OVERLAP_TOLERANCE
        and box.max_y <= venue_height + OVERLAP_TOLERANCE
    )


def box_center_inside(outer: Box, inner: Box) -> bool:
    """True when ``inner``'s centre point lies inside ``outer``."""
    cx = (inner.min_x + inner.max_x) / 2.0
    cy = (inner.min_y + inner.max_y) / 2.0
    return outer.min_x <= cx <= outer.max_x and outer.min_y <= cy <= outer.max_y


def validate_layout(
    *,
    venue_width: float,
    venue_height: float,
    zones: list[VenueZone],
    fixtures: list[VenueFixture],
    tables: list[VenueTable],
) -> list[LayoutIssue]:
    """Return every geometric placement problem in a prospective floor plan.

    Errors (block saving unless explicitly overridden):
      - ``LAYOUT_TABLE_OUT_OF_BOUNDS`` / ``LAYOUT_FIXTURE_OUT_OF_BOUNDS`` /
        ``LAYOUT_ZONE_OUT_OF_BOUNDS`` — element extends past the venue canvas.
      - ``LAYOUT_TABLE_OVERLAP`` — two tables interpenetrate.
      - ``LAYOUT_TABLE_BLOCKED_BY_FIXTURE`` — a table sits on a blocking fixture
        (wall, stage, dance floor, buffet, pathway, pillar, obstacle, ...).
      - ``LAYOUT_DUPLICATE_FIXTURE_ID`` — fixture identifiers must be unique.

    Warnings (surfaced but never block saving):
      - ``LAYOUT_TABLE_OUTSIDE_ZONE`` — a table's centre lies outside the zone it
        claims membership of, so zone-derived comfort metrics may mislead.
      - ``LAYOUT_UNKNOWN_ZONE`` — a table references a zone that does not exist.
    """
    issues: list[LayoutIssue] = []

    seen_fixture_ids: set[str] = set()
    for fixture in fixtures:
        if fixture.fixture_id in seen_fixture_ids:
            issues.append(
                LayoutIssue(
                    code="LAYOUT_DUPLICATE_FIXTURE_ID",
                    severity="error",
                    message=f"Duplicate fixture id '{fixture.fixture_id}'.",
                    fixture_ids=[fixture.fixture_id],
                )
            )
        seen_fixture_ids.add(fixture.fixture_id)

    for zone in zones:
        if not box_within_bounds(zone_box(zone), venue_width, venue_height):
            issues.append(
                LayoutIssue(
                    code="LAYOUT_ZONE_OUT_OF_BOUNDS",
                    severity="error",
                    message=(
                        f"Zone '{zone.name}' extends beyond the "
                        f"{venue_width:g} x {venue_height:g} venue canvas."
                    ),
                    zone_ids=[zone.zone_id],
                )
            )

    fixture_boxes: list[tuple[VenueFixture, Box]] = []
    for fixture in fixtures:
        box = fixture_box(fixture)
        fixture_boxes.append((fixture, box))
        if not box_within_bounds(box, venue_width, venue_height):
            issues.append(
                LayoutIssue(
                    code="LAYOUT_FIXTURE_OUT_OF_BOUNDS",
                    severity="error",
                    message=(
                        f"{fixture.kind.value.replace('_', ' ').title()} "
                        f"'{fixture.label}' extends beyond the venue canvas."
                    ),
                    fixture_ids=[fixture.fixture_id],
                )
            )

    zone_by_id = {z.zone_id: z for z in zones}
    table_boxes: list[tuple[VenueTable, Box]] = []
    for table in tables:
        box = table_box(table)
        table_boxes.append((table, box))

        if not box_within_bounds(box, venue_width, venue_height):
            issues.append(
                LayoutIssue(
                    code="LAYOUT_TABLE_OUT_OF_BOUNDS",
                    severity="error",
                    message=(
                        f"Table '{table.label}' extends beyond the "
                        f"{venue_width:g} x {venue_height:g} venue canvas."
                    ),
                    table_ids=[table.table_id],
                )
            )

        if table.zone_id is not None:
            zone = zone_by_id.get(table.zone_id)
            if zone is None:
                issues.append(
                    LayoutIssue(
                        code="LAYOUT_UNKNOWN_ZONE",
                        severity="warning",
                        message=(
                            f"Table '{table.label}' references unknown zone "
                            f"'{table.zone_id}'."
                        ),
                        table_ids=[table.table_id],
                    )
                )
            elif not box_center_inside(zone_box(zone), box):
                issues.append(
                    LayoutIssue(
                        code="LAYOUT_TABLE_OUTSIDE_ZONE",
                        severity="warning",
                        message=(
                            f"Table '{table.label}' is placed outside its assigned zone "
                            f"'{zone.name}'; zone-based comfort metrics may be misleading."
                        ),
                        table_ids=[table.table_id],
                        zone_ids=[zone.zone_id],
                    )
                )

    for index, (table, box) in enumerate(table_boxes):
        for other, other_box in table_boxes[index + 1 :]:
            if boxes_overlap(box, other_box):
                issues.append(
                    LayoutIssue(
                        code="LAYOUT_TABLE_OVERLAP",
                        severity="error",
                        message=(
                            f"Tables '{table.label}' and '{other.label}' overlap on the "
                            "floor plan."
                        ),
                        table_ids=[table.table_id, other.table_id],
                    )
                )

        for fixture, fx_box in fixture_boxes:
            if fixture.is_blocking and boxes_overlap(box, fx_box):
                issues.append(
                    LayoutIssue(
                        code="LAYOUT_TABLE_BLOCKED_BY_FIXTURE",
                        severity="error",
                        message=(
                            f"Table '{table.label}' overlaps "
                            f"{fixture.kind.value.replace('_', ' ')} '{fixture.label}'."
                        ),
                        table_ids=[table.table_id],
                        fixture_ids=[fixture.fixture_id],
                    )
                )

    return issues
