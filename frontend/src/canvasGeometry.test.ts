import { describe, expect, it } from "vitest";
import {
  boxesOverlap,
  clampTableCentre,
  defaultTableFootprint,
  guestInitials,
  seatSlots,
  shortGuestName,
  snap,
  tableBox,
} from "./components/canvas/geometry";
import { validateDraftLayout } from "./components/canvas/validateLayout";
import type { VenueFixture, VenueTable, VenueZone } from "./types/domain";

function table(overrides: Partial<VenueTable> = {}): VenueTable {
  const base: VenueTable = {
    table_id: overrides.table_id ?? "t1",
    event_id: "e1",
    label: "T1",
    capacity: 8,
    shape: "round",
    x: 300,
    y: 300,
    width: 104,
    height: 104,
    rotation_deg: 0,
    purpose: "standard",
    zone_id: null,
    is_wheelchair_accessible: false,
    is_warm_comfort: true,
    away_from_draughts: true,
    vip_priority: 0,
  };
  return { ...base, ...overrides };
}

describe("canvas geometry", () => {
  it("derives the same default footprints as the backend", () => {
    expect(defaultTableFootprint("round", 8)).toEqual({ width: 104, height: 104 });
    expect(defaultTableFootprint("round", 2)).toEqual({ width: 80, height: 80 });
    expect(defaultTableFootprint("rect", 10)).toEqual({ width: 200, height: 90 });
    expect(defaultTableFootprint("oval", 10)).toEqual({ width: 170, height: 100 });
  });

  it("gives every chair a unique in-bounds index placed outside the table", () => {
    const round = table({ capacity: 10 });
    const slots = seatSlots(round);

    expect(slots).toHaveLength(10);
    expect(slots.map((s) => s.index)).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9]);
    // First chair sits at 12 o'clock, directly above the table centre.
    expect(slots[0].x).toBeCloseTo(round.x, 5);
    expect(slots[0].y).toBeLessThan(round.y - round.height / 2);
    slots.forEach((slot) => {
      const distance = Math.hypot(slot.x - round.x, slot.y - round.y);
      expect(distance).toBeGreaterThan(round.width / 2);
    });
  });

  it("seats rectangular tables along the long sides first", () => {
    const slots = seatSlots(table({ shape: "rect", capacity: 10, width: 200, height: 90 }));
    expect(slots).toHaveLength(10);
    const above = slots.filter((s) => s.y < 300).length;
    const below = slots.filter((s) => s.y > 300).length;
    expect(above).toBe(4);
    expect(below).toBe(4);
    expect(slots.filter((s) => Math.abs(s.y - 300) < 1)).toHaveLength(2);
  });

  it("rotating a rectangular table grows its bounding box but not a round one", () => {
    const rect0 = tableBox(table({ shape: "rect", width: 200, height: 90 }));
    const rect45 = tableBox(
      table({ shape: "rect", width: 200, height: 90, rotation_deg: 45 })
    );
    expect(rect45.maxX - rect45.minX).toBeGreaterThan(rect0.maxX - rect0.minX);

    const round0 = tableBox(table());
    const round45 = tableBox(table({ rotation_deg: 45 }));
    expect(round45).toEqual(round0);
  });

  it("treats touching tables as clear and interpenetrating ones as overlapping", () => {
    const a = tableBox(table({ table_id: "a", x: 300 }));
    const b = tableBox(table({ table_id: "b", x: 404 }));
    expect(boxesOverlap(a, b)).toBe(false);
    expect(boxesOverlap(a, tableBox(table({ table_id: "c", x: 380 })))).toBe(true);
  });

  it("snaps to the grid only when snapping is on", () => {
    expect(snap(237, 25, true)).toBe(225);
    expect(snap(237, 25, false)).toBe(237);
    expect(snap(237.456, 10, false)).toBe(237.46);
  });

  it("keeps a dragged table's whole footprint inside the venue", () => {
    const dragged = table({ x: -40, y: 10_000 });
    expect(clampTableCentre(dragged, 1000, 800)).toEqual({ x: 52, y: 748 });
  });

  it("formats chair labels", () => {
    expect(guestInitials("Aarav Sharma")).toBe("AS");
    expect(guestInitials("Priya")).toBe("PR");
    expect(shortGuestName("Aarav Kumar Sharma")).toBe("Aarav S.");
    expect(shortGuestName("Priya")).toBe("Priya");
  });
});

describe("client-side layout validation", () => {
  const zones: VenueZone[] = [
    {
      zone_id: "z1",
      name: "Hall",
      is_warm: true,
      near_draught: false,
      near_stage: false,
      is_accessible_route: true,
      x: 0,
      y: 0,
      width: 1000,
      height: 800,
    },
  ];
  const stage: VenueFixture = {
    fixture_id: "stage",
    kind: "stage",
    label: "Stage",
    x: 400,
    y: 20,
    width: 200,
    height: 100,
    rotation_deg: 0,
    is_blocking: true,
    notes: null,
  };

  const base = { venueWidth: 1000, venueHeight: 800, zones, fixtures: [stage] };

  it("accepts a well-spaced floor plan", () => {
    const issues = validateDraftLayout({
      ...base,
      tables: [
        table({ table_id: "a", label: "A", x: 200, y: 400, zone_id: "z1" }),
        table({ table_id: "b", label: "B", x: 500, y: 400, zone_id: "z1" }),
      ],
    });
    expect(issues).toEqual([]);
  });

  it("reports overlaps, out-of-bounds tables and blocked fixtures as errors", () => {
    const issues = validateDraftLayout({
      ...base,
      tables: [
        table({ table_id: "a", label: "A", x: 200, y: 400 }),
        table({ table_id: "b", label: "B", x: 240, y: 400 }),
        table({ table_id: "c", label: "C", x: 990, y: 400 }),
        table({ table_id: "d", label: "D", x: 500, y: 70 }),
      ],
    });
    const codes = issues.map((i) => i.code);
    expect(codes).toContain("LAYOUT_TABLE_OVERLAP");
    expect(codes).toContain("LAYOUT_TABLE_OUT_OF_BOUNDS");
    expect(codes).toContain("LAYOUT_TABLE_BLOCKED_BY_FIXTURE");
    expect(issues.every((i) => i.severity === "error")).toBe(true);
    const overlap = issues.find((i) => i.code === "LAYOUT_TABLE_OVERLAP");
    expect(overlap?.table_ids).toEqual(["a", "b"]);
  });

  it("downgrades a table outside its declared zone to a warning", () => {
    const issues = validateDraftLayout({
      ...base,
      zones: [{ ...zones[0], width: 300, height: 300 }],
      tables: [table({ table_id: "a", label: "A", x: 700, y: 600, zone_id: "z1" })],
    });
    expect(issues).toHaveLength(1);
    expect(issues[0].code).toBe("LAYOUT_TABLE_OUTSIDE_ZONE");
    expect(issues[0].severity).toBe("warning");
  });

  it("ignores non-blocking fixtures when checking table placement", () => {
    const issues = validateDraftLayout({
      ...base,
      fixtures: [{ ...stage, is_blocking: false }],
      tables: [table({ table_id: "d", label: "D", x: 500, y: 70 })],
    });
    expect(issues).toEqual([]);
  });
});
