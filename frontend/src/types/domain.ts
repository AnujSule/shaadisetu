export type Side = "bride" | "groom" | "mutual";

export type RsvpStatus = "confirmed" | "late_rsvp" | "declined";

export type TableShape = "round" | "rect";

export type PlanTrigger = "initial" | "late_rsvp" | "manual_edit";

export type PlanStatus = "optimal" | "feasible" | "infeasible";

export interface VenueZone {
  zone_id: string;
  name: string;
  is_warm: boolean;
  near_draught: boolean;
  near_stage: boolean;
  is_accessible_route: boolean;
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface Event {
  event_id: string;
  name: string;
  date: string;
  venue_name: string;
  status: string;
  active_plan_id: string | null;
  zones: VenueZone[];
  created_at: string;
}

export interface VenueTable {
  table_id: string;
  event_id: string;
  label: string;
  capacity: number;
  shape: TableShape;
  x: number;
  y: number;
  zone_id: string | null;
  is_wheelchair_accessible: boolean;
  is_warm_comfort: boolean;
  away_from_draughts: boolean;
  vip_priority: number;
}

export interface Guest {
  guest_id: string;
  event_id: string;
  name: string;
  side: Side;
  group_id: string;
  rsvp_status: RsvpStatus;
  is_elderly: boolean;
  needs_wheelchair: boolean;
  vip_tier: number;
  meal_tag: string | null;
  notes: string | null;
}

export interface GuestConflict {
  conflict_id: string;
  event_id: string;
  guest_a_id: string;
  guest_b_id: string;
  reason: string | null;
}

export interface DiagnosticItem {
  code: string;
  severity: "error" | "warning" | "info";
  message: string;
  details: Record<string, unknown>;
}

export interface SeatingPlan {
  plan_id: string;
  event_id: string;
  version: number;
  trigger: PlanTrigger;
  status: PlanStatus;
  objective_score: number | null;
  satisfaction_pct: number;
  churn_count: number;
  assignment_count: number;
  metrics: Record<string, number>;
  diagnostics: DiagnosticItem[];
  created_at: string;
}

export interface SeatAssignment {
  plan_id: string;
  event_id: string;
  guest_id: string;
  table_id: string;
  seat_index: number;
  is_locked: boolean;
  changed_from_table_id: string | null;
  reasons: string[];
  soft_penalties: string[];
}

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  storage_backend: string;
  python_version: string;
  timestamp: string;
}
