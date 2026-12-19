import type { LayoutIssue, VenueFixture, VenueTable, VenueZone } from "../../types/domain";
import { boxWithinBounds, boxesOverlap, fixtureBox, tableBox, zoneBox } from "./geometry";

/**
 * Client-side mirror of `backend/app/services/layout_geometry.validate_layout`.
 *
 * Running the same rules locally lets the canvas flag an illegal drop the moment
 * it happens instead of after a round trip. The server still re-validates every
 * save, so this is feedback, never the authority.
 */
export function validateDraftLayout(input: {
  venueWidth: number;
  venueHeight: number;
  zones: VenueZone[];
  fixtures: VenueFixture[];
  tables: VenueTable[];
}): LayoutIssue[] {
  const { venueWidth, venueHeight, zones, fixtures, tables } = input;
  const issues: LayoutIssue[] = [];

  const seenFixtureIds = new Set<string>();
  fixtures.forEach((fixture) => {
    if (seenFixtureIds.has(fixture.fixture_id)) {
      issues.push({
        code: "LAYOUT_DUPLICATE_FIXTURE_ID",
        severity: "error",
        message: `Duplicate fixture id '${fixture.fixture_id}'.`,
        table_ids: [],
        fixture_ids: [fixture.fixture_id],
        zone_ids: [],
      });
    }
    seenFixtureIds.add(fixture.fixture_id);
  });

  zones.forEach((zone) => {
    if (!boxWithinBounds(zoneBox(zone), venueWidth, venueHeight)) {
      issues.push({
        code: "LAYOUT_ZONE_OUT_OF_BOUNDS",
        severity: "error",
        message: `Zone '${zone.name}' extends beyond the venue canvas.`,
        table_ids: [],
        fixture_ids: [],
        zone_ids: [zone.zone_id],
      });
    }
  });

  const fixtureBoxes = fixtures.map((fixture) => ({ fixture, box: fixtureBox(fixture) }));
  fixtureBoxes.forEach(({ fixture, box }) => {
    if (!boxWithinBounds(box, venueWidth, venueHeight)) {
      issues.push({
        code: "LAYOUT_FIXTURE_OUT_OF_BOUNDS",
        severity: "error",
        message: `${fixture.label} extends beyond the venue canvas.`,
        table_ids: [],
        fixture_ids: [fixture.fixture_id],
        zone_ids: [],
      });
    }
  });

  const zoneById = new Map(zones.map((z) => [z.zone_id, z]));
  const tableBoxes = tables.map((table) => ({ table, box: tableBox(table) }));

  tableBoxes.forEach(({ table, box }) => {
    if (!boxWithinBounds(box, venueWidth, venueHeight)) {
      issues.push({
        code: "LAYOUT_TABLE_OUT_OF_BOUNDS",
        severity: "error",
        message: `Table '${table.label}' extends beyond the ${Math.round(
          venueWidth
        )} × ${Math.round(venueHeight)} venue canvas.`,
        table_ids: [table.table_id],
        fixture_ids: [],
        zone_ids: [],
      });
    }

    if (table.zone_id) {
      const zone = zoneById.get(table.zone_id);
      if (!zone) {
        issues.push({
          code: "LAYOUT_UNKNOWN_ZONE",
          severity: "warning",
          message: `Table '${table.label}' references unknown zone '${table.zone_id}'.`,
          table_ids: [table.table_id],
          fixture_ids: [],
          zone_ids: [],
        });
      } else {
        const zBox = zoneBox(zone);
        const cx = (box.minX + box.maxX) / 2;
        const cy = (box.minY + box.maxY) / 2;
        const inside =
          cx >= zBox.minX && cx <= zBox.maxX && cy >= zBox.minY && cy <= zBox.maxY;
        if (!inside) {
          issues.push({
            code: "LAYOUT_TABLE_OUTSIDE_ZONE",
            severity: "warning",
            message: `Table '${table.label}' is placed outside its assigned zone '${zone.name}'; zone-based comfort metrics may be misleading.`,
            table_ids: [table.table_id],
            fixture_ids: [],
            zone_ids: [zone.zone_id],
          });
        }
      }
    }
  });

  for (let i = 0; i < tableBoxes.length; i += 1) {
    for (let j = i + 1; j < tableBoxes.length; j += 1) {
      if (boxesOverlap(tableBoxes[i].box, tableBoxes[j].box)) {
        issues.push({
          code: "LAYOUT_TABLE_OVERLAP",
          severity: "error",
          message: `Tables '${tableBoxes[i].table.label}' and '${tableBoxes[j].table.label}' overlap on the floor plan.`,
          table_ids: [tableBoxes[i].table.table_id, tableBoxes[j].table.table_id],
          fixture_ids: [],
          zone_ids: [],
        });
      }
    }
    fixtureBoxes.forEach(({ fixture, box }) => {
      if (fixture.is_blocking && boxesOverlap(tableBoxes[i].box, box)) {
        issues.push({
          code: "LAYOUT_TABLE_BLOCKED_BY_FIXTURE",
          severity: "error",
          message: `Table '${tableBoxes[i].table.label}' overlaps ${fixture.label}.`,
          table_ids: [tableBoxes[i].table.table_id],
          fixture_ids: [fixture.fixture_id],
          zone_ids: [],
        });
      }
    });
  }

  return issues;
}
