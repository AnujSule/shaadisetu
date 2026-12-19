import type {
  ActivatePlanResponse,
  AssignSeatRequest,
  ConflictCreateInput,
  Event,
  EventCreateInput,
  EventUpdateInput,
  EventWorkspace,
  Guest,
  GuestConflict,
  GuestCreateInput,
  GuestQueryParams,
  GuestUpdateInput,
  HealthResponse,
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

export function listEvents(limit = 50, cursor?: string | null): Promise<PaginatedResponse<Event>> {
  const params = new URLSearchParams({ limit: String(limit) });
  if (cursor) {
    params.set("cursor", cursor);
  }
  return apiFetch<PaginatedResponse<Event>>(`/api/v1/events?${params.toString()}`);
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
  isLocked: boolean
): Promise<SeatAssignment> {
  return apiFetch<SeatAssignment>(
    `/api/v1/events/${eventId}/plans/${planId}/assignments/${guestId}/lock`,
    {
      method: "PATCH",
      body: JSON.stringify({ is_locked: isLocked }),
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
