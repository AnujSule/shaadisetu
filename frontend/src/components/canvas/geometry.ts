import type { TableShape, VenueFixture, VenueTable, VenueZone } from "../../types/domain";

/**
 * Top-down floor-plan geometry, in the same canvas units the backend stores.
 *
 * Conventions (identical to `backend/app/services/layout_geometry.py`):
 * - a table's `x`/`y` is its centre;
 * - a zone's and a fixture's `x`/`y` is the top-left corner of its un-rotated box;
 * - `rotation_deg` rotates clockwise about the element's own centre.
 *
 * Overlap tests use rotation-aware axis-aligned bounding boxes, matching the
 * server, so the canvas never lets an organizer save a layout the API would
 * then reject — and never blocks one the API would accept.
 */

export const CHAIR_SIZE = 34;
export const CHAIR_GAP = 9;
export const OVERLAP_TOLERANCE = 0.5;

export interface Box {
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
}

export interface SeatSlot {
  index: number;
  /** Chair centre in absolute canvas coordinates. */
  x: number;
  y: number;
  /** Outward-facing angle in degrees, 0 = pointing right. */
  angleDeg: number;
}

export function defaultTableFootprint(
  shape: TableShape,
  capacity: number
): { width: number; height: number } {
  const seats = Math.max(1, Math.min(capacity, 24));
  if (shape === "rect") return { width: round2(70 + 13 * seats), height: 90 };
  if (shape === "oval") return { width: round2(70 + 10 * seats), height: 100 };
  const diameter = round2(Math.max(80, 56 + 6 * seats));
  return { width: diameter, height: diameter };
}

export function tableFootprint(table: VenueTable): { width: number; height: number } {
  const fallback = defaultTableFootprint(table.shape, table.capacity);
  return {
    width: table.width ?? fallback.width,
    height: table.height ?? fallback.height,
  };
}

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

function rotatedExtent(
  width: number,
  height: number,
  rotationDeg: number
): { width: number; height: number } {
  if (!rotationDeg) return { width, height };
  const rad = (rotationDeg * Math.PI) / 180;
  const cos = Math.abs(Math.cos(rad));
  const sin = Math.abs(Math.sin(rad));
  return {
    width: width * cos + height * sin,
    height: width * sin + height * cos,
  };
}

export function tableBox(table: VenueTable): Box {
  const { width, height } = tableFootprint(table);
  const extent =
    table.shape === "round"
      ? { width, height }
      : rotatedExtent(width, height, table.rotation_deg ?? 0);
  return {
    minX: table.x - extent.width / 2,
    minY: table.y - extent.height / 2,
    maxX: table.x + extent.width / 2,
    maxY: table.y + extent.height / 2,
  };
}

export function fixtureBox(fixture: VenueFixture): Box {
  const cx = fixture.x + fixture.width / 2;
  const cy = fixture.y + fixture.height / 2;
  const extent = rotatedExtent(fixture.width, fixture.height, fixture.rotation_deg ?? 0);
  return {
    minX: cx - extent.width / 2,
    minY: cy - extent.height / 2,
    maxX: cx + extent.width / 2,
    maxY: cy + extent.height / 2,
  };
}

export function zoneBox(zone: VenueZone): Box {
  return {
    minX: zone.x,
    minY: zone.y,
    maxX: zone.x + zone.width,
    maxY: zone.y + zone.height,
  };
}

export function boxesOverlap(a: Box, b: Box, tolerance = OVERLAP_TOLERANCE): boolean {
  return (
    a.minX < b.maxX - tolerance &&
    b.minX < a.maxX - tolerance &&
    a.minY < b.maxY - tolerance &&
    b.minY < a.maxY - tolerance
  );
}

export function boxWithinBounds(box: Box, width: number, height: number): boolean {
  return (
    box.minX >= -OVERLAP_TOLERANCE &&
    box.minY >= -OVERLAP_TOLERANCE &&
    box.maxX <= width + OVERLAP_TOLERANCE &&
    box.maxY <= height + OVERLAP_TOLERANCE
  );
}

export function snap(value: number, gridSize: number, enabled: boolean): number {
  if (!enabled || gridSize <= 0) return round2(value);
  return round2(Math.round(value / gridSize) * gridSize);
}

/** Clamp a table centre so the table's whole footprint stays inside the venue. */
export function clampTableCentre(
  table: VenueTable,
  venueWidth: number,
  venueHeight: number
): { x: number; y: number } {
  const box = tableBox(table);
  const halfW = (box.maxX - box.minX) / 2;
  const halfH = (box.maxY - box.minY) / 2;
  return {
    x: Math.min(Math.max(table.x, halfW), Math.max(halfW, venueWidth - halfW)),
    y: Math.min(Math.max(table.y, halfH), Math.max(halfH, venueHeight - halfH)),
  };
}

/**
 * Chair positions for a table, indexed by the `seat_index` the backend stores.
 *
 * Round and oval tables space chairs evenly from the 12-o'clock position
 * clockwise. Rectangular and square tables seat the long sides first, then the
 * two ends, which is how banquet tables are actually laid out.
 */
export function seatSlots(table: VenueTable): SeatSlot[] {
  const { width, height } = tableFootprint(table);
  const rotation = ((table.rotation_deg ?? 0) * Math.PI) / 180;
  const cos = Math.cos(rotation);
  const sin = Math.sin(rotation);

  const toAbsolute = (lx: number, ly: number, localAngleDeg: number, index: number): SeatSlot => ({
    index,
    x: table.x + lx * cos - ly * sin,
    y: table.y + lx * sin + ly * cos,
    angleDeg: localAngleDeg + (table.rotation_deg ?? 0),
  });

  const capacity = Math.max(1, table.capacity);

  if (table.shape === "round" || table.shape === "oval") {
    const rx = width / 2 + CHAIR_GAP + CHAIR_SIZE / 2;
    const ry = height / 2 + CHAIR_GAP + CHAIR_SIZE / 2;
    return Array.from({ length: capacity }, (_, i) => {
      const theta = -Math.PI / 2 + (i * 2 * Math.PI) / capacity;
      const lx = rx * Math.cos(theta);
      const ly = ry * Math.sin(theta);
      return toAbsolute(lx, ly, (theta * 180) / Math.PI, i);
    });
  }

  // Rectangular / square: fill the long sides at a realistic chair pitch, then the
  // two ends, then squeeze any remainder back onto the long sides.
  const longIsHorizontal = width >= height;
  const longLen = Math.max(width, height);
  const shortLen = Math.min(width, height);
  const pitch = CHAIR_SIZE + 16;
  const maxPerLong = Math.max(1, Math.floor(longLen / pitch));
  const maxPerShort = Math.max(0, Math.floor(shortLen / pitch));

  let longSeats = Math.min(capacity, maxPerLong * 2);
  const shortSeats = Math.min(capacity - longSeats, maxPerShort * 2);
  longSeats += capacity - longSeats - shortSeats;

  const counts = [
    Math.ceil(longSeats / 2),
    Math.floor(longSeats / 2),
    Math.ceil(shortSeats / 2),
    Math.floor(shortSeats / 2),
  ];

  const offX = width / 2 + CHAIR_GAP + CHAIR_SIZE / 2;
  const offY = height / 2 + CHAIR_GAP + CHAIR_SIZE / 2;

  const slots: SeatSlot[] = [];
  let index = 0;
  const pushSide = (count: number, side: "top" | "bottom" | "left" | "right") => {
    for (let j = 0; j < count; j += 1) {
      const t = (j + 0.5) / count - 0.5;
      if (side === "top") slots.push(toAbsolute(t * width, -offY, -90, index));
      else if (side === "bottom") slots.push(toAbsolute(-t * width, offY, 90, index));
      else if (side === "left") slots.push(toAbsolute(-offX, -t * height, 180, index));
      else slots.push(toAbsolute(offX, t * height, 0, index));
      index += 1;
    }
  };

  const order: Array<"top" | "bottom" | "left" | "right"> = longIsHorizontal
    ? ["top", "bottom", "left", "right"]
    : ["left", "right", "top", "bottom"];
  order.forEach((side, i) => {
    if (counts[i] > 0) pushSide(counts[i], side);
  });

  return slots;
}

/** Short label shown inside a chair, e.g. "Aarav Sharma" -> "AS". */
export function guestInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

/** Compact chair-side label, e.g. "Aarav Sharma" -> "Aarav S." */
export function shortGuestName(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length <= 1) return name.trim();
  return `${parts[0]} ${parts[parts.length - 1][0]}.`;
}

/** Deterministic, readable hue per family group, used to colour-code groups. */
export function groupHue(groupId: string): number {
  let hash = 0;
  for (let i = 0; i < groupId.length; i += 1) {
    hash = (hash * 31 + groupId.charCodeAt(i)) % 360;
  }
  return hash;
}
