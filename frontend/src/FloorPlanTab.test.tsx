import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FloorPlanTab } from "./components/canvas/FloorPlanTab";
import { seatSlots } from "./components/canvas/geometry";
import type {
  EventWorkspace,
  PlanDetailResponse,
  VenueLayout,
  VenueTable,
} from "./types/domain";

const EVENT_ID = "11111111-1111-4111-8111-111111111111";
const PLAN_ID = "22222222-2222-4222-8222-222222222222";
const TABLE_A = "33333333-3333-4333-8333-333333333333";
const TABLE_B = "44444444-4444-4444-8444-444444444444";
const GUEST_1 = "55555555-5555-4555-8555-555555555555";
const GUEST_2 = "66666666-6666-4666-8666-666666666666";
const GUEST_3 = "77777777-7777-4777-8777-777777777777";
const SNAPSHOT_ID = "88888888-8888-4888-8888-888888888888";

const CANVAS_RECT = { left: 0, top: 0, width: 800, height: 640 };
const PANEL_RECT = { left: 900, top: 0, width: 300, height: 420 };

const VENUE_WIDTH = 1200;
const VENUE_HEIGHT = 820;

function rect(r: { left: number; top: number; width: number; height: number }): DOMRect {
  return {
    ...r,
    right: r.left + r.width,
    bottom: r.top + r.height,
    x: r.left,
    y: r.top,
    toJSON: () => r,
  } as DOMRect;
}

function makeTable(overrides: Partial<VenueTable> & { table_id: string }): VenueTable {
  return {
    event_id: EVENT_ID,
    label: "T",
    capacity: 4,
    shape: "round",
    x: 300,
    y: 300,
    width: 80,
    height: 80,
    rotation_deg: 0,
    purpose: "standard",
    zone_id: "z_hall",
    is_wheelchair_accessible: false,
    is_warm_comfort: true,
    away_from_draughts: true,
    vip_priority: 0,
    ...overrides,
  };
}

const TABLES: VenueTable[] = [
  makeTable({
    table_id: TABLE_A,
    label: "MANDAP-01",
    x: 300,
    y: 300,
    purpose: "vip",
    vip_priority: 8,
    is_wheelchair_accessible: true,
  }),
  makeTable({ table_id: TABLE_B, label: "GARDEN-02", x: 800, y: 300 }),
];

const GUESTS = [
  {
    guest_id: GUEST_1,
    event_id: EVENT_ID,
    name: "Aarav Sharma",
    side: "bride" as const,
    group_id: "Sharma Family",
    rsvp_status: "confirmed" as const,
    is_elderly: false,
    needs_wheelchair: false,
    vip_tier: 0,
    meal_tag: null,
    notes: null,
  },
  {
    guest_id: GUEST_2,
    event_id: EVENT_ID,
    name: "Bhavna Mehta",
    side: "groom" as const,
    group_id: "Mehta Family",
    rsvp_status: "confirmed" as const,
    is_elderly: false,
    needs_wheelchair: false,
    vip_tier: 0,
    meal_tag: null,
    notes: null,
  },
  {
    guest_id: GUEST_3,
    event_id: EVENT_ID,
    name: "Chirag Verma",
    side: "mutual" as const,
    group_id: "Verma Family",
    rsvp_status: "confirmed" as const,
    is_elderly: false,
    needs_wheelchair: false,
    vip_tier: 0,
    meal_tag: null,
    notes: null,
  },
];

const BASE_EVENT = {
  event_id: EVENT_ID,
  name: "Ananya & Rohan Wedding",
  date: "2026-12-20",
  venue_name: "Rambagh Palace",
  status: "planning",
  active_plan_id: PLAN_ID,
  zones: [
    {
      zone_id: "z_hall",
      name: "Grand Hall",
      is_warm: true,
      near_draught: false,
      near_stage: true,
      is_accessible_route: true,
      x: 40,
      y: 40,
      width: 1100,
      height: 700,
    },
  ],
  fixtures: [
    {
      fixture_id: "mandap",
      kind: "mandap" as const,
      label: "Mandap & Wedding Stage",
      x: 480,
      y: 600,
      width: 300,
      height: 140,
      rotation_deg: 0,
      is_blocking: true,
      notes: null,
    },
  ],
  venue_width: VENUE_WIDTH,
  venue_height: VENUE_HEIGHT,
  grid_size: 10,
  created_at: "2026-12-18T08:00:00Z",
};

function makeWorkspace(): EventWorkspace {
  return {
    event: BASE_EVENT,
    tables: TABLES,
    guests: GUESTS,
    conflicts: [{ conflict_id: "c1", event_id: EVENT_ID, guest_a_id: GUEST_1, guest_b_id: GUEST_2, reason: "Feud" }],
    summary: {
      total_guests: 3,
      confirmed_guests: 3,
      pending_guests: 0,
      late_rsvp_guests: 0,
      declined_guests: 0,
      elderly_guests: 0,
      wheelchair_guests: 0,
      group_count: 3,
      total_tables: 2,
      total_capacity: 8,
      accessible_tables: 1,
      accessible_capacity: 4,
      conflict_count: 1,
    },
    active_plan: null,
    active_assignments: [],
  };
}

function makeLayout(tables: VenueTable[] = TABLES): VenueLayout {
  return {
    event_id: EVENT_ID,
    venue_name: "Rambagh Palace",
    venue_width: VENUE_WIDTH,
    venue_height: VENUE_HEIGHT,
    grid_size: 10,
    zones: BASE_EVENT.zones,
    fixtures: BASE_EVENT.fixtures,
    tables,
    issues: [],
  };
}

const PLAN = {
  plan_id: PLAN_ID,
  event_id: EVENT_ID,
  version: 1,
  revision: 1,
  baseline_plan_id: null,
  baseline_revision: null,
  trigger: "initial" as const,
  status: "optimal" as const,
  objective_score: 10,
  satisfaction_pct: 95,
  churn_count: 0,
  assignment_count: 2,
  metrics: {},
  diagnostics: [],
  created_at: "2026-12-18T09:00:00Z",
  updated_at: "2026-12-18T09:00:00Z",
};

function makePlanDetail(
  assignments: Array<{ guest_id: string; table_id: string; seat_index: number; is_manual?: boolean; is_locked?: boolean }>
): PlanDetailResponse {
  return {
    plan: { ...PLAN, assignment_count: assignments.length },
    assignments: assignments.map((a) => ({
      plan_id: PLAN_ID,
      event_id: EVENT_ID,
      guest_id: a.guest_id,
      table_id: a.table_id,
      seat_index: a.seat_index,
      is_locked: a.is_locked ?? false,
      is_manual: a.is_manual ?? false,
      changed_from_table_id: null,
      reasons: ["Assigned with balanced table occupancy and zero conflicts."],
      soft_penalties: [],
    })),
    summary: {
      total_confirmed_guests: 3,
      assigned_guests: assignments.length,
      unassigned_guests: 3 - assignments.length,
      tables_used: new Set(assignments.map((a) => a.table_id)).size,
      total_tables: 2,
      total_available_seats: 8,
      occupancy_pct: 25,
      table_occupancies: [],
      solver_status: "optimal",
      objective_score: 10,
      recomputed_objective_score: 10,
      group_cohesion_pct: 100,
      group_split_count: 0,
      elderly_comfort_pct: 100,
      stability_pct: 100,
      execution_time_ms: 12,
      optimality_proven: true,
      num_variables: 6,
      num_constraints: 8,
      churn_count: 0,
    },
  };
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

interface ServerState {
  layout: VenueLayout;
  planDetail: PlanDetailResponse;
  snapshots: unknown[];
}

interface Recorded {
  layoutPuts: unknown[];
  seatPatches: unknown[];
  tableDeletes: string[];
  snapshotPosts: unknown[];
  restores: string[];
}

function installFetch(state: ServerState, recorded: Recorded) {
  const handler = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;

    if (url.endsWith("/layout") && method === "GET") return jsonResponse(state.layout);
    if (url.endsWith("/layout") && method === "PUT") {
      recorded.layoutPuts.push(body);
      const moved = state.layout.tables.map((t) => {
        const patch = (body.tables ?? []).find(
          (p: { table_id: string }) => p.table_id === t.table_id
        );
        return patch ? { ...t, ...patch } : t;
      });
      state.layout = {
        ...state.layout,
        grid_size: body.grid_size ?? state.layout.grid_size,
        fixtures: body.fixtures ?? state.layout.fixtures,
        tables: moved,
      };
      return jsonResponse(state.layout);
    }
    if (url.includes("/layout/snapshots") && method === "POST" && url.endsWith("/restore")) {
      recorded.restores.push(url.split("/snapshots/")[1].replace("/restore", ""));
      return jsonResponse(state.layout);
    }
    if (url.endsWith("/layout/snapshots") && method === "POST") {
      recorded.snapshotPosts.push(body);
      const snapshot = {
        snapshot_id: SNAPSHOT_ID,
        event_id: EVENT_ID,
        name: body.name,
        description: null,
        venue_width: VENUE_WIDTH,
        venue_height: VENUE_HEIGHT,
        grid_size: 10,
        zones: BASE_EVENT.zones,
        fixtures: BASE_EVENT.fixtures,
        tables: state.layout.tables,
        created_at: "2026-12-19T10:00:00Z",
      };
      state.snapshots = [snapshot];
      return jsonResponse(snapshot, 201);
    }
    if (url.includes("/layout/snapshots") && method === "GET") {
      return jsonResponse({ items: state.snapshots, next_cursor: null, limit: 50 });
    }
    if (url.includes("/plans/") && url.endsWith("/seat") && method === "PATCH") {
      recorded.seatPatches.push(body);
      const kept = state.planDetail.assignments.filter(
        (a) => a.guest_id !== body.guest_id
      );
      const next = body.target_table_id
        ? [
            ...kept,
            {
              ...state.planDetail.assignments[0],
              guest_id: body.guest_id,
              table_id: body.target_table_id,
              seat_index: body.target_seat_index ?? 0,
              is_manual: true,
            },
          ]
        : kept;
      state.planDetail = {
        ...state.planDetail,
        plan: {
          ...state.planDetail.plan,
          revision: (state.planDetail.plan.revision ?? 1) + 1,
        },
        assignments: next,
        summary: {
          ...state.planDetail.summary!,
          assigned_guests: next.length,
          unassigned_guests: 3 - next.length,
        },
      };
      return jsonResponse(state.planDetail);
    }
    if (url.includes("/plans?") || url.endsWith("/plans")) {
      return jsonResponse({ items: [state.planDetail.plan], next_cursor: null, limit: 50 });
    }
    if (url.includes("/plans/") && method === "GET") return jsonResponse(state.planDetail);
    if (url.includes("/tables/") && method === "DELETE") {
      const tableId = url.split("/tables/")[1];
      recorded.tableDeletes.push(tableId);
      state.layout = {
        ...state.layout,
        tables: state.layout.tables.filter((t) => t.table_id !== tableId),
      };
      return jsonResponse({ table_id: tableId, deleted: true, remaining_tables: 1 });
    }
    if (url.endsWith("/tables") && method === "PUT") {
      const created = makeTable({
        table_id: "99999999-9999-4999-8999-999999999999",
        label: body.tables[0].label,
        x: body.tables[0].x,
        y: body.tables[0].y,
        capacity: body.tables[0].capacity,
        width: body.tables[0].width,
        height: body.tables[0].height,
        zone_id: null,
      });
      state.layout = { ...state.layout, tables: [...state.layout.tables, created] };
      return jsonResponse([created]);
    }
    throw new Error(`Unhandled request: ${method} ${url}`);
  });
  vi.stubGlobal("fetch", handler);
  return handler;
}

/** Map a canvas point to a screen point using the viewport the canvas fits on mount. */
function canvasToScreen(x: number, y: number) {
  const zoom = Math.min(
    (CANVAS_RECT.width - 64) / VENUE_WIDTH,
    (CANVAS_RECT.height - 64) / VENUE_HEIGHT
  );
  return {
    clientX: CANVAS_RECT.left + x * zoom + (CANVAS_RECT.width - VENUE_WIDTH * zoom) / 2,
    clientY: CANVAS_RECT.top + y * zoom + (CANVAS_RECT.height - VENUE_HEIGHT * zoom) / 2,
  };
}

let restoreRects: () => void;

beforeEach(() => {
  const original = Element.prototype.getBoundingClientRect;
  Element.prototype.getBoundingClientRect = function (this: Element) {
    const testid = (this as HTMLElement).dataset?.testid;
    if (testid === "venue-canvas") return rect(CANVAS_RECT);
    if (testid === "unassigned-guests-panel") return rect(PANEL_RECT);
    return rect({ left: 0, top: 0, width: 0, height: 0 });
  };
  restoreRects = () => {
    Element.prototype.getBoundingClientRect = original;
  };
});

afterEach(() => {
  restoreRects();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function setup(
  assignments = [
    { guest_id: GUEST_1, table_id: TABLE_A, seat_index: 0 },
    { guest_id: GUEST_2, table_id: TABLE_B, seat_index: 1 },
  ]
) {
  const state: ServerState = {
    layout: makeLayout(),
    planDetail: makePlanDetail(assignments),
    snapshots: [],
  };
  const recorded: Recorded = {
    layoutPuts: [],
    seatPatches: [],
    tableDeletes: [],
    snapshotPosts: [],
    restores: [],
  };
  installFetch(state, recorded);
  const onWorkspaceUpdated = vi.fn(async () => {});
  render(
    <FloorPlanTab workspace={makeWorkspace()} onWorkspaceUpdated={onWorkspaceUpdated} />
  );
  return { state, recorded, onWorkspaceUpdated };
}

describe("Phase 4 interactive venue floor plan", () => {
  it("renders the venue from above with zones, fixtures, tables and seated guests", async () => {
    setup();

    expect(await screen.findByLabelText("Venue floor plan")).toBeInTheDocument();
    expect(await screen.findByText("MANDAP-01")).toBeInTheDocument();
    expect(screen.getByText("GARDEN-02")).toBeInTheDocument();
    expect(screen.getByText("Grand Hall")).toBeInTheDocument();
    expect(screen.getByText("Mandap & Wedding Stage")).toBeInTheDocument();

    // Chair occupancy, accessibility and VIP markers are drawn on the table.
    expect(screen.getByText("1/4 ♿ ★")).toBeInTheDocument();
    // Guest initials are rendered on their individual chairs.
    expect(screen.getByText("AS")).toBeInTheDocument();
    expect(screen.getByText("BM")).toBeInTheDocument();

    // The one confirmed guest with no seat shows in the side panel.
    const panel = screen.getByTestId("unassigned-guests-panel");
    expect(within(panel).getByText("Unassigned Guests (1)")).toBeInTheDocument();
    expect(within(panel).getByText("Chirag Verma")).toBeInTheDocument();
  });

  it("seats an unassigned guest by dragging them onto a specific chair", async () => {
    const { recorded } = setup();
    const panel = await screen.findByTestId("unassigned-guests-panel");
    const guestChip = within(panel).getByText("Chirag Verma");

    const targetSeat = seatSlots(TABLES[1])[2];
    const drop = canvasToScreen(targetSeat.x, targetSeat.y);

    fireEvent.pointerDown(guestChip, { clientX: 950, clientY: 120 });
    fireEvent.pointerMove(window, drop);
    expect(
      await screen.findByText(/release to drop into this chair/i)
    ).toBeInTheDocument();
    fireEvent.pointerUp(window, drop);

    await waitFor(() => expect(recorded.seatPatches).toHaveLength(1));
    expect(recorded.seatPatches[0]).toEqual({
      guest_id: GUEST_3,
      target_table_id: TABLE_B,
      target_seat_index: 2,
      on_occupied: "swap",
      expected_revision: 1,
    });
    expect(await screen.findByText("Chirag Verma reseated.")).toBeInTheDocument();
    expect(screen.getByText("Unassigned Guests (0)")).toBeInTheDocument();
  });

  it("unseats a guest dragged from a chair onto the unassigned list, and undoes it", async () => {
    const { recorded } = setup();
    await screen.findByText("MANDAP-01");

    const seat = seatSlots(TABLES[0])[0];
    const grab = canvasToScreen(seat.x, seat.y);
    const svg = screen.getByLabelText("Venue floor plan");

    fireEvent.pointerDown(svg, { ...grab, button: 0 });
    fireEvent.pointerMove(window, { clientX: 950, clientY: 100 });
    expect(await screen.findByText(/release to unseat them/i)).toBeInTheDocument();
    fireEvent.pointerUp(window, { clientX: 950, clientY: 100 });

    await waitFor(() => expect(recorded.seatPatches).toHaveLength(1));
    expect(recorded.seatPatches[0]).toMatchObject({
      guest_id: GUEST_1,
      target_table_id: null,
    });
    expect(await screen.findByText("Unassigned Guests (2)")).toBeInTheDocument();

    const undo = screen.getByRole("button", { name: /undo/i });
    expect(undo).toBeEnabled();
    fireEvent.click(undo);

    await waitFor(() => expect(recorded.seatPatches).toHaveLength(2));
    expect(recorded.seatPatches[1]).toMatchObject({
      guest_id: GUEST_1,
      target_table_id: TABLE_A,
      target_seat_index: 0,
    });
  });

  it("drags a table, blocks saving while it overlaps, and persists a legal move", async () => {
    const { recorded } = setup();
    const svg = await screen.findByLabelText("Venue floor plan");
    const save = screen.getByRole("button", { name: /save layout/i });
    expect(save).toBeDisabled();

    // Drop MANDAP-01 on top of GARDEN-02: the client flags it and refuses to save.
    const from = canvasToScreen(TABLES[0].x, TABLES[0].y);
    const onto = canvasToScreen(TABLES[1].x, TABLES[1].y);
    fireEvent.pointerDown(svg, { ...from, button: 0 });
    fireEvent.pointerMove(svg, onto);
    fireEvent.pointerUp(svg, onto);

    expect(
      await screen.findByText(/Tables 'MANDAP-01' and 'GARDEN-02' overlap/i)
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /save layout/i })).toBeDisabled();
    expect(recorded.layoutPuts).toHaveLength(0);

    // Undo returns it to a legal position and saving is allowed again.
    fireEvent.click(screen.getByRole("button", { name: /undo/i }));
    await waitFor(() =>
      expect(screen.queryByText(/overlap on the floor plan/i)).not.toBeInTheDocument()
    );

    const clear = canvasToScreen(300, 150);
    fireEvent.pointerDown(svg, { ...from, button: 0 });
    fireEvent.pointerMove(svg, clear);
    fireEvent.pointerUp(svg, clear);

    const saveBtn = await screen.findByRole("button", { name: /save layout/i });
    await waitFor(() => expect(saveBtn).toBeEnabled());
    fireEvent.click(saveBtn);

    await waitFor(() => expect(recorded.layoutPuts).toHaveLength(1));
    const payload = recorded.layoutPuts[0] as {
      tables: Array<{ table_id: string; x: number; y: number }>;
    };
    const moved = payload.tables.find((t) => t.table_id === TABLE_A)!;
    expect(moved.y).toBeLessThan(300);
    expect(await screen.findByText("Floor plan saved.")).toBeInTheDocument();
  });

  it("rotates and reconfigures the selected table and marks the layout dirty", async () => {
    const { recorded } = setup();
    const svg = await screen.findByLabelText("Venue floor plan");

    const centre = canvasToScreen(TABLES[0].x, TABLES[0].y);
    fireEvent.pointerDown(svg, { ...centre, button: 0 });
    fireEvent.pointerUp(svg, centre);

    fireEvent.click(screen.getByRole("button", { name: /^Table \(1\)$/ }));
    expect(await screen.findByDisplayValue("MANDAP-01")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "+90°" }));
    expect(await screen.findByText(/Rotation \(90°\)/)).toBeInTheDocument();
    expect(screen.getByText("Unsaved layout changes")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Purpose"), { target: { value: "kids" } });
    // Special-purpose tables carry a visible purpose tag on the canvas.
    expect(await screen.findByText("KIDS")).toBeInTheDocument();

    const save = screen.getByRole("button", { name: /save layout/i });
    await waitFor(() => expect(save).toBeEnabled());
    fireEvent.click(save);

    await waitFor(() => expect(recorded.layoutPuts).toHaveLength(1));
    const payload = recorded.layoutPuts[0] as {
      tables: Array<{ table_id: string; rotation_deg: number; purpose: string }>;
    };
    const patched = payload.tables.find((t) => t.table_id === TABLE_A)!;
    expect(patched.rotation_deg).toBe(90);
    expect(patched.purpose).toBe("kids");
  });

  it("adds a table from the canvas and refuses to delete one that still seats guests", async () => {
    const { recorded } = setup();
    const svg = await screen.findByLabelText("Venue floor plan");

    fireEvent.click(screen.getByRole("button", { name: /add table/i }));
    const spot = canvasToScreen(600, 150);
    fireEvent.pointerDown(svg, { ...spot, button: 0 });

    expect(await screen.findByText("Added T-3.")).toBeInTheDocument();
    // Drawn on the canvas and named in the inspector that auto-opens for it.
    expect(await screen.findAllByText("T-3")).not.toHaveLength(0);

    // The new table is empty, so deleting it is offered.
    const remove = await screen.findByRole("button", { name: /Remove T-3 from floor plan/i });
    expect(remove).toBeEnabled();
    fireEvent.click(remove);
    await waitFor(() => expect(recorded.tableDeletes).toHaveLength(1));

    // MANDAP-01 still seats a guest, so its delete button is disabled.
    const centre = canvasToScreen(TABLES[0].x, TABLES[0].y);
    fireEvent.pointerDown(svg, { ...centre, button: 0 });
    fireEvent.pointerUp(svg, centre);
    fireEvent.click(screen.getByRole("button", { name: /^Table \(1\)$/ }));

    expect(
      await screen.findByRole("button", { name: /Remove MANDAP-01 from floor plan/i })
    ).toBeDisabled();
    expect(
      screen.getByText(/1 guest\(s\) are still seated here/i)
    ).toBeInTheDocument();
  });

  it("finds a guest, highlights their seat and lists the whole table", async () => {
    setup();
    await screen.findByText("MANDAP-01");

    fireEvent.change(screen.getByLabelText("Search guests to highlight on the floor plan"), { target: { value: "Bhavna" } });
    const hit = await screen.findByRole("button", { name: /Bhavna Mehta/ });
    expect(within(hit).getByText("GARDEN-02 · chair 2")).toBeInTheDocument();

    fireEvent.click(hit);

    expect(await screen.findByText("Guests at GARDEN-02")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Chair 2 · Bhavna Mehta/ })
    ).toBeInTheDocument();
  });

  it("saves and restores a named venue layout", async () => {
    const { recorded } = setup();
    await screen.findByText("MANDAP-01");

    fireEvent.click(screen.getByRole("button", { name: "Layouts" }));
    fireEvent.change(screen.getByLabelText("Layout name"), { target: { value: "Baraat arrangement" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(recorded.snapshotPosts).toHaveLength(1));
    expect(recorded.snapshotPosts[0]).toEqual({
      name: "Baraat arrangement",
      description: null,
    });
    expect(await screen.findByText("Baraat arrangement")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Restore" }));
    await waitFor(() => expect(recorded.restores).toEqual([SNAPSHOT_ID]));
    expect(await screen.findByText("Venue layout restored.")).toBeInTheDocument();
  });

  it("asks before discarding unsaved floor-plan changes", async () => {
    setup();
    const svg = await screen.findByLabelText("Venue floor plan");

    const from = canvasToScreen(TABLES[0].x, TABLES[0].y);
    const to = canvasToScreen(300, 150);
    fireEvent.pointerDown(svg, { ...from, button: 0 });
    fireEvent.pointerMove(svg, to);
    fireEvent.pointerUp(svg, to);
    expect(await screen.findByText("Unsaved layout changes")).toBeInTheDocument();

    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
    fireEvent.click(screen.getByRole("button", { name: /discard changes/i }));
    expect(confirmSpy).toHaveBeenCalledOnce();
    expect(screen.getByText("Unsaved layout changes")).toBeInTheDocument();

    confirmSpy.mockReturnValue(true);
    fireEvent.click(screen.getByRole("button", { name: /discard changes/i }));
    await waitFor(() =>
      expect(screen.queryByText("Unsaved layout changes")).not.toBeInTheDocument()
    );
    expect(screen.getByText("Reverted to the last saved floor plan.")).toBeInTheDocument();
  });

  it("surfaces a rejected seat change from the backend without losing the plan", async () => {
    const state: ServerState = {
      layout: makeLayout(),
      planDetail: makePlanDetail([
        { guest_id: GUEST_1, table_id: TABLE_A, seat_index: 0 },
        { guest_id: GUEST_2, table_id: TABLE_B, seat_index: 1 },
      ]),
      snapshots: [],
    };
    const recorded: Recorded = {
      layoutPuts: [],
      seatPatches: [],
      tableDeletes: [],
      snapshotPosts: [],
      restores: [],
    };
    installFetch(state, recorded);
    const original = global.fetch as typeof fetch;
    vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/seat")) {
        return jsonResponse(
          {
            detail:
              "Conflict violation: 'Chirag Verma' cannot share table 'MANDAP-01' with 'Aarav Sharma' (Feud).",
          },
          422
        );
      }
      return original(input, init);
    });

    render(
      <FloorPlanTab workspace={makeWorkspace()} onWorkspaceUpdated={vi.fn(async () => {})} />
    );

    const panel = await screen.findByTestId("unassigned-guests-panel");
    const chip = within(panel).getByText("Chirag Verma");
    const seat = seatSlots(TABLES[0])[1];
    const drop = canvasToScreen(seat.x, seat.y);

    fireEvent.pointerDown(chip, { clientX: 950, clientY: 120 });
    fireEvent.pointerMove(window, drop);
    fireEvent.pointerUp(window, drop);

    expect(
      await screen.findByText(/cannot share table 'MANDAP-01' with 'Aarav Sharma'/i)
    ).toBeInTheDocument();
    // The guest stays unassigned because the server refused the move.
    expect(screen.getByText("Unassigned Guests (1)")).toBeInTheDocument();
  });
});
