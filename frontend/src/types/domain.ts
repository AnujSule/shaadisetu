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

export interface EventSummaryStats {
  total_guests: number;
  confirmed_guests: number;
  late_rsvp_guests: number;
  declined_guests: number;
  elderly_guests: number;
  wheelchair_guests: number;
  group_count: number;
  total_tables: number;
  total_capacity: number;
  accessible_tables: number;
  accessible_capacity: number;
  conflict_count: number;
}

export interface EventWorkspace {
  event: Event;
  tables: VenueTable[];
  guests: Guest[];
  conflicts: GuestConflict[];
  summary: EventSummaryStats;
  active_plan: SeatingPlan | null;
  active_assignments: SeatAssignment[];
}

export interface PaginatedResponse<T> {
  items: T[];
  next_cursor: string | null;
  limit: number;
}

export interface SeedDemoResponse {
  event_id: string;
  created: boolean;
  seed: number;
  tables_count: number;
  guests_count: number;
  conflicts_count: number;
  event: Event;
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

export interface EventCreateInput {
  name: string;
  date: string;
  venue_name: string;
  zones?: VenueZone[];
}

export interface EventUpdateInput {
  name?: string;
  date?: string;
  venue_name?: string;
  status?: string;
}

export interface GuestCreateInput {
  name: string;
  side: Side;
  group_id: string;
  rsvp_status: RsvpStatus;
  is_elderly: boolean;
  needs_wheelchair: boolean;
  vip_tier: number;
  meal_tag?: string | null;
  notes?: string | null;
}

export interface GuestUpdateInput {
  name?: string;
  side?: Side;
  group_id?: string;
  rsvp_status?: RsvpStatus;
  is_elderly?: boolean;
  needs_wheelchair?: boolean;
  vip_tier?: number;
  meal_tag?: string | null;
  notes?: string | null;
}

export interface GuestQueryParams {
  limit?: number;
  cursor?: string | null;
  search?: string;
  group_id?: string;
  rsvp_status?: RsvpStatus | "";
  side?: Side | "";
  is_elderly?: boolean | null;
  needs_wheelchair?: boolean | null;
  meal_tag?: string;
}

export interface TableUpsertInput {
  table_id?: string;
  label: string;
  capacity: number;
  shape: TableShape;
  x: number;
  y: number;
  zone_id?: string | null;
  is_wheelchair_accessible: boolean;
  is_warm_comfort: boolean;
  away_from_draughts: boolean;
  vip_priority: number;
}

export interface ConflictCreateInput {
  guest_a_id: string;
  guest_b_id: string;
  reason?: string | null;
}
