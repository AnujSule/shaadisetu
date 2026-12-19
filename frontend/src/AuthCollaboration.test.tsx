import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const EVENT_ID = "11111111-1111-4111-8111-111111111111";
const OWNER_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const VIEWER_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const OWNER_USER = {
  user_id: OWNER_ID,
  email: "priya@example.com",
  display_name: "Priya Sharma",
  is_active: true,
  created_at: "2026-12-19T12:00:00Z",
  updated_at: "2026-12-19T12:00:00Z",
};

const SAMPLE_EVENT = {
  event_id: EVENT_ID,
  name: "Royal Jaipur Wedding",
  date: "2026-12-20",
  venue_name: "Rambagh Palace",
  status: "planning",
  owner_user_id: OWNER_ID,
  active_plan_id: null,
  zones: [],
  fixtures: [],
  venue_width: 1200,
  venue_height: 820,
  grid_size: 10,
  version: 1,
  created_at: "2026-12-19T12:00:00Z",
};

const SAMPLE_WORKSPACE = {
  event: SAMPLE_EVENT,
  tables: [],
  guests: [],
  conflicts: [],
  summary: {
    total_guests: 0,
    confirmed_guests: 0,
    late_rsvp_guests: 0,
    declined_guests: 0,
    elderly_guests: 0,
    wheelchair_guests: 0,
    group_count: 0,
    total_tables: 0,
    total_capacity: 0,
    accessible_tables: 0,
    accessible_capacity: 0,
    conflict_count: 0,
  },
  active_plan: null,
  active_assignments: [],
  my_role: "owner",
};

describe("Phase 6 Auth & Collaboration UI", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("shows login/register screen on 401 and opens Team & Audit after sign-in", async () => {
    let signedIn = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/v1/health") {
        return jsonResponse({
          status: "ok",
          service: "ShaadiSetu API",
          version: "0.1.0",
          environment: "local",
          storage_backend: "sqlite",
          auth_enabled: true,
          python_version: "3.11.18",
          timestamp: "2026-12-19T12:00:00Z",
        });
      }
      if (url === "/api/v1/auth/me") {
        if (!signedIn) return jsonResponse({ detail: "Authentication required." }, 401);
        return jsonResponse({
          user: OWNER_USER,
          auth_enabled: true,
          pending_invitations: [],
        });
      }
      if (url === "/api/v1/auth/login" && init?.method === "POST") {
        signedIn = true;
        return jsonResponse({
          user: OWNER_USER,
          token: "opaque-token",
          expires_at: "2026-12-26T12:00:00Z",
        });
      }
      if (url.startsWith("/api/v1/events?")) {
        return jsonResponse({
          items: [SAMPLE_EVENT],
          event_roles: { [EVENT_ID]: "owner" },
          next_cursor: null,
          limit: 50,
        });
      }
      if (url === `/api/v1/events/${EVENT_ID}`) {
        return jsonResponse(SAMPLE_WORKSPACE);
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/guests?`)) {
        return jsonResponse({ items: [], next_cursor: null, limit: 25 });
      }
      if (url === `/api/v1/events/${EVENT_ID}/members`) {
        return jsonResponse({
          items: [
            {
              event_id: EVENT_ID,
              user_id: OWNER_ID,
              role: "owner",
              email: "priya@example.com",
              display_name: "Priya Sharma",
              invited_by_user_id: null,
              joined_at: "2026-12-19T12:00:00Z",
            },
          ],
        });
      }
      if (url === `/api/v1/events/${EVENT_ID}/invitations` && !init?.method) {
        return jsonResponse({ items: [] });
      }
      if (url === `/api/v1/events/${EVENT_ID}/invitations` && init?.method === "POST") {
        return jsonResponse(
          {
            invitation: {
              invitation_id: "33333333-3333-4333-8333-333333333333",
              event_id: EVENT_ID,
              event_name: SAMPLE_EVENT.name,
              email: "planner@example.com",
              role: "planner",
              invited_by_user_id: OWNER_ID,
              invited_by_name: "Priya Sharma",
              status: "pending",
              expires_at: "2026-12-22T12:00:00Z",
              created_at: "2026-12-19T12:00:00Z",
              accepted_by_user_id: null,
              accepted_at: null,
            },
            invite_token: "one-time-invite-secret-token",
          },
          201
        );
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/audit-logs?`)) {
        return jsonResponse({
          items: [
            {
              audit_id: "44444444-4444-4444-8444-444444444444",
              event_id: EVENT_ID,
              entity_type: "event",
              entity_id: EVENT_ID,
              action: "event.created",
              actor: "Priya Sharma (priya@example.com)",
              actor_user_id: OWNER_ID,
              summary: "Created wedding event 'Royal Jaipur Wedding'",
              details: {},
              created_at: "2026-12-19T12:00:00Z",
            },
          ],
          next_cursor: null,
          limit: 25,
        });
      }
      return jsonResponse({ detail: `Unhandled ${url}` }, 404);
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByLabelText("Email Address")).toBeInTheDocument();
      expect(screen.getAllByRole("button", { name: "Sign In" }).length).toBeGreaterThanOrEqual(1);
    });

    fireEvent.change(screen.getByLabelText("Email Address"), {
      target: { value: "priya@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "StrongPass123!" },
    });
    fireEvent.submit(screen.getByLabelText("Email Address").closest("form")!);

    await waitFor(() => {
      expect(screen.getByText("Priya Sharma")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Team & Audit" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Team & Audit" }));

    await waitFor(() => {
      expect(screen.getByText("Collaborators (1)")).toBeInTheDocument();
      expect(screen.getByText("Created wedding event 'Royal Jaipur Wedding'")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("Collaborator email"), {
      target: { value: "planner@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Invite" }));

    await waitFor(() => {
      expect(screen.getByText("one-time-invite-secret-token")).toBeInTheDocument();
    });
  });

  it("displays read-only viewer notice and hides Edit Wedding and invite form", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url === "/api/v1/health") {
        return jsonResponse({
          status: "ok",
          service: "ShaadiSetu API",
          version: "0.1.0",
          environment: "local",
          storage_backend: "sqlite",
          auth_enabled: true,
          python_version: "3.11.18",
          timestamp: "2026-12-19T12:00:00Z",
        });
      }
      if (url === "/api/v1/auth/me") {
        return jsonResponse({
          user: { ...OWNER_USER, user_id: VIEWER_ID, email: "viewer@example.com", display_name: "Karan Viewer" },
          auth_enabled: true,
          pending_invitations: [],
        });
      }
      if (url.startsWith("/api/v1/events?")) {
        return jsonResponse({
          items: [SAMPLE_EVENT],
          event_roles: { [EVENT_ID]: "viewer" },
          next_cursor: null,
          limit: 50,
        });
      }
      if (url === `/api/v1/events/${EVENT_ID}`) {
        return jsonResponse({ ...SAMPLE_WORKSPACE, my_role: "viewer" });
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/guests?`)) {
        return jsonResponse({ items: [], next_cursor: null, limit: 25 });
      }
      if (url === `/api/v1/events/${EVENT_ID}/members`) {
        return jsonResponse({ items: [] });
      }
      if (url.startsWith(`/api/v1/events/${EVENT_ID}/audit-logs?`)) {
        return jsonResponse({ items: [], next_cursor: null, limit: 25 });
      }
      return jsonResponse({ detail: "Not found" }, 404);
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/Read-only viewer access/i)).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: "Edit Wedding" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Team & Audit" }));
    await waitFor(() => {
      expect(screen.getByText("Permissions")).toBeInTheDocument();
    });
    expect(screen.queryByLabelText("Collaborator email")).not.toBeInTheDocument();
  });
});
