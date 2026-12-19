import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { EventWorkspace, PlanDetailResponse, SeatingPlan } from "./types/domain";

const EVENT_ID = "11111111-1111-4111-8111-111111111111";
const PLAN_1_ID = "aaaa1111-1111-4111-8111-111111111111";
const PLAN_2_ID = "bbbb2222-2222-4222-8222-222222222222";
const TABLE_1_ID = "33333333-3333-4333-8333-333333333333";
const TABLE_2_ID = "44444444-4444-4444-8444-444444444444";
const GUEST_1_ID = "55555555-5555-4555-8555-555555555555";
const GUEST_2_ID = "66666666-6666-4666-8666-666666666666";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const BASE_EVENT = {
  event_id: EVENT_ID,
  name: "Ananya & Rohan Wedding",
  date: "2026-12-20",
  venue_name: "Rambagh Palace",
  status: "planning",
  active_plan_id: PLAN_1_ID,
  zones: [
    {
      zone_id: "z_vip",
      name: "Mandap Front",
      is_warm: true,
      near_draught: false,
      near_stage: true,
      is_accessible_route: true,
      x: 50,
      y: 50,
      width: 300,
      height: 200,
    },
    {
      zone_id: "z_garden",
      name: "Garden Patio",
      is_warm: false,
      near_draught: true,
      near_stage: false,
      is_accessible_route: false,
      x: 400,
      y: 50,
      width: 300,
      height: 200,
    },
  ],
  fixtures: [],
  venue_width: 1200,
  venue_height: 820,
  grid_size: 10,
  created_at: "2026-12-18T08:00:00Z",
};

const TABLES = [
  {
    table_id: TABLE_1_ID,
    event_id: EVENT_ID,
    label: "VIP-01",
    capacity: 2,
    shape: "rect" as const,
    x: 100,
    y: 100,
    width: 96,
    height: 90,
    rotation_deg: 0,
    purpose: "vip" as const,
    zone_id: "z_vip",
    is_wheelchair_accessible: true,
    is_warm_comfort: true,
    away_from_draughts: true,
    vip_priority: 8,
  },
  {
    table_id: TABLE_2_ID,
    event_id: EVENT_ID,
    label: "GARDEN-02",
    capacity: 4,
    shape: "round" as const,
    x: 450,
    y: 100,
    width: 80,
    height: 80,
    rotation_deg: 0,
    purpose: "standard" as const,
    zone_id: "z_garden",
    is_wheelchair_accessible: false,
    is_warm_comfort: false,
    away_from_draughts: false,
    vip_priority: 1,
  },
];

const GUESTS = [
  {
    guest_id: GUEST_1_ID,
    event_id: EVENT_ID,
    name: "Dadi Savitri Sharma",
    side: "bride" as const,
    group_id: "Sharma Elders",
    rsvp_status: "confirmed" as const,
    is_elderly: true,
    needs_wheelchair: true,
    vip_tier: 3,
    meal_tag: "Jain",
    notes: "Needs aisle access",
  },
  {
    guest_id: GUEST_2_ID,
    event_id: EVENT_ID,
    name: "Aarav Verma",
    side: "groom" as const,
    group_id: "Verma Cousins",
    rsvp_status: "confirmed" as const,
    is_elderly: false,
    needs_wheelchair: false,
    vip_tier: 1,
    meal_tag: "Vegetarian",
    notes: null,
  },
];

const PLAN_1: SeatingPlan = {
  plan_id: PLAN_1_ID,
  event_id: EVENT_ID,
  version: 1,
  trigger: "initial",
  status: "optimal",
  objective_score: 20,
  satisfaction_pct: 100,
  churn_count: 0,
  assignment_count: 2,
  metrics: { execution_time_ms: 42.5, group_cohesion_pct: 100 },
  diagnostics: [],
  created_at: "2026-12-18T08:05:00Z",
};

const PLAN_2: SeatingPlan = {
  ...PLAN_1,
  plan_id: PLAN_2_ID,
  version: 2,
  status: "feasible",
  trigger: "late_rsvp",
  churn_count: 1,
};

function makeDetail(plan = PLAN_1, locked1 = true, manual2 = false): PlanDetailResponse {
  return {
    plan,
    assignments: [
      {
        plan_id: plan.plan_id,
        event_id: EVENT_ID,
        guest_id: GUEST_1_ID,
        table_id: TABLE_1_ID,
        seat_index: 0,
        is_locked: locked1,
        is_manual: false,
        changed_from_table_id: null,
        reasons: [
          "Assigned to accessible table VIP-01 due to wheelchair accessibility requirements.",
          "Placed at VIP-01 in Mandap Front (warm, draught-free) for elderly comfort.",
        ],
        soft_penalties: [],
      },
      {
        plan_id: plan.plan_id,
        event_id: EVENT_ID,
        guest_id: GUEST_2_ID,
        table_id: TABLE_2_ID,
        seat_index: 0,
        is_locked: false,
        is_manual: manual2,
        changed_from_table_id: manual2 ? TABLE_1_ID : null,
        reasons: manual2
          ? ["Manually reassigned from VIP-01 to GARDEN-02."]
          : ["Assigned to GARDEN-02 with balanced table occupancy and zero conflicts."],
        soft_penalties: ["Verma Cousins spans 2 tables (1/2 at GARDEN-02)."],
      },
    ],
    summary: {
      total_confirmed_guests: 2,
      assigned_guests: 2,
      unassigned_guests: 0,
      tables_used: 2,
      total_tables: 2,
      total_available_seats: 6,
      occupancy_pct: 33.33,
      table_occupancies: [
        {
          table_id: TABLE_1_ID,
          label: "VIP-01",
          capacity: 2,
          assigned_count: 1,
          utilization_pct: 50,
        },
        {
          table_id: TABLE_2_ID,
          label: "GARDEN-02",
          capacity: 4,
          assigned_count: 1,
          utilization_pct: 25,
        },
      ],
      solver_status: plan.status,
      objective_score: 20,
      recomputed_objective_score: 20,
      group_cohesion_pct: 100,
      group_split_count: 0,
      elderly_comfort_pct: 100,
      stability_pct: 100,
      execution_time_ms: 42.5,
      optimality_proven: true,
      num_variables: 4,
      num_constraints: 4,
      churn_count: plan.churn_count,
    },
  };
}

function makeWorkspace(activePlanId: string | null = PLAN_1_ID): EventWorkspace {
  return {
    event: { ...BASE_EVENT, active_plan_id: activePlanId },
    tables: TABLES,
    guests: GUESTS,
    conflicts: [],
    summary: {
      total_guests: 2,
      confirmed_guests: 2,
      pending_guests: 0,
      late_rsvp_guests: 0,
      declined_guests: 0,
      elderly_guests: 1,
      wheelchair_guests: 1,
      group_count: 2,
      total_tables: 2,
      total_capacity: 6,
      accessible_tables: 1,
      accessible_capacity: 2,
      conflict_count: 0,
    },
    active_plan: activePlanId ? PLAN_1 : null,
    active_assignments: activePlanId ? makeDetail().assignments : [],
  };
}

describe("Phase 3B Seating Plan UI", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("loads existing plan metrics, table occupancy filters, guest search, and backend explanations", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/v1/health") {
        return jsonResponse({
          status: "ok",
          service: "ShaadiSetu API",
          version: "0.1.0",
          environment: "local",
          storage_backend: "memory",
          auth_enabled: false,
          python_version: "3.11.18",
          timestamp: "2026-12-18T08:00:00Z",
        });
      }
      if (url.startsWith("/api/v1/events?")) {
        return jsonResponse({ items: [BASE_EVENT], next_cursor: null, limit: 50 });
      }
      if (url === `/api/v1/events/${EVENT_ID}`) {
        return jsonResponse(makeWorkspace(PLAN_1_ID));
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/guests?`)) {
        return jsonResponse({ items: GUESTS, next_cursor: null, limit: 25 });
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/plans?`)) {
        return jsonResponse({ items: [PLAN_1], next_cursor: null, limit: 50 });
      }
      if (url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_1_ID}`) {
        return jsonResponse(makeDetail(PLAN_1, true, false));
      }
      return jsonResponse({ detail: `Unhandled ${url}` }, 404);
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Seating Plan/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Seating Plan/i }));

    // Summary metrics from API
    await waitFor(() => {
      expect(screen.getByText("2 / 2")).toBeInTheDocument();
      expect(screen.getByText("33.3%")).toBeInTheDocument();
      expect(screen.getByText("42.5 ms")).toBeInTheDocument();
    });

    // Filter tables by wheelchair accessibility
    fireEvent.click(screen.getByLabelText(/Wheelchair accessible only/i));
    expect(screen.getByRole("heading", { name: "VIP-01" })).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: "GARDEN-02" })
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByLabelText(/Wheelchair accessible only/i));

    // Search guest and inspect backend explanation + penalties
    fireEvent.change(screen.getByLabelText("Search seated guest by name"), {
      target: { value: "Aarav" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Aarav Verma/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/Verma Cousins spans 2 tables/i)
      ).toBeInTheDocument();
    });
  });

  it("generates candidate plan, compares against active plan, activates it, and handles INFEASIBLE/UNKNOWN", async () => {
    let activePlanId = PLAN_1_ID;
    let plansList = [PLAN_1];
    let optimizeCallCount = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/v1/health") {
        return jsonResponse({
          status: "ok",
          service: "ShaadiSetu API",
          version: "0.1.0",
          environment: "local",
          storage_backend: "memory",
          auth_enabled: false,
          python_version: "3.11.18",
          timestamp: "2026-12-18T08:00:00Z",
        });
      }
      if (url.startsWith("/api/v1/events?")) {
        return jsonResponse({
          items: [{ ...BASE_EVENT, active_plan_id: activePlanId }],
          next_cursor: null,
          limit: 50,
        });
      }
      if (url === `/api/v1/events/${EVENT_ID}`) {
        return jsonResponse(makeWorkspace(activePlanId));
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/guests?`)) {
        return jsonResponse({ items: GUESTS, next_cursor: null, limit: 25 });
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/plans?`)) {
        return jsonResponse({ items: plansList, next_cursor: null, limit: 50 });
      }
      if (url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_1_ID}`) {
        return jsonResponse(makeDetail(PLAN_1, true, false));
      }
      if (url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_2_ID}`) {
        return jsonResponse(makeDetail(PLAN_2, true, false));
      }
      if (url === `/api/v1/events/${EVENT_ID}/optimize` && init?.method === "POST") {
        optimizeCallCount += 1;
        if (optimizeCallCount === 1) {
          // Return INFEASIBLE first
          return jsonResponse({
            status: "infeasible",
            persisted: false,
            plan: null,
            assignments: [],
            summary: {
              ...makeDetail(PLAN_1).summary!,
              assigned_guests: 0,
              unassigned_guests: 2,
              solver_status: "infeasible",
            },
            diagnostics: [
              {
                code: "INSUFFICIENT_WHEELCHAIR_CAPACITY",
                severity: "error",
                message: "Accessible tables have insufficient seats.",
                details: {},
              },
            ],
          });
        }
        if (optimizeCallCount === 2) {
          // Return UNKNOWN second
          return jsonResponse({
            status: "unknown",
            persisted: false,
            plan: null,
            assignments: [],
            summary: {
              ...makeDetail(PLAN_1).summary!,
              assigned_guests: 0,
              unassigned_guests: 2,
              solver_status: "unknown",
            },
            diagnostics: [
              {
                code: "SOLVER_TIME_LIMIT_NO_SOLUTION",
                severity: "warning",
                message: "Solver timed out before finding a feasible plan.",
                details: {},
              },
            ],
          });
        }
        // Third call succeeds as candidate (activate=false)
        plansList = [PLAN_1, PLAN_2];
        const candDetail = makeDetail(PLAN_2, true, false);
        return jsonResponse({
          status: "feasible",
          persisted: true,
          plan: PLAN_2,
          assignments: candDetail.assignments,
          summary: candDetail.summary,
          diagnostics: [],
        });
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/plans/${PLAN_2_ID}/compare`)) {
        return jsonResponse({
          baseline_plan_id: PLAN_1_ID,
          candidate_plan_id: PLAN_2_ID,
          changed_count: 1,
          unchanged_count: 1,
          newly_assigned_count: 0,
          removed_or_unconfirmed_count: 0,
          unassigned_confirmed_count: 0,
          baseline_group_cohesion_pct: 90,
          candidate_group_cohesion_pct: 100,
          group_cohesion_delta_pct: 10,
          changed_guests: [
            {
              guest_id: GUEST_2_ID,
              name: "Aarav Verma",
              group_id: "Verma Cousins",
              rsvp_status: "confirmed",
              baseline_table_id: TABLE_1_ID,
              baseline_table_label: "VIP-01",
              candidate_table_id: TABLE_2_ID,
              candidate_table_label: "GARDEN-02",
            },
          ],
          newly_assigned_guests: [],
          removed_or_unconfirmed_guests: [],
          unassigned_confirmed_guests: [],
          table_occupancy_deltas: [
            {
              table_id: TABLE_1_ID,
              label: "VIP-01",
              capacity: 2,
              baseline_count: 2,
              candidate_count: 1,
              delta: -1,
            },
          ],
        });
      }
      if (
        url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_2_ID}/activate` &&
        init?.method === "POST"
      ) {
        activePlanId = PLAN_2_ID;
        return jsonResponse({
          event: { ...BASE_EVENT, active_plan_id: PLAN_2_ID },
          plan: PLAN_2,
        });
      }
      return jsonResponse({ detail: `Unhandled ${url}` }, 404);
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Seating Plan/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Seating Plan/i }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Generate Seating Plan" })).toBeInTheDocument();
    });

    // 1. INFEASIBLE handling
    fireEvent.click(screen.getByRole("button", { name: "Generate Seating Plan" }));
    await waitFor(() => {
      expect(
        screen.getByText(/INSUFFICIENT_WHEELCHAIR_CAPACITY/i)
      ).toBeInTheDocument();
    });

    // 2. UNKNOWN handling
    fireEvent.click(screen.getByRole("button", { name: "Generate Seating Plan" }));
    await waitFor(() => {
      expect(
        screen.getByText(/SOLVER_TIME_LIMIT_NO_SOLUTION/i)
      ).toBeInTheDocument();
    });

    // 3. Valid candidate generation (review before activation)
    fireEvent.click(screen.getByRole("button", { name: "Generate Seating Plan" }));
    await waitFor(() => {
      expect(
        screen.getByText(/Reviewing Candidate Plan v2 \(feasible\)/i)
      ).toBeInTheDocument();
    });
    expect(screen.getByText("+10.0%")).toBeInTheDocument();

    // Verify activate: false was sent on optimize
    const optCalls = fetchMock.mock.calls.filter(([u]) =>
      String(u).endsWith("/optimize")
    );
    expect(JSON.parse(String(optCalls[2][1]?.body)).activate).toBe(false);

    // 4. Approve & Activate Plan -> switches to Active Plan without Candidate Review section
    fireEvent.click(screen.getByRole("button", { name: "Approve & Activate Plan" }));
    await waitFor(() => {
      expect(screen.getByText("Active Plan")).toBeInTheDocument();
      expect(
        screen.queryByText(/Candidate Review & Approval/i)
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Approve & Activate Plan" })
      ).not.toBeInTheDocument();
    });
  });

  it("enforces locked guest protection, unlock toggle, and backend manual move validation errors", async () => {
    let locked1 = true;
    let manual2 = false;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/v1/health") {
        return jsonResponse({
          status: "ok",
          service: "ShaadiSetu API",
          version: "0.1.0",
          environment: "local",
          storage_backend: "memory",
          auth_enabled: false,
          python_version: "3.11.18",
          timestamp: "2026-12-18T08:00:00Z",
        });
      }
      if (url.startsWith("/api/v1/events?")) {
        return jsonResponse({ items: [BASE_EVENT], next_cursor: null, limit: 50 });
      }
      if (url === `/api/v1/events/${EVENT_ID}`) {
        return jsonResponse(makeWorkspace(PLAN_1_ID));
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/guests?`)) {
        return jsonResponse({ items: GUESTS, next_cursor: null, limit: 25 });
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/plans?`)) {
        return jsonResponse({ items: [PLAN_1], next_cursor: null, limit: 50 });
      }
      if (url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_1_ID}`) {
        return jsonResponse(makeDetail(PLAN_1, locked1, manual2));
      }
      if (
        url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_1_ID}/assignments/${GUEST_1_ID}/lock` &&
        init?.method === "PATCH"
      ) {
        const body = JSON.parse(String(init.body)) as { is_locked: boolean };
        locked1 = body.is_locked;
        return jsonResponse({
          ...makeDetail(PLAN_1, locked1, manual2).assignments[0],
          is_locked: locked1,
        });
      }
      if (
        url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_1_ID}/move` &&
        init?.method === "PATCH"
      ) {
        const body = JSON.parse(String(init.body)) as {
          guest_id: string;
          target_table_id: string;
        };
        if (body.guest_id === GUEST_1_ID && body.target_table_id === TABLE_2_ID) {
          return jsonResponse(
            {
              detail:
                "Wheelchair-accessible seating required for 'Dadi Savitri Sharma', but 'GARDEN-02' is not wheelchair accessible.",
            },
            422
          );
        }
        manual2 = true;
        return jsonResponse(makeDetail(PLAN_1, locked1, manual2));
      }
      return jsonResponse({ detail: `Unhandled ${url}` }, 404);
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Seating Plan/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Seating Plan/i }));

    await waitFor(() => {
      expect(screen.getAllByRole("button", { name: /Inspect \(1\)/i }).length).toBe(2);
    });

    // Expand VIP-01 table (sorted after GARDEN-02 alphabetically) to inspect locked Dadi Savitri Sharma
    fireEvent.click(screen.getAllByRole("button", { name: /Inspect \(1\)/i })[1]);

    const moveButtons = screen.getAllByRole("button", { name: "Move" });
    expect(moveButtons[0]).toBeDisabled(); // Locked guest cannot move

    // Unlock Dadi Savitri Sharma
    fireEvent.click(screen.getByRole("button", { name: "Unlock" }));
    await waitFor(() => {
      expect(screen.getAllByRole("button", { name: "Move" })[0]).not.toBeDisabled();
    });

    // Try moving wheelchair guest to inaccessible GARDEN-02 -> backend 422 message rendered
    fireEvent.click(screen.getAllByRole("button", { name: "Move" })[0]);
    fireEvent.change(screen.getByLabelText(/Target Table/i), {
      target: { value: TABLE_2_ID },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Move" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        /not wheelchair accessible/i
      );
    });
  });

  it("shows loading state during optimization, allows unlocked manual move marked Manual, and renders API errors", async () => {
    let manual2 = false;
    const optimizeResolvers: Array<(res: Response) => void> = [];
    let failPlans = false;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/v1/health") {
        return jsonResponse({
          status: "ok",
          service: "ShaadiSetu API",
          version: "0.1.0",
          environment: "local",
          storage_backend: "memory",
          auth_enabled: false,
          python_version: "3.11.18",
          timestamp: "2026-12-18T08:00:00Z",
        });
      }
      if (url.startsWith("/api/v1/events?")) {
        return jsonResponse({ items: [BASE_EVENT], next_cursor: null, limit: 50 });
      }
      if (url === `/api/v1/events/${EVENT_ID}`) {
        return jsonResponse(makeWorkspace(PLAN_1_ID));
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/guests?`)) {
        return jsonResponse({ items: GUESTS, next_cursor: null, limit: 25 });
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/plans?`)) {
        if (failPlans) {
          return jsonResponse({ detail: "Failed to fetch plans" }, 500);
        }
        return jsonResponse({ items: [PLAN_1], next_cursor: null, limit: 50 });
      }
      if (url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_1_ID}`) {
        return jsonResponse(makeDetail(PLAN_1, true, manual2));
      }
      if (url === `/api/v1/events/${EVENT_ID}/optimize` && init?.method === "POST") {
        return new Promise<Response>((resolve) => {
          optimizeResolvers.push(resolve);
        });
      }
      if (
        url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_1_ID}/move` &&
        init?.method === "PATCH"
      ) {
        manual2 = true;
        const detail = makeDetail(PLAN_1, true, true);
        detail.assignments[1] = {
          ...detail.assignments[1],
          table_id: TABLE_1_ID,
          is_manual: true,
          is_locked: false,
          reasons: ["Manually reassigned from GARDEN-02 to VIP-01."],
        };
        return jsonResponse(detail);
      }
      return jsonResponse({ detail: `Unhandled ${url}` }, 404);
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Seating Plan/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Seating Plan/i }));

    await waitFor(() => {
      expect(screen.getAllByRole("button", { name: /Inspect \(1\)/i }).length).toBe(2);
    });

    // Move unlocked Aarav Verma from GARDEN-02 (index 0) to VIP-01
    fireEvent.click(screen.getAllByRole("button", { name: /Inspect \(1\)/i })[0]);
    fireEvent.click(screen.getAllByRole("button", { name: "Move" })[0]);
    fireEvent.change(screen.getByLabelText(/Target Table/i), {
      target: { value: TABLE_1_ID },
    });
    fireEvent.click(screen.getByRole("button", { name: "Confirm Move" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    // Inspect VIP-01 -> Aarav Verma appears with Manual badge
    fireEvent.click(screen.getByRole("button", { name: /Inspect \(2\)|Inspect \(1\)/i }));
    await waitFor(() => {
      expect(screen.getByText("Manual")).toBeInTheDocument();
    });

    // Verify loading state while optimization request is in flight
    fireEvent.click(screen.getByRole("button", { name: "Generate Seating Plan" }));
    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "Running CP-SAT Optimizer..." })
      ).toBeDisabled();
    });

    // Resolve with network/API error and verify alert renders
    failPlans = true;
    optimizeResolvers[0]?.(jsonResponse({ detail: "Solver capacity exceeded" }, 500));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Solver capacity exceeded");
    });
  });

  it("never shows Candidate Review on the active plan, switches cleanly between active and candidate, and supports initial-plan approval", async () => {
    let activePlanId: string | null = null;
    let plansList: SeatingPlan[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/v1/health") {
        return jsonResponse({
          status: "ok",
          service: "ShaadiSetu API",
          version: "0.1.0",
          environment: "local",
          storage_backend: "memory",
          auth_enabled: false,
          python_version: "3.11.18",
          timestamp: "2026-12-18T08:00:00Z",
        });
      }
      if (url.startsWith("/api/v1/events?")) {
        return jsonResponse({
          items: [{ ...BASE_EVENT, active_plan_id: activePlanId }],
          next_cursor: null,
          limit: 50,
        });
      }
      if (url === `/api/v1/events/${EVENT_ID}`) {
        return jsonResponse(makeWorkspace(activePlanId));
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/guests?`)) {
        return jsonResponse({ items: GUESTS, next_cursor: null, limit: 25 });
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/plans?`)) {
        return jsonResponse({ items: plansList, next_cursor: null, limit: 50 });
      }
      if (url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_1_ID}`) {
        return jsonResponse(makeDetail({ ...PLAN_1, status: "feasible" }, true, false));
      }
      if (url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_2_ID}`) {
        return jsonResponse(makeDetail(PLAN_2, true, false));
      }
      if (url === `/api/v1/events/${EVENT_ID}/optimize` && init?.method === "POST") {
        const nextPlan = plansList.length === 0 ? { ...PLAN_1, status: "feasible" as const } : PLAN_2;
        plansList = plansList.length === 0 ? [nextPlan] : [plansList[0], PLAN_2];
        const detail = makeDetail(nextPlan, true, false);
        return jsonResponse({
          status: "feasible",
          persisted: true,
          plan: nextPlan,
          assignments: detail.assignments,
          summary: detail.summary,
          diagnostics: [],
        });
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/plans/${PLAN_1_ID}/compare`)) {
        return jsonResponse({
          baseline_plan_id: null,
          candidate_plan_id: PLAN_1_ID,
          changed_count: 0,
          unchanged_count: 0,
          newly_assigned_count: 2,
          removed_or_unconfirmed_count: 0,
          unassigned_confirmed_count: 0,
          baseline_group_cohesion_pct: null,
          candidate_group_cohesion_pct: 100,
          group_cohesion_delta_pct: null,
          changed_guests: [],
          newly_assigned_guests: [],
          removed_or_unconfirmed_guests: [],
          unassigned_confirmed_guests: [],
          table_occupancy_deltas: [],
        });
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/plans/${PLAN_2_ID}/compare`)) {
        return jsonResponse({
          baseline_plan_id: PLAN_1_ID,
          candidate_plan_id: PLAN_2_ID,
          changed_count: 1,
          unchanged_count: 1,
          newly_assigned_count: 0,
          removed_or_unconfirmed_count: 0,
          unassigned_confirmed_count: 0,
          baseline_group_cohesion_pct: 100,
          candidate_group_cohesion_pct: 100,
          group_cohesion_delta_pct: 0,
          changed_guests: [],
          newly_assigned_guests: [],
          removed_or_unconfirmed_guests: [],
          unassigned_confirmed_guests: [],
          table_occupancy_deltas: [],
        });
      }
      if (
        url === `/api/v1/events/${EVENT_ID}/plans/${PLAN_1_ID}/activate` &&
        init?.method === "POST"
      ) {
        activePlanId = PLAN_1_ID;
        return jsonResponse({
          event: { ...BASE_EVENT, active_plan_id: PLAN_1_ID },
          plan: { ...PLAN_1, status: "feasible" },
        });
      }
      return jsonResponse({ detail: `Unhandled ${url}` }, 404);
    });

    render(<App />);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Seating Plan/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: /Seating Plan/i }));

    // 1. Initial empty state explains no active plan exists yet
    await waitFor(() => {
      expect(screen.getByText("No active seating plan yet")).toBeInTheDocument();
    });

    // 2. Generate initial v1 -> shows Initial Plan Review & Approval (not Compare against: No baseline)
    fireEvent.click(screen.getByRole("button", { name: "Generate Seating Plan" }));
    await waitFor(() => {
      expect(screen.getByText(/Initial Plan Review & Approval/i)).toBeInTheDocument();
      expect(
        screen.getByText(/Reviewing Initial Plan v1 \(feasible\)/i)
      ).toBeInTheDocument();
      expect(
        screen.queryByText(/Compare against: No baseline/i)
      ).not.toBeInTheDocument();
    });

    // 3. Approve & Activate v1 -> Active Plan shown, Candidate Review & Activate button gone
    fireEvent.click(screen.getByRole("button", { name: "Approve & Activate Plan" }));
    await waitFor(() => {
      expect(screen.getByText("Active Plan")).toBeInTheDocument();
      expect(
        screen.queryByText(/Candidate Review & Approval/i)
      ).not.toBeInTheDocument();
      expect(
        screen.queryByText(/Reviewing Initial Plan v1/i)
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Approve & Activate Plan" })
      ).not.toBeInTheDocument();
    });

    // 4. Generate candidate v2 while v1 stays Active -> shows Candidate Review for v2 compared vs v1
    fireEvent.click(screen.getByRole("button", { name: "Generate Seating Plan" }));
    await waitFor(() => {
      expect(screen.getByText(/Candidate Review & Approval/i)).toBeInTheDocument();
      expect(
        screen.getByText(/Reviewing Candidate Plan v2 \(feasible\)/i)
      ).toBeInTheDocument();
    });

    // 5. Switch back to active v1 -> Candidate Review disappears again
    fireEvent.change(screen.getByLabelText("Select seating plan version"), {
      target: { value: PLAN_1_ID },
    });
    await waitFor(() => {
      expect(screen.getByText("Active Plan")).toBeInTheDocument();
      expect(
        screen.queryByText(/Candidate Review & Approval/i)
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Approve & Activate Plan" })
      ).not.toBeInTheDocument();
    });
  });
});
