export type Side = "bride" | "groom" | "mutual";

export type RsvpStatus = "confirmed" | "pending" | "late_rsvp" | "declined";

export type TableShape = "round" | "rect" | "square" | "oval";

export type TablePurpose =
  | "standard"
  | "head"
  | "sweetheart"
  | "vip"
  | "family"
  | "kids"
  | "elders"
  | "staff";

export type FixtureKind =
  | "wall"
  | "entrance"
  | "exit"
  | "stage"
  | "mandap"
  | "dance_floor"
  | "buffet"
  | "bar"
  | "pathway"
  | "pillar"
  | "restroom"
  | "gift_table"
  | "dj_booth"
  | "obstacle";

export type PlanTrigger = "initial" | "late_rsvp" | "manual_edit";

export type PlanStatus =
  | "optimal"
  | "feasible"
  | "infeasible"
  | "unknown"
  | "model_invalid";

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

export interface VenueFixture {
  fixture_id: string;
  kind: FixtureKind;
  label: string;
  x: number;
  y: number;
  width: number;
  height: number;
  rotation_deg: number;
  is_blocking: boolean;
  notes: string | null;
}

export type EventRole = "owner" | "admin" | "planner" | "viewer";

export type InvitationStatus = "pending" | "accepted" | "revoked" | "expired";

export interface User {
  user_id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AuthSessionResponse {
  user: User;
  token: string;
  expires_at: string;
}

export interface EventMember {
  event_id: string;
  user_id: string;
  role: EventRole;
  email: string | null;
  display_name: string | null;
  invited_by_user_id: string | null;
  joined_at: string;
}

export interface EventInvitation {
  invitation_id: string;
  event_id: string;
  event_name: string | null;
  email: string;
  role: EventRole;
  invited_by_user_id: string;
  invited_by_name: string | null;
  status: InvitationStatus;
  expires_at: string;
  created_at: string;
  accepted_by_user_id: string | null;
  accepted_at: string | null;
}

export interface AuthMeResponse {
  user: User;
  auth_enabled: boolean;
  pending_invitations: EventInvitation[];
}

export interface InviteCreateResponse {
  invitation: EventInvitation;
  invite_token: string;
}

export interface AuditLogEntry {
  audit_id: string;
  event_id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  actor: string;
  actor_user_id: string | null;
  summary: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface CollaborationEventMessage {
  type: string;
  event_id: string;
  actor: string;
  actor_user_id: string | null;
  details: Record<string, unknown>;
  timestamp: string;
}

export interface Event {
  event_id: string;
  name: string;
  date: string;
  venue_name: string;
  status: string;
  owner_user_id?: string | null;
  active_plan_id: string | null;
  zones: VenueZone[];
  fixtures: VenueFixture[];
  venue_width: number;
  venue_height: number;
  grid_size: number;
  version?: number;
  created_at: string;
  updated_at?: string;
}

export interface VenueTable {
  table_id: string;
  event_id: string;
  label: string;
  capacity: number;
  shape: TableShape;
  x: number;
  y: number;
  width: number;
  height: number;
  rotation_deg: number;
  purpose: TablePurpose;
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
  revision?: number;
  baseline_plan_id?: string | null;
  baseline_revision?: number | null;
  trigger: PlanTrigger;
  status: PlanStatus;
  objective_score: number | null;
  satisfaction_pct: number;
  churn_count: number;
  assignment_count: number;
  metrics: Record<string, number>;
  diagnostics: DiagnosticItem[];
  created_at: string;
  updated_at?: string;
}

export interface SeatAssignment {
  plan_id: string;
  event_id: string;
  guest_id: string;
  table_id: string;
  seat_index: number;
  is_locked: boolean;
  is_manual: boolean;
  changed_from_table_id: string | null;
  reasons: string[];
  soft_penalties: string[];
}

export interface OptimizerWeights {
  group_split_weight: number;
  elderly_comfort_weight: number;
  occupancy_imbalance_weight: number;
  side_cohesion_weight: number;
  churn_weight: number;
}

export interface TableOccupancy {
  table_id: string;
  label: string;
  capacity: number;
  assigned_count: number;
  utilization_pct: number;
}

export interface SeatingPlanSummary {
  total_confirmed_guests: number;
  assigned_guests: number;
  unassigned_guests: number;
  tables_used: number;
  total_tables: number;
  total_available_seats: number;
  occupancy_pct: number;
  table_occupancies: TableOccupancy[];
  solver_status: PlanStatus;
  objective_score: number | null;
  recomputed_objective_score: number | null;
  group_cohesion_pct: number;
  group_split_count: number;
  elderly_comfort_pct: number;
  stability_pct: number;
  execution_time_ms: number;
  optimality_proven: boolean;
  num_variables: number;
  num_constraints: number;
  churn_count: number;
}

export interface EventSummaryStats {
  total_guests: number;
  confirmed_guests: number;
  pending_guests?: number;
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
  my_role?: EventRole | null;
}

export interface PaginatedResponse<T> {
  items: T[];
  next_cursor: string | null;
  limit: number;
}

export interface EventListResponse extends PaginatedResponse<Event> {
  event_roles?: Record<string, EventRole>;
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
  database_ready?: boolean;
  alembic_revision?: string | null;
  auth_enabled?: boolean;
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
  zones?: VenueZone[];
  fixtures?: VenueFixture[];
  venue_width?: number;
  venue_height?: number;
  grid_size?: number;
  expected_version?: number;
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
  width?: number | null;
  height?: number | null;
  rotation_deg?: number;
  purpose?: TablePurpose;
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

export interface AssignmentLockInput {
  guest_id: string;
  table_id: string;
  is_locked: boolean;
}

export interface OptimizePlanRequest {
  time_limit_sec?: number;
  random_seed?: number | null;
  num_search_workers?: number;
  trigger?: PlanTrigger;
  weights?: Partial<OptimizerWeights>;
  previous_plan_id?: string | null;
  previous_assignments?: AssignmentLockInput[];
  locked_assignments?: AssignmentLockInput[];
  persist?: boolean;
  activate?: boolean;
}

export interface OptimizePlanResponse {
  status: PlanStatus;
  persisted: boolean;
  plan: SeatingPlan | null;
  assignments: SeatAssignment[];
  summary: SeatingPlanSummary;
  diagnostics: DiagnosticItem[];
}

export interface PlanDetailResponse {
  plan: SeatingPlan;
  assignments: SeatAssignment[];
  summary: SeatingPlanSummary | null;
}

export interface ActivatePlanResponse {
  event: Event;
  plan: SeatingPlan;
}

export interface MoveGuestRequest {
  guest_id: string;
  target_table_id: string;
  lock_after_move?: boolean | null;
  expected_revision?: number;
}

export interface GuestAssignmentDiffItem {
  guest_id: string;
  name: string;
  group_id: string;
  rsvp_status: RsvpStatus;
  baseline_table_id: string | null;
  baseline_table_label: string | null;
  candidate_table_id: string | null;
  candidate_table_label: string | null;
}

export interface TableOccupancyDelta {
  table_id: string;
  label: string;
  capacity: number;
  baseline_count: number;
  candidate_count: number;
  delta: number;
}

export interface PlanComparisonResponse {
  baseline_plan_id: string | null;
  candidate_plan_id: string;
  changed_count: number;
  unchanged_count: number;
  newly_assigned_count: number;
  removed_or_unconfirmed_count: number;
  unassigned_confirmed_count: number;
  baseline_group_cohesion_pct: number | null;
  candidate_group_cohesion_pct: number;
  group_cohesion_delta_pct: number | null;
  changed_guests: GuestAssignmentDiffItem[];
  newly_assigned_guests: GuestAssignmentDiffItem[];
  removed_or_unconfirmed_guests: GuestAssignmentDiffItem[];
  unassigned_confirmed_guests: GuestAssignmentDiffItem[];
  table_occupancy_deltas: TableOccupancyDelta[];
}

// --- Phase 4: interactive venue canvas ---

export interface LayoutIssue {
  code: string;
  severity: "error" | "warning";
  message: string;
  table_ids: string[];
  fixture_ids: string[];
  zone_ids: string[];
}

export interface VenueLayout {
  event_id: string;
  venue_name: string;
  venue_width: number;
  venue_height: number;
  grid_size: number;
  zones: VenueZone[];
  fixtures: VenueFixture[];
  tables: VenueTable[];
  issues: LayoutIssue[];
  event_version?: number;
}

export interface LayoutTableGeometryInput {
  table_id: string;
  x: number;
  y: number;
  width?: number;
  height?: number;
  rotation_deg?: number;
  shape?: TableShape;
  purpose?: TablePurpose;
  zone_id?: string | null;
}

export interface VenueLayoutPutRequest {
  venue_width?: number;
  venue_height?: number;
  grid_size?: number;
  zones?: VenueZone[];
  fixtures?: VenueFixture[];
  tables?: LayoutTableGeometryInput[];
  enforce_validation?: boolean;
  expected_version?: number;
}

export interface VenueLayoutValidateRequest {
  venue_width?: number;
  venue_height?: number;
  zones?: VenueZone[];
  fixtures?: VenueFixture[];
  tables?: LayoutTableGeometryInput[];
}

export interface LayoutValidationResponse {
  is_valid: boolean;
  error_count: number;
  warning_count: number;
  issues: LayoutIssue[];
}

export interface VenueLayoutSnapshot {
  snapshot_id: string;
  event_id: string;
  name: string;
  description: string | null;
  venue_width: number;
  venue_height: number;
  grid_size: number;
  zones: VenueZone[];
  fixtures: VenueFixture[];
  tables: VenueTable[];
  created_at: string;
}

export interface AssignSeatRequest {
  guest_id: string;
  target_table_id?: string | null;
  target_seat_index?: number | null;
  on_occupied?: "swap" | "reject";
  lock_after_move?: boolean | null;
  expected_revision?: number;
}

export interface TableDeleteResponse {
  table_id: string;
  deleted: boolean;
  remaining_tables: number;
}
