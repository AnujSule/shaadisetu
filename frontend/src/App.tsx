import { useCallback, useEffect, useMemo, useState } from "react";
import {
  createConflict,
  createEvent,
  createGuest,
  deleteConflict,
  deleteGuest,
  getEventWorkspace,
  getHealth,
  listEvents,
  putTables,
  seedDemoWedding,
  updateEvent,
  updateGuest,
  updateTable,
} from "./api/client";
import { FloorPlanTab } from "./components/canvas/FloorPlanTab";
import { ConflictsPanel } from "./components/ConflictsPanel";
import { EventModal } from "./components/EventModal";
import { GuestModal } from "./components/GuestModal";
import { GuestsPanel } from "./components/GuestsPanel";
import { OverviewCards } from "./components/OverviewCards";
import { SeatingPlanTab } from "./components/seating/SeatingPlanTab";
import { VenueTablesPanel } from "./components/VenueTablesPanel";
import type {
  ConflictCreateInput,
  Event,
  EventCreateInput,
  EventUpdateInput,
  EventWorkspace,
  Guest,
  GuestCreateInput,
  HealthResponse,
  TableUpsertInput,
} from "./types/domain";

type WorkspaceTab = "guests" | "tables" | "conflicts" | "seating" | "floorplan";

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [events, setEvents] = useState<Event[]>([]);
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);
  const [workspace, setWorkspace] = useState<EventWorkspace | null>(null);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("guests");

  const [loading, setLoading] = useState(true);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [guestRefreshToken, setGuestRefreshToken] = useState(0);

  const [eventModalMode, setEventModalMode] = useState<"create" | "edit" | null>(null);
  const [guestModalState, setGuestModalState] = useState<{
    mode: "create" | "edit";
    guest: Guest | null;
  } | null>(null);

  const loadWorkspace = useCallback(async (eventId: string) => {
    const ws = await getEventWorkspace(eventId);
    setWorkspace(ws);
    setSelectedEventId(eventId);
  }, []);

  const bootstrap = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [healthData, eventsPage] = await Promise.all([getHealth(), listEvents(50)]);
      setHealth(healthData);
      setEvents(eventsPage.items);
      if (eventsPage.items.length > 0) {
        const targetId = eventsPage.items[0].event_id;
        await loadWorkspace(targetId);
      } else {
        setWorkspace(null);
        setSelectedEventId(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect to ShaadiSetu API");
    } finally {
      setLoading(false);
    }
  }, [loadWorkspace]);

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  const refreshActiveWorkspace = useCallback(async () => {
    if (!selectedEventId) return;
    const [eventsPage, ws] = await Promise.all([
      listEvents(50),
      getEventWorkspace(selectedEventId),
    ]);
    setEvents(eventsPage.items);
    setWorkspace(ws);
    setGuestRefreshToken((n) => n + 1);
  }, [selectedEventId]);

  const handleSeedDemo = async () => {
    setSeeding(true);
    setError(null);
    try {
      const seeded = await seedDemoWedding(42);
      const eventsPage = await listEvents(50);
      setEvents(eventsPage.items);
      await loadWorkspace(seeded.event_id);
      setGuestRefreshToken((n) => n + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to seed demo wedding");
    } finally {
      setSeeding(false);
    }
  };

  const handleCreateEvent = async (payload: EventCreateInput) => {
    const created = await createEvent(payload);
    const eventsPage = await listEvents(50);
    setEvents(eventsPage.items);
    await loadWorkspace(created.event_id);
  };

  const handleEditEvent = async (eventId: string, payload: EventUpdateInput) => {
    await updateEvent(eventId, payload);
    await refreshActiveWorkspace();
  };

  const handleSaveGuest = async (payload: GuestCreateInput, guestId?: string) => {
    if (!selectedEventId) return;
    if (guestId) {
      await updateGuest(selectedEventId, guestId, payload);
    } else {
      await createGuest(selectedEventId, payload);
    }
    await refreshActiveWorkspace();
  };

  const handleDeleteGuest = async (guest: Guest) => {
    if (!selectedEventId) return;
    await deleteGuest(selectedEventId, guest.guest_id);
    await refreshActiveWorkspace();
  };

  const handleAddTable = async (payload: TableUpsertInput) => {
    if (!selectedEventId) return;
    await putTables(selectedEventId, [payload], false);
    await refreshActiveWorkspace();
  };

  const handleUpdateTable = async (
    tableId: string,
    payload: Partial<TableUpsertInput>
  ) => {
    if (!selectedEventId) return;
    await updateTable(selectedEventId, tableId, payload);
    await refreshActiveWorkspace();
  };

  const handleAddConflict = async (payload: ConflictCreateInput) => {
    if (!selectedEventId) return;
    await createConflict(selectedEventId, payload);
    await refreshActiveWorkspace();
  };

  const handleDeleteConflict = async (conflictId: string) => {
    if (!selectedEventId) return;
    await deleteConflict(selectedEventId, conflictId);
    await refreshActiveWorkspace();
  };

  const uniqueGroups = useMemo(() => {
    if (!workspace) return [];
    return Array.from(new Set(workspace.guests.map((g) => g.group_id))).sort((a, b) =>
      a.localeCompare(b)
    );
  }, [workspace]);

  return (
    <div className="min-h-screen bg-[#FAF7F2] text-[#2B1D1B]">
      <header className="border-b border-[#E7DDD0] bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#6D1D3A] text-sm font-bold tracking-wider text-white">
              SS
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-xl font-bold tracking-tight text-[#2B1D1B]">
                  ShaadiSetu
                </h1>
                {health && (
                  <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-800">
                    API {health.status} · {health.storage_backend}
                  </span>
                )}
              </div>
              <p className="text-xs text-[#6B544F]">
                Wedding Seating &amp; Guest Management Workspace
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {events.length > 0 && (
              <select
                aria-label="Select wedding event"
                value={selectedEventId ?? ""}
                onChange={(e) => void loadWorkspace(e.target.value)}
                className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3 py-2 text-sm font-medium text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              >
                {events.map((ev) => (
                  <option key={ev.event_id} value={ev.event_id}>
                    {ev.name} ({ev.date})
                  </option>
                ))}
              </select>
            )}

            <button
              type="button"
              onClick={() => setEventModalMode("create")}
              className="rounded-lg border border-[#DDD0C0] bg-white px-3.5 py-2 text-sm font-medium text-[#3D2B27] hover:bg-[#FAF7F2]"
            >
              + New Wedding
            </button>

            <button
              type="button"
              disabled={seeding}
              onClick={() => void handleSeedDemo()}
              className="rounded-lg bg-[#6D1D3A] px-4 py-2 text-sm font-medium text-white hover:bg-[#56142C] disabled:opacity-60"
            >
              {seeding ? "Seeding 400 Guests..." : "Load 400-Guest Demo"}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-6 py-8">
        {error && (
          <div
            role="alert"
            className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
          >
            {error}
          </div>
        )}

        {loading && !workspace && (
          <div className="rounded-2xl border border-[#E7DDD0] bg-white p-12 text-center text-sm text-[#6B544F] shadow-sm">
            Loading ShaadiSetu workspace...
          </div>
        )}

        {!loading && !workspace && (
          <section className="rounded-2xl border border-[#E7DDD0] bg-white p-10 text-center shadow-sm">
            <p className="text-xs font-semibold uppercase tracking-widest text-[#B4843D]">
              Welcome to ShaadiSetu
            </p>
            <h2 className="mt-2 text-2xl font-semibold text-[#2B1D1B]">
              Start planning your wedding seating layout
            </h2>
            <p className="mx-auto mt-2 max-w-xl text-sm text-[#6B544F]">
              Create a new wedding event to add guests and venue tables, or load the deterministic 400-guest, 44-table Jaipur wedding dataset in one click.
            </p>
            <div className="mt-6 flex flex-wrap justify-center gap-3">
              <button
                type="button"
                onClick={() => setEventModalMode("create")}
                className="rounded-lg border border-[#DDD0C0] bg-white px-5 py-2.5 text-sm font-medium text-[#3D2B27] hover:bg-[#FAF7F2]"
              >
                Create Wedding Event
              </button>
              <button
                type="button"
                disabled={seeding}
                onClick={() => void handleSeedDemo()}
                className="rounded-lg bg-[#6D1D3A] px-5 py-2.5 text-sm font-medium text-white hover:bg-[#56142C] disabled:opacity-60"
              >
                {seeding ? "Seeding..." : "Load 400-Guest Demo Wedding"}
              </button>
            </div>
          </section>
        )}

        {workspace && (
          <>
            <section className="rounded-2xl border border-[#E7DDD0] bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="rounded-full border border-[#E5D3B3] bg-[#FBF6EC] px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wide text-[#8C6223]">
                      {workspace.event.status}
                    </span>
                    <span className="text-xs text-[#7A635E]">
                      {workspace.event.date}
                    </span>
                  </div>
                  <h2 className="mt-2 text-2xl font-bold tracking-tight text-[#2B1D1B]">
                    {workspace.event.name}
                  </h2>
                  <p className="mt-1 text-sm text-[#6B544F]">
                    Venue: <span className="font-medium text-[#3D2B27]">{workspace.event.venue_name}</span>
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => setEventModalMode("edit")}
                  className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3.5 py-2 text-sm font-medium text-[#3D2B27] hover:bg-[#F1E8DC]"
                >
                  Edit Wedding
                </button>
              </div>
            </section>

            <OverviewCards summary={workspace.summary} />

            <div className="border-b border-[#E7DDD0]">
              <nav aria-label="Workspace sections" className="flex gap-6">
                <button
                  type="button"
                  onClick={() => setActiveTab("guests")}
                  className={`border-b-2 pb-3 text-sm font-semibold transition-colors ${
                    activeTab === "guests"
                      ? "border-[#6D1D3A] text-[#6D1D3A]"
                      : "border-transparent text-[#6B544F] hover:text-[#2B1D1B]"
                  }`}
                >
                  Guests ({workspace.summary.total_guests})
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab("tables")}
                  className={`border-b-2 pb-3 text-sm font-semibold transition-colors ${
                    activeTab === "tables"
                      ? "border-[#6D1D3A] text-[#6D1D3A]"
                      : "border-transparent text-[#6B544F] hover:text-[#2B1D1B]"
                  }`}
                >
                  Venue Tables ({workspace.summary.total_tables})
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab("conflicts")}
                  className={`border-b-2 pb-3 text-sm font-semibold transition-colors ${
                    activeTab === "conflicts"
                      ? "border-[#6D1D3A] text-[#6D1D3A]"
                      : "border-transparent text-[#6B544F] hover:text-[#2B1D1B]"
                  }`}
                >
                  Conflicts ({workspace.summary.conflict_count})
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab("seating")}
                  className={`border-b-2 pb-3 text-sm font-semibold transition-colors ${
                    activeTab === "seating"
                      ? "border-[#6D1D3A] text-[#6D1D3A]"
                      : "border-transparent text-[#6B544F] hover:text-[#2B1D1B]"
                  }`}
                >
                  Seating Plan
                  {workspace.event.active_plan_id ? " · Active" : ""}
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab("floorplan")}
                  className={`border-b-2 pb-3 text-sm font-semibold transition-colors ${
                    activeTab === "floorplan"
                      ? "border-[#6D1D3A] text-[#6D1D3A]"
                      : "border-transparent text-[#6B544F] hover:text-[#2B1D1B]"
                  }`}
                >
                  Floor Plan
                </button>
              </nav>
            </div>

            {activeTab === "guests" && (
              <GuestsPanel
                eventId={workspace.event.event_id}
                refreshToken={guestRefreshToken}
                groups={uniqueGroups}
                onAddGuest={() => setGuestModalState({ mode: "create", guest: null })}
                onEditGuest={(guest) => setGuestModalState({ mode: "edit", guest })}
                onDeleteGuest={handleDeleteGuest}
              />
            )}

            {activeTab === "tables" && (
              <VenueTablesPanel
                tables={workspace.tables}
                zones={workspace.event.zones}
                onAddTable={handleAddTable}
                onUpdateTable={handleUpdateTable}
              />
            )}

            {activeTab === "conflicts" && (
              <ConflictsPanel
                guests={workspace.guests}
                conflicts={workspace.conflicts}
                onAddConflict={handleAddConflict}
                onDeleteConflict={handleDeleteConflict}
              />
            )}

            {activeTab === "seating" && (
              <SeatingPlanTab
                workspace={workspace}
                onWorkspaceUpdated={refreshActiveWorkspace}
              />
            )}

            {activeTab === "floorplan" && (
              <FloorPlanTab
                key={workspace.event.event_id}
                workspace={workspace}
                onWorkspaceUpdated={refreshActiveWorkspace}
              />
            )}
          </>
        )}
      </main>

      {eventModalMode && (
        <EventModal
          mode={eventModalMode}
          initialEvent={eventModalMode === "edit" ? workspace?.event : null}
          onClose={() => setEventModalMode(null)}
          onSaveCreate={handleCreateEvent}
          onSaveEdit={handleEditEvent}
        />
      )}

      {guestModalState && (
        <GuestModal
          mode={guestModalState.mode}
          initialGuest={guestModalState.guest}
          existingGroups={uniqueGroups}
          onClose={() => setGuestModalState(null)}
          onSave={handleSaveGuest}
        />
      )}
    </div>
  );
}

export default App;
