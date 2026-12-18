import { useMemo, useState } from "react";
import type {
  Guest,
  SeatAssignment,
  TableOccupancy,
  VenueTable,
  VenueZone,
} from "../../types/domain";

interface SeatingTablesGridProps {
  tables: VenueTable[];
  zones: VenueZone[];
  guests: Guest[];
  assignments: SeatAssignment[];
  tableOccupancies: TableOccupancy[];
  onInspectGuest: (guestId: string) => void;
  onRequestMoveGuest: (guest: Guest, assignment: SeatAssignment) => void;
  onToggleLock: (guestId: string, nextLocked: boolean) => Promise<void>;
}

type OccupancyFilter = "all" | "full" | "partial" | "empty";

export function SeatingTablesGrid({
  tables,
  zones,
  guests,
  assignments,
  tableOccupancies,
  onInspectGuest,
  onRequestMoveGuest,
  onToggleLock,
}: SeatingTablesGridProps) {
  const [zoneFilter, setZoneFilter] = useState("");
  const [accessibleOnly, setAccessibleOnly] = useState(false);
  const [occupancyFilter, setOccupancyFilter] = useState<OccupancyFilter>("all");
  const [minAvailableSeats, setMinAvailableSeats] = useState(0);
  const [expandedTables, setExpandedTables] = useState<Record<string, boolean>>({});
  const [lockingGuestId, setLockingGuestId] = useState<string | null>(null);

  const zoneMap = useMemo(() => new Map(zones.map((z) => [z.zone_id, z.name])), [zones]);
  const guestMap = useMemo(() => new Map(guests.map((g) => [g.guest_id, g])), [guests]);
  const occMap = useMemo(
    () => new Map(tableOccupancies.map((o) => [o.table_id, o])),
    [tableOccupancies]
  );

  const assignmentsByTable = useMemo(() => {
    const map = new Map<string, SeatAssignment[]>();
    for (const a of assignments) {
      const list = map.get(a.table_id) ?? [];
      list.push(a);
      map.set(a.table_id, list);
    }
    for (const list of map.values()) {
      list.sort((a, b) => a.seat_index - b.seat_index);
    }
    return map;
  }, [assignments]);

  const filteredTables = useMemo(() => {
    return [...tables]
      .sort((a, b) => a.label.localeCompare(b.label))
      .filter((t) => {
        const occ = occMap.get(t.table_id);
        const assignedCount = occ?.assigned_count ?? (assignmentsByTable.get(t.table_id)?.length ?? 0);
        const available = t.capacity - assignedCount;

        if (zoneFilter && t.zone_id !== zoneFilter) return false;
        if (accessibleOnly && !t.is_wheelchair_accessible) return false;
        if (occupancyFilter === "full" && available > 0) return false;
        if (occupancyFilter === "partial" && (assignedCount === 0 || available === 0)) {
          return false;
        }
        if (occupancyFilter === "empty" && assignedCount !== 0) return false;
        if (available < minAvailableSeats) return false;
        return true;
      });
  }, [
    tables,
    occMap,
    assignmentsByTable,
    zoneFilter,
    accessibleOnly,
    occupancyFilter,
    minAvailableSeats,
  ]);

  const toggleExpand = (tableId: string) => {
    setExpandedTables((prev) => ({ ...prev, [tableId]: !prev[tableId] }));
  };

  const handleLockClick = async (guestId: string, nextLocked: boolean) => {
    setLockingGuestId(guestId);
    try {
      await onToggleLock(guestId, nextLocked);
    } finally {
      setLockingGuestId(null);
    }
  };

  return (
    <section aria-label="Seating table assignments" className="space-y-4">
      <div className="rounded-xl border border-[#E7DDD0] bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-semibold text-[#2B1D1B]">
              Table Occupancy &amp; Guest Assignments
            </h3>
            <p className="text-xs text-[#6B544F]">
              Expand any table to inspect seated guests, toggle seat locks, or move guests between tables.
            </p>
          </div>
          <span className="text-xs text-[#6B544F]">
            Showing {filteredTables.length} of {tables.length} tables
          </span>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <select
            aria-label="Filter seating tables by zone"
            value={zoneFilter}
            onChange={(e) => setZoneFilter(e.target.value)}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          >
            <option value="">All zones</option>
            {zones.map((z) => (
              <option key={z.zone_id} value={z.zone_id}>
                {z.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by occupancy status"
            value={occupancyFilter}
            onChange={(e) => setOccupancyFilter(e.target.value as OccupancyFilter)}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          >
            <option value="all">All occupancy states</option>
            <option value="full">Full tables only</option>
            <option value="partial">Partially occupied</option>
            <option value="empty">Empty tables only</option>
          </select>

          <select
            aria-label="Filter by minimum available seats"
            value={minAvailableSeats}
            onChange={(e) => setMinAvailableSeats(Number(e.target.value))}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          >
            <option value={0}>Any available capacity</option>
            <option value={1}>At least 1 open seat</option>
            <option value={2}>At least 2 open seats</option>
            <option value={4}>At least 4 open seats</option>
          </select>

          <label className="flex items-center gap-2 rounded-lg border border-[#E7DDD0] bg-[#FAF7F2]/60 px-3 py-2 text-xs font-medium text-[#4B3834]">
            <input
              type="checkbox"
              checked={accessibleOnly}
              onChange={(e) => setAccessibleOnly(e.target.checked)}
              className="h-3.5 w-3.5 accent-[#6D1D3A]"
            />
            Wheelchair accessible only
          </label>
        </div>
      </div>

      {filteredTables.length === 0 ? (
        <div className="rounded-xl border border-[#E7DDD0] bg-white p-10 text-center text-sm text-[#7A635E]">
          No tables match the selected seating filters.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {filteredTables.map((table) => {
            const tableAssigns = assignmentsByTable.get(table.table_id) ?? [];
            const occ = occMap.get(table.table_id);
            const assignedCount = occ?.assigned_count ?? tableAssigns.length;
            const utilPct =
              occ?.utilization_pct ??
              Math.round((assignedCount / table.capacity) * 100);
            const openSeats = table.capacity - assignedCount;
            const isFull = openSeats <= 0;
            const isExpanded = Boolean(expandedTables[table.table_id]);

            return (
              <article
                key={table.table_id}
                className="rounded-xl border border-[#E7DDD0] bg-white p-4 shadow-sm"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 className="text-base font-semibold text-[#2B1D1B]">
                        {table.label}
                      </h4>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                          isFull
                            ? "border-rose-200 bg-rose-50 text-rose-700"
                            : "border-emerald-200 bg-emerald-50 text-emerald-700"
                        }`}
                      >
                        {isFull ? "Full" : `${openSeats} open`}
                      </span>
                      {table.is_wheelchair_accessible && (
                        <span className="rounded border border-[#D8B4C2] bg-[#F8EFF2] px-2 py-0.5 text-[11px] font-medium text-[#6D1D3A]">
                          Wheelchair OK
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-[#6B544F]">
                      {table.zone_id
                        ? zoneMap.get(table.zone_id) ?? table.zone_id
                        : "Unassigned zone"}
                    </p>
                  </div>

                  <div className="text-right">
                    <p className="text-sm font-semibold text-[#2B1D1B]">
                      {assignedCount} / {table.capacity}
                    </p>
                    <p className="text-[11px] text-[#7A635E]">
                      {utilPct.toFixed(0)}% occupied
                    </p>
                  </div>
                </div>

                <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-[#EFE7DC]">
                  <div
                    className={`h-full ${
                      isFull ? "bg-[#6D1D3A]" : "bg-[#B4843D]"
                    }`}
                    style={{ width: `${Math.min(100, utilPct)}%` }}
                  />
                </div>

                <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                  <p className="truncate text-xs text-[#5A4540]">
                    {tableAssigns.length === 0
                      ? "No guests assigned"
                      : tableAssigns
                          .slice(0, 3)
                          .map((a) => guestMap.get(a.guest_id)?.name ?? a.guest_id)
                          .join(", ") +
                        (tableAssigns.length > 3
                          ? ` +${tableAssigns.length - 3} more`
                          : "")}
                  </p>
                  <button
                    type="button"
                    onClick={() => toggleExpand(table.table_id)}
                    className="rounded-md border border-[#DDD0C0] px-2.5 py-1 text-xs font-medium text-[#4B3834] hover:bg-[#FAF7F2]"
                  >
                    {isExpanded ? "Hide Guests" : `Inspect (${tableAssigns.length})`}
                  </button>
                </div>

                {isExpanded && (
                  <div className="mt-3 space-y-2 border-t border-[#F3ECE2] pt-3">
                    {tableAssigns.length === 0 ? (
                      <p className="text-xs text-[#7A635E]">
                        No guests assigned to this table.
                      </p>
                    ) : (
                      tableAssigns.map((a) => {
                        const g = guestMap.get(a.guest_id);
                        return (
                          <div
                            key={a.guest_id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#F3ECE2] bg-[#FAF7F2]/60 px-3 py-2 text-xs"
                          >
                            <div>
                              <button
                                type="button"
                                onClick={() => onInspectGuest(a.guest_id)}
                                className="font-semibold text-[#2B1D1B] hover:text-[#6D1D3A] hover:underline"
                              >
                                {g?.name ?? a.guest_id}
                              </button>
                              <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-[#6B544F]">
                                <span>{g?.group_id ?? "Unknown group"}</span>
                                <span
                                  className={`rounded px-1.5 py-0.5 font-medium ${
                                    a.is_manual
                                      ? "bg-amber-100 text-amber-900"
                                      : "bg-stone-200/70 text-stone-700"
                                  }`}
                                >
                                  {a.is_manual ? "Manual" : "Optimizer"}
                                </span>
                                {a.is_locked && (
                                  <span className="rounded bg-[#F8EFF2] px-1.5 py-0.5 font-medium text-[#6D1D3A]">
                                    Locked
                                  </span>
                                )}
                                {g?.needs_wheelchair && (
                                  <span className="text-[#6D1D3A]">· Wheelchair</span>
                                )}
                              </div>
                            </div>

                            <div className="flex items-center gap-1.5">
                              <button
                                type="button"
                                disabled={lockingGuestId === a.guest_id}
                                onClick={() =>
                                  void handleLockClick(a.guest_id, !a.is_locked)
                                }
                                className="rounded border border-[#DDD0C0] bg-white px-2 py-1 text-[11px] font-medium text-[#3D2B27] hover:bg-[#FAF7F2]"
                              >
                                {a.is_locked ? "Unlock" : "Lock"}
                              </button>
                              <button
                                type="button"
                                disabled={a.is_locked || !g}
                                title={
                                  a.is_locked
                                    ? "Unlock guest before moving"
                                    : "Move guest to another table"
                                }
                                onClick={() => g && onRequestMoveGuest(g, a)}
                                className="rounded border border-[#6D1D3A]/30 bg-white px-2 py-1 text-[11px] font-medium text-[#6D1D3A] hover:bg-[#F8EFF2] disabled:cursor-not-allowed disabled:opacity-40"
                              >
                                Move
                              </button>
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
