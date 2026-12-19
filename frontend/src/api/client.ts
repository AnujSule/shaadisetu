import type {
  ActivatePlanResponse,
  AssignSeatRequest,
  AuditLogEntry,
  AuthMeResponse,
  AuthSessionResponse,
  ConflictCreateInput,
  Event,
  EventCreateInput,
  EventInvitation,
  EventListResponse,
  EventMember,
  EventRole,
  EventUpdateInput,
  EventWorkspace,
  Guest,
  GuestConflict,
  GuestCreateInput,
  GuestQueryParams,
  GuestUpdateInput,
  HealthResponse,
  InviteCreateResponse,
  LayoutValidationResponse,
  MoveGuestRequest,
  OptimizePlanRequest,
  OptimizePlanResponse,
  PaginatedResponse,
  PlanComparisonResponse,
  PlanDetailResponse,
  SeatAssignment,
  SeatingPlan,
  SeedDemoResponse,
  TableDeleteResponse,
  TableUpsertInput,
  VenueLayout,
  VenueLayoutPutRequest,
  VenueLayoutSnapshot,
  VenueLayoutValidateRequest,
  VenueTable,
} from "../types/domain";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function parseErrorMessage(response: Response): Promise<string> {
  const raw = await response.text();
  if (!raw) {
    return `HTTP ${response.status}`;
  }
  try {
    const parsed = JSON.parse(raw) as { detail?: unknown };
    if (typeof parsed.detail === "string") {
      return parsed.detail;
    }
    if (Array.isArray(parsed.detail)) {
      return parsed.detail
        .map((item) =>
          typeof item === "object" && item !== null && "msg" in item
            ? String((item as { msg: unknown }).msg)
            : JSON.stringify(item)
        )
        .join("; ");
    }
  } catch {
    // Non-JSON response body
  }
  return raw;
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  const response = await fetch(url, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    const message = await parseErrorMessage(response);
    throw new ApiError(response.status, message);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export function getHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/api/v1/health");
}

export function listEvents(limit = 50, cursor?: string | null): Promise<EventListResponse> {
  const params = new URLSearchParams({ limit: String(limit) });
  if (cursor) {
    params.set("cursor", cursor);
  }
  return apiFetch<EventListResponse>(`/api/v1/events?${params.toString()}`);
}

export function createEvent(payload: EventCreateInput): Promise<Event> {
  return apiFetch<Event>("/api/v1/events", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateEvent(eventId: string, payload: EventUpdateInput): Promise<Event> {
  return apiFetch<Event>(`/api/v1/events/${eventId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function getEventWorkspace(eventId: string): Promise<EventWorkspace> {
  return apiFetch<EventWorkspace>(`/api/v1/events/${eventId}`);
}

export function seedDemoWedding(seed = 42): Promise<SeedDemoResponse> {
  return apiFetch<SeedDemoResponse>(`/api/v1/events/seed-demo?seed=${seed}`, {
    method: "POST",
  });
}

export function listGuests(
  eventId: string,
  query: GuestQueryParams = {}
): Promise<PaginatedResponse<Guest>> {
  const params = new URLSearchParams();
  params.set("limit", String(query.limit ?? 25));
  if (query.cursor) params.set("cursor", query.cursor);
  if (query.search?.trim()) params.set("search", query.search.trim());
  if (query.group_id?.trim()) params.set("group_id", query.group_id.trim());
  if (query.rsvp_status) params.set("rsvp_status", query.rsvp_status);
  if (query.side) params.set("side", query.side);
  if (query.is_elderly !== null && query.is_elderly !== undefined) {
    params.set("is_elderly", String(query.is_elderly));
  }
  if (query.needs_wheelchair !== null && query.needs_wheelchair !== undefined) {
    params.set("needs_wheelchair", String(query.needs_wheelchair));
  }
  if (query.meal_tag?.trim()) params.set("meal_tag", query.meal_tag.trim());

  return apiFetch<PaginatedResponse<Guest>>(
    `/api/v1/events/${eventId}/guests?${params.toString()}`
  );
}

export function createGuest(eventId: string, payload: GuestCreateInput): Promise<Guest> {
  return apiFetch<Guest>(`/api/v1/events/${eventId}/guests`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateGuest(
  eventId: string,
  guestId: string,
  payload: GuestUpdateInput
): Promise<Guest> {
  return apiFetch<Guest>(`/api/v1/events/${eventId}/guests/${guestId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteGuest(eventId: string, guestId: string): Promise<void> {
  return apiFetch<void>(`/api/v1/events/${eventId}/guests/${guestId}`, {
    method: "DELETE",
  });
}

export function putTables(
  eventId: string,
  tables: TableUpsertInput[],
  replace = false
): Promise<VenueTable[]> {
  return apiFetch<VenueTable[]>(`/api/v1/events/${eventId}/tables`, {
    method: "PUT",
    body: JSON.stringify({ tables, replace }),
  });
}

export function updateTable(
  eventId: string,
  tableId: string,
  payload: Partial<TableUpsertInput>
): Promise<VenueTable> {
  return apiFetch<VenueTable>(`/api/v1/events/${eventId}/tables/${tableId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function createConflict(
  eventId: string,
  payload: ConflictCreateInput
): Promise<GuestConflict> {
  return apiFetch<GuestConflict>(`/api/v1/events/${eventId}/conflicts`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteConflict(eventId: string, conflictId: string): Promise<void> {
  return apiFetch<void>(`/api/v1/events/${eventId}/conflicts/${conflictId}`, {
    method: "DELETE",
  });
}

export function optimizePlan(
  eventId: string,
  payload: OptimizePlanRequest
): Promise<OptimizePlanResponse> {
  return apiFetch<OptimizePlanResponse>(`/api/v1/events/${eventId}/optimize`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listPlans(
  eventId: string,
  limit = 50,
  cursor?: string | null
): Promise<PaginatedResponse<SeatingPlan>> {
  const params = new URLSearchParams({ limit: String(limit) });
  if (cursor) {
    params.set("cursor", cursor);
  }
  return apiFetch<PaginatedResponse<SeatingPlan>>(
    `/api/v1/events/${eventId}/plans?${params.toString()}`
  );
}

export function getPlanDetail(
  eventId: string,
  planId: string
): Promise<PlanDetailResponse> {
  return apiFetch<PlanDetailResponse>(`/api/v1/events/${eventId}/plans/${planId}`);
}

export function activatePlan(
  eventId: string,
  planId: string
): Promise<ActivatePlanResponse> {
  return apiFetch<ActivatePlanResponse>(
    `/api/v1/events/${eventId}/plans/${planId}/activate`,
    { method: "POST" }
  );
}

export function moveGuestInPlan(
  eventId: string,
  planId: string,
  payload: MoveGuestRequest
): Promise<PlanDetailResponse> {
  return apiFetch<PlanDetailResponse>(
    `/api/v1/events/${eventId}/plans/${planId}/move`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    }
  );
}

export function setAssignmentLock(
  eventId: string,
  planId: string,
  guestId: string,
  isLocked: boolean,
  expectedRevision?: number
): Promise<SeatAssignment> {
  const body: { is_locked: boolean; expected_revision?: number } = { is_locked: isLocked };
  if (expectedRevision !== undefined) {
    body.expected_revision = expectedRevision;
  }
  return apiFetch<SeatAssignment>(
    `/api/v1/events/${eventId}/plans/${planId}/assignments/${guestId}/lock`,
    {
      method: "PATCH",
      body: JSON.stringify(body),
    }
  );
}

export function comparePlans(
  eventId: string,
  candidatePlanId: string,
  baselinePlanId?: string | null
): Promise<PlanComparisonResponse> {
  const params = new URLSearchParams();
  if (baselinePlanId) {
    params.set("baseline_plan_id", baselinePlanId);
  }
  const qs = params.toString();
  return apiFetch<PlanComparisonResponse>(
    `/api/v1/events/${eventId}/plans/${candidatePlanId}/compare${qs ? `?${qs}` : ""}`
  );
}

// --- Phase 4: venue floor-plan layout & chair-level seating ---

export function deleteTable(
  eventId: string,
  tableId: string
): Promise<TableDeleteResponse> {
  return apiFetch<TableDeleteResponse>(
    `/api/v1/events/${eventId}/tables/${tableId}`,
    { method: "DELETE" }
  );
}

export function getVenueLayout(eventId: string): Promise<VenueLayout> {
  return apiFetch<VenueLayout>(`/api/v1/events/${eventId}/layout`);
}

export function putVenueLayout(
  eventId: string,
  payload: VenueLayoutPutRequest
): Promise<VenueLayout> {
  return apiFetch<VenueLayout>(`/api/v1/events/${eventId}/layout`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function validateVenueLayout(
  eventId: string,
  payload: VenueLayoutValidateRequest
): Promise<LayoutValidationResponse> {
  return apiFetch<LayoutValidationResponse>(
    `/api/v1/events/${eventId}/layout/validate`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export function listLayoutSnapshots(
  eventId: string,
  limit = 50
): Promise<PaginatedResponse<VenueLayoutSnapshot>> {
  return apiFetch<PaginatedResponse<VenueLayoutSnapshot>>(
    `/api/v1/events/${eventId}/layout/snapshots?limit=${limit}`
  );
}

export function createLayoutSnapshot(
  eventId: string,
  name: string,
  description?: string | null
): Promise<VenueLayoutSnapshot> {
  return apiFetch<VenueLayoutSnapshot>(
    `/api/v1/events/${eventId}/layout/snapshots`,
    { method: "POST", body: JSON.stringify({ name, description: description ?? null }) }
  );
}

export function restoreLayoutSnapshot(
  eventId: string,
  snapshotId: string
): Promise<VenueLayout> {
  return apiFetch<VenueLayout>(
    `/api/v1/events/${eventId}/layout/snapshots/${snapshotId}/restore`,
    { method: "POST" }
  );
}

export function deleteLayoutSnapshot(
  eventId: string,
  snapshotId: string
): Promise<void> {
  return apiFetch<void>(
    `/api/v1/events/${eventId}/layout/snapshots/${snapshotId}`,
    { method: "DELETE" }
  );
}

export function assignSeat(
  eventId: string,
  planId: string,
  payload: AssignSeatRequest
): Promise<PlanDetailResponse> {
  return apiFetch<PlanDetailResponse>(
    `/api/v1/events/${eventId}/plans/${planId}/seat`,
    { method: "PATCH", body: JSON.stringify(payload) }
  );
}

// --- Phase 6: authentication, RBAC, invitations, collaboration & audit ---

export function registerAccount(payload: {
  email: string;
  display_name: string;
  password: string;
}): Promise<AuthSessionResponse> {
  return apiFetch<AuthSessionResponse>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginAccount(payload: {
  email: string;
  password: string;
}): Promise<AuthSessionResponse> {
  return apiFetch<AuthSessionResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function logoutAccount(): Promise<void> {
  return apiFetch<void>("/api/v1/auth/logout", { method: "POST" });
}

export function getMe(): Promise<AuthMeResponse> {
  return apiFetch<AuthMeResponse>("/api/v1/auth/me");
}

export function acceptInvitation(token: string): Promise<EventMember> {
  return apiFetch<EventMember>("/api/v1/auth/invitations/accept", {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export function listEventMembers(eventId: string): Promise<{ items: EventMember[] }> {
  return apiFetch<{ items: EventMember[] }>(`/api/v1/events/${eventId}/members`);
}

export function listEventInvitations(
  eventId: string
): Promise<{ items: EventInvitation[] }> {
  return apiFetch<{ items: EventInvitation[] }>(`/api/v1/events/${eventId}/invitations`);
}

export function createEventInvitation(
  eventId: string,
  email: string,
  role: EventRole
): Promise<InviteCreateResponse> {
  return apiFetch<InviteCreateResponse>(`/api/v1/events/${eventId}/invitations`, {
    method: "POST",
    body: JSON.stringify({ email, role }),
  });
}

export function revokeEventInvitation(
  eventId: string,
  invitationId: string
): Promise<EventInvitation> {
  return apiFetch<EventInvitation>(
    `/api/v1/events/${eventId}/invitations/${invitationId}`,
    { method: "DELETE" }
  );
}

export function updateEventMemberRole(
  eventId: string,
  userId: string,
  role: EventRole
): Promise<EventMember> {
  return apiFetch<EventMember>(`/api/v1/events/${eventId}/members/${userId}`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
}

export function removeEventMember(eventId: string, userId: string): Promise<void> {
  return apiFetch<void>(`/api/v1/events/${eventId}/members/${userId}`, {
    method: "DELETE",
  });
}

export function transferEventOwnership(
  eventId: string,
  newOwnerUserId: string
): Promise<Event> {
  return apiFetch<Event>(`/api/v1/events/${eventId}/transfer-ownership`, {
    method: "POST",
    body: JSON.stringify({ new_owner_user_id: newOwnerUserId }),
  });
}

export function listAuditLogs(
  eventId: string,
  options?: { limit?: number; cursor?: string | null; entityType?: string; action?: string }
): Promise<PaginatedResponse<AuditLogEntry>> {
  const params = new URLSearchParams({ limit: String(options?.limit ?? 50) });
  if (options?.cursor) params.set("cursor", options.cursor);
  if (options?.entityType) params.set("entity_type", options.entityType);
  if (options?.action) params.set("action", options.action);
  return apiFetch<PaginatedResponse<AuditLogEntry>>(
    `/api/v1/events/${eventId}/audit-logs?${params.toString()}`
  );
}

export function buildEventWebSocketUrl(eventId: string): string {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/api/v1/events/${eventId}/ws`;
}
