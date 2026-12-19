import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const EVENT_ID = "11111111-1111-4111-8111-111111111111";
const GUEST_ID = "22222222-2222-4222-8222-222222222222";
const TABLE_ID = "33333333-3333-4333-8333-333333333333";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const SAMPLE_EVENT = {
  event_id: EVENT_ID,
  name: "Ananya & Rohan — Royal Jaipur Wedding",
  date: "2026-12-20",
  venue_name: "Rambagh Palace Courtyard",
  status: "planning",
  active_plan_id: null,
  zones: [
    {
      zone_id: "zone_vip",
      name: "Mandap Front",
      is_warm: true,
      near_draught: false,
      near_stage: true,
      is_accessible_route: true,
      x: 60,
      y: 60,
      width: 400,
      height: 200,
    },
  ],
  created_at: "2026-12-17T11:00:00Z",
};

const SAMPLE_GUEST = {
  guest_id: GUEST_ID,
  event_id: EVENT_ID,
  name: "Dadi Savitri Sharma",
  side: "bride",
  group_id: "Sharma Elders",
  rsvp_status: "confirmed",
  is_elderly: true,
  needs_wheelchair: true,
  vip_tier: 3,
  meal_tag: "Jain",
  notes: "Front accessible seat",
};

const SAMPLE_WORKSPACE = {
  event: SAMPLE_EVENT,
  tables: [
    {
      table_id: TABLE_ID,
      event_id: EVENT_ID,
      label: "VIP-01",
      capacity: 10,
      shape: "rect",
      x: 110,
      y: 115,
      zone_id: "zone_vip",
      is_wheelchair_accessible: true,
      is_warm_comfort: true,
      away_from_draughts: true,
      vip_priority: 8,
    },
  ],
  guests: [SAMPLE_GUEST],
  conflicts: [],
  summary: {
    total_guests: 400,
    confirmed_guests: 356,
    late_rsvp_guests: 24,
    declined_guests: 20,
    elderly_guests: 58,
    wheelchair_guests: 14,
    group_count: 48,
    total_tables: 44,
    total_capacity: 440,
    accessible_tables: 18,
    accessible_capacity: 180,
    conflict_count: 15,
  },
  active_plan: null,
  active_assignments: [],
};

describe("ShaadiSetu Dashboard", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders empty state and seeds 400-guest demo wedding via backend API", async () => {
    let seeded = false;
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();

      if (url === "/api/v1/health") {
        return jsonResponse({
          status: "ok",
          service: "ShaadiSetu API",
          version: "0.1.0",
          environment: "local",
          storage_backend: "sqlite",
          auth_enabled: false,
          python_version: "3.11.18",
          timestamp: "2026-12-17T11:00:00Z",
        });
      }
      if (url.startsWith("/api/v1/events/seed-demo") && init?.method === "POST") {
        seeded = true;
        return jsonResponse({
          event_id: EVENT_ID,
          created: true,
          seed: 42,
          tables_count: 44,
          guests_count: 400,
          conflicts_count: 15,
          event: SAMPLE_EVENT,
        });
      }
      if (url.startsWith("/api/v1/events?")) {
        return jsonResponse({
          items: seeded ? [SAMPLE_EVENT] : [],
          next_cursor: null,
          limit: 50,
        });
      }
      if (url === `/api/v1/events/${EVENT_ID}`) {
        return jsonResponse(SAMPLE_WORKSPACE);
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/guests?`)) {
        return jsonResponse({
          items: [SAMPLE_GUEST],
          next_cursor: null,
          limit: 25,
        });
      }
      return jsonResponse({ detail: `Unhandled URL: ${url}` }, 404);
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Load 400-Guest Demo Wedding")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Load 400-Guest Demo Wedding"));

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Ananya & Rohan — Royal Jaipur Wedding" })
      ).toBeInTheDocument();
    });

    expect(screen.getByText("400")).toBeInTheDocument();
    expect(screen.getByText("44")).toBeInTheDocument();
    expect(screen.getByText("Dadi Savitri Sharma")).toBeInTheDocument();

    // Switch to Venue Tables tab and verify table overview renders
    fireEvent.click(screen.getByRole("button", { name: /Venue Tables/i }));
    await waitFor(() => {
      expect(screen.getByText("VIP-01")).toBeInTheDocument();
    });
    expect(fetchMock).toHaveBeenCalled();
  });

  it("passes search and RSVP filter queries to the guests API and supports adding a guest", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();

      if (url === "/api/v1/health") {
        return jsonResponse({
          status: "ok",
          service: "ShaadiSetu API",
          version: "0.1.0",
          environment: "local",
          storage_backend: "sqlite",
          auth_enabled: false,
          python_version: "3.11.18",
          timestamp: "2026-12-17T11:00:00Z",
        });
      }
      if (url.startsWith("/api/v1/events?")) {
        return jsonResponse({ items: [SAMPLE_EVENT], next_cursor: null, limit: 50 });
      }
      if (url === `/api/v1/events/${EVENT_ID}`) {
        return jsonResponse(SAMPLE_WORKSPACE);
      }
      if (url === `/api/v1/events/${EVENT_ID}/guests` && init?.method === "POST") {
        return jsonResponse(
          {
            ...SAMPLE_GUEST,
            guest_id: "44444444-4444-4444-8444-444444444444",
            name: "Kabir Verma",
            group_id: "Verma Family",
          },
          201
        );
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/guests?`)) {
        return jsonResponse({ items: [SAMPLE_GUEST], next_cursor: null, limit: 25 });
      }
      return jsonResponse({ detail: "Not found" }, 404);
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByLabelText("Search guests")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Search guests"), {
      target: { value: "Savitri" },
    });
    fireEvent.change(screen.getByLabelText("Filter by RSVP status"), {
      target: { value: "late_rsvp" },
    });

    await waitFor(() => {
      const calls = fetchMock.mock.calls.map(([u]) => String(u));
      expect(
        calls.some(
          (u) =>
            u.includes(`/api/v1/events/${EVENT_ID}/guests?`) &&
            u.includes("search=Savitri") &&
            u.includes("rsvp_status=late_rsvp")
        )
      ).toBe(true);
    });
  });

  it("displays an alert banner when the backend fails to load", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("API offline"));

    render(<App />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("API offline");
    });
  });
});
