import type { FixtureKind } from "../../types/domain";

export interface FixtureStyle {
  fill: string;
  stroke: string;
  label: string;
  /** Hatched fixtures read as "structure", solid ones as "furniture". */
  hatched?: boolean;
}

export const FIXTURE_STYLES: Record<FixtureKind, FixtureStyle> = {
  wall: { fill: "#4B3834", stroke: "#2B1D1B", label: "Wall" },
  entrance: { fill: "#D8F0E2", stroke: "#2E7D52", label: "Entrance" },
  exit: { fill: "#FBE3E3", stroke: "#B3261E", label: "Exit" },
  stage: { fill: "#EADFF5", stroke: "#6A4A9C", label: "Stage" },
  mandap: { fill: "#F7E2EC", stroke: "#6D1D3A", label: "Mandap" },
  dance_floor: { fill: "#FBF0D6", stroke: "#B4843D", label: "Dance Floor", hatched: true },
  buffet: { fill: "#E6EEF8", stroke: "#2F5D9E", label: "Buffet" },
  bar: { fill: "#E6EEF8", stroke: "#2F5D9E", label: "Bar" },
  pathway: { fill: "#F0ECE4", stroke: "#9A8A79", label: "Pathway", hatched: true },
  pillar: { fill: "#6B5A52", stroke: "#3D2B27", label: "Pillar" },
  restroom: { fill: "#E9E4F2", stroke: "#6A5B8C", label: "Restrooms" },
  gift_table: { fill: "#F6E7D8", stroke: "#A8703C", label: "Gifts" },
  dj_booth: { fill: "#E2E8F5", stroke: "#3B4E86", label: "DJ" },
  obstacle: { fill: "#E4E0DB", stroke: "#7A635E", label: "Obstacle" },
};

export const FIXTURE_KIND_ORDER: FixtureKind[] = [
  "wall",
  "stage",
  "mandap",
  "dance_floor",
  "buffet",
  "bar",
  "dj_booth",
  "gift_table",
  "pathway",
  "entrance",
  "exit",
  "pillar",
  "restroom",
  "obstacle",
];

/** Sensible starting footprint when an organizer draws a fixture with a click. */
export const FIXTURE_DEFAULT_SIZE: Partial<Record<FixtureKind, { w: number; h: number }>> = {
  wall: { w: 400, h: 14 },
  pillar: { w: 60, h: 60 },
  entrance: { w: 220, h: 50 },
  exit: { w: 200, h: 50 },
  pathway: { w: 60, h: 400 },
  dance_floor: { w: 400, h: 260 },
  stage: { w: 400, h: 160 },
  mandap: { w: 460, h: 180 },
  buffet: { w: 240, h: 380 },
  bar: { w: 220, h: 160 },
  dj_booth: { w: 200, h: 120 },
  gift_table: { w: 180, h: 80 },
  restroom: { w: 200, h: 180 },
  obstacle: { w: 140, h: 140 },
};
