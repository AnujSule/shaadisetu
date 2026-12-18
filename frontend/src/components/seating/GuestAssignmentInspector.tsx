import { useMemo, useState } from "react";
import type { Guest, SeatAssignment, VenueTable } from "../../types/domain";

interface GuestAssignmentInspectorProps {
  guests: Guest[];
  tables: VenueTable[];
  assignments: SeatAssignment[];
  selectedGuestId: string | null;
  onSelectGuest: (guestId: string) => void;
  onRequestMoveGuest: (guest: Guest, assignment: SeatAssignment) => void;
  onToggleLock: (guestId: string, nextLocked: boolean) => Promise<void>;
}

export function GuestAssignmentInspector({
  guests,
  tables,
  assignments,
  selectedGuestId,
  onSelectGuest,
  onRequestMoveGuest,
  onToggleLock,
}: GuestAssignmentInspectorProps) {
  const [search, setSearch] = useState("");
  const [togglingLock, setTogglingLock] = useState(false);

  const assignmentMap = useMemo(
    () => new Map(assignments.map((a) => [a.guest_id, a])),
    [assignments]
  );
  const tableMap = useMemo(
    () => new Map(tables.map((t) => [t.table_id, t])),
    [tables]
  );

  const matchingGuests = useMemo(() => {
    const q = search.trim().toLowerCase();
    return [...guests]
      .filter((g) => {
        if (!q) return true;
        return (
          g.name.toLowerCase().includes(q) ||
          g.group_id.toLowerCase().includes(q)
        );
      })
      .sort((a, b) => a.name.localeCompare(b.name))
      .slice(0, 40);
  }, [guests, search]);

  const selectedGuest = useMemo(
    () => guests.find((g) => g.guest_id === selectedGuestId) ?? null,
    [guests, selectedGuestId]
  );
  const selectedAssignment = selectedGuest
    ? assignmentMap.get(selectedGuest.guest_id) ?? null
    : null;
  const assignedTable = selectedAssignment
    ? tableMap.get(selectedAssignment.table_id) ?? null
    : null;

  const handleLock = async () => {
    if (!selectedGuest || !selectedAssignment) return;
    setTogglingLock(true);
    try {
      await onToggleLock(selectedGuest.guest_id, !selectedAssignment.is_locked);
    } finally {
      setTogglingLock(false);
    }
  };

  return (
    <section
      aria-label="Guest seating search and explanation inspector"
      className="grid grid-cols-1 gap-4 rounded-xl border border-[#E7DDD0] bg-white p-5 shadow-sm lg:grid-cols-5"
    >
      <div className="space-y-3 lg:col-span-2">
        <div>
          <h3 className="text-base font-semibold text-[#2B1D1B]">
            Guest Seating Inspector
          </h3>
          <p className="text-xs text-[#6B544F]">
            Search any guest to inspect their table assignment and backend-generated explanations.
          </p>
        </div>

        <input
          type="search"
          aria-label="Search seated guest by name"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search guest name or group..."
          className="w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
        />

        <ul className="max-h-72 divide-y divide-[#F3ECE2] overflow-y-auto rounded-lg border border-[#EFE7DC]">
          {matchingGuests.length === 0 && (
            <li className="px-3 py-6 text-center text-xs text-[#7A635E]">
              No guests match "{search}".
            </li>
          )}
          {matchingGuests.map((g) => {
            const assign = assignmentMap.get(g.guest_id);
            const tbl = assign ? tableMap.get(assign.table_id) : null;
            const isSelected = g.guest_id === selectedGuestId;
            return (
              <li key={g.guest_id}>
                <button
                  type="button"
                  onClick={() => onSelectGuest(g.guest_id)}
                  className={`flex w-full items-center justify-between px-3 py-2 text-left text-xs ${
                    isSelected
                      ? "bg-[#F8EFF2] font-semibold text-[#6D1D3A]"
                      : "hover:bg-[#FAF7F2]"
                  }`}
                >
                  <div>
                    <div className="text-[#2B1D1B]">{g.name}</div>
                    <div className="text-[11px] text-[#7A635E]">{g.group_id}</div>
                  </div>
                  <span className="rounded border border-[#E7DDD0] bg-white px-2 py-0.5 text-[11px] text-[#4B3834]">
                    {tbl ? tbl.label : g.rsvp_status === "confirmed" ? "Unassigned" : g.rsvp_status}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>

      <div className="rounded-xl border border-[#EFE7DC] bg-[#FAF7F2]/50 p-5 lg:col-span-3">
        {!selectedGuest ? (
          <div className="flex h-full items-center justify-center py-10 text-sm text-[#7A635E]">
            Select a guest from the list or from any expanded table to inspect their seating explanation.
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#E7DDD0] pb-3.5">
              <div>
                <h4 className="text-lg font-semibold text-[#2B1D1B]">
                  {selectedGuest.name}
                </h4>
                <p className="text-xs text-[#6B544F]">
                  {selectedGuest.group_id} · {selectedGuest.side} side · RSVP:{" "}
                  <strong className="text-[#2B1D1B]">
                    {selectedGuest.rsvp_status}
                  </strong>
                </p>
              </div>

              {selectedAssignment && (
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={togglingLock}
                    onClick={() => void handleLock()}
                    className="rounded-lg border border-[#DDD0C0] bg-white px-3 py-1.5 text-xs font-medium text-[#3D2B27] hover:bg-[#FAF7F2]"
                  >
                    {selectedAssignment.is_locked ? "Unlock Seat" : "Lock Seat"}
                  </button>
                  <button
                    type="button"
                    disabled={selectedAssignment.is_locked}
                    onClick={() =>
                      onRequestMoveGuest(selectedGuest, selectedAssignment)
                    }
                    className="rounded-lg bg-[#6D1D3A] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#56142C] disabled:opacity-40"
                  >
                    Move Table
                  </button>
                </div>
              )}
            </div>

            <div className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
              <div className="rounded-lg border border-[#E7DDD0] bg-white p-3">
                <span className="text-[#7A635E]">Assigned Table</span>
                <p className="mt-1 text-sm font-semibold text-[#2B1D1B]">
                  {assignedTable ? assignedTable.label : "Unassigned"}
                </p>
              </div>
              <div className="rounded-lg border border-[#E7DDD0] bg-white p-3">
                <span className="text-[#7A635E]">Accessibility &amp; Comfort</span>
                <p className="mt-1 font-medium text-[#2B1D1B]">
                  {[
                    selectedGuest.needs_wheelchair ? "Wheelchair required" : null,
                    selectedGuest.is_elderly ? "Elderly preference" : null,
                    selectedGuest.vip_tier > 0 ? `VIP ${selectedGuest.vip_tier}` : null,
                  ]
                    .filter(Boolean)
                    .join(" · ") || "Standard seating"}
                </p>
              </div>
              <div className="rounded-lg border border-[#E7DDD0] bg-white p-3">
                <span className="text-[#7A635E]">Assignment Origin</span>
                <p className="mt-1 font-medium text-[#2B1D1B]">
                  {selectedAssignment
                    ? `${selectedAssignment.is_manual ? "Manual override" : "Optimizer"} · ${selectedAssignment.is_locked ? "Locked" : "Unlocked"}`
                    : "Not seated"}
                </p>
              </div>
            </div>

            {selectedAssignment ? (
              <div className="space-y-3">
                <div>
                  <h5 className="text-xs font-semibold uppercase tracking-wide text-[#5A4540]">
                    Assignment Explanation
                  </h5>
                  {selectedAssignment.reasons.length === 0 ? (
                    <p className="mt-1 text-xs text-[#7A635E]">
                      No backend explanations recorded.
                    </p>
                  ) : (
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-[#2B1D1B]">
                      {selectedAssignment.reasons.map((reason, idx) => (
                        <li key={idx}>{reason}</li>
                      ))}
                    </ul>
                  )}
                </div>

                {selectedAssignment.soft_penalties.length > 0 && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50/80 p-3">
                    <h5 className="text-xs font-semibold uppercase tracking-wide text-amber-900">
                      Soft Constraint Trade-offs
                    </h5>
                    <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-amber-900">
                      {selectedAssignment.soft_penalties.map((penalty, idx) => (
                        <li key={idx}>{penalty}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-xs text-[#6B544F]">
                {selectedGuest.rsvp_status === "confirmed"
                  ? "This confirmed guest is not seated in the inspected plan."
                  : `Excluded from seating because RSVP status is "${selectedGuest.rsvp_status}".`}
              </p>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
