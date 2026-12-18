import { useCallback, useEffect, useState } from "react";
import { listGuests } from "../api/client";
import type { Guest, RsvpStatus, Side } from "../types/domain";

interface GuestsPanelProps {
  eventId: string;
  refreshToken: number;
  groups: string[];
  onAddGuest: () => void;
  onEditGuest: (guest: Guest) => void;
  onDeleteGuest: (guest: Guest) => Promise<void>;
}

const PAGE_SIZE = 25;

const RSVP_BADGE: Record<RsvpStatus, string> = {
  confirmed: "bg-emerald-50 text-emerald-800 border-emerald-200",
  pending: "bg-sky-50 text-sky-800 border-sky-200",
  late_rsvp: "bg-amber-50 text-amber-800 border-amber-200",
  declined: "bg-stone-100 text-stone-600 border-stone-200",
};

const SIDE_LABEL: Record<Side, string> = {
  bride: "Bride",
  groom: "Groom",
  mutual: "Mutual",
};

export function GuestsPanel({
  eventId,
  refreshToken,
  groups,
  onAddGuest,
  onEditGuest,
  onDeleteGuest,
}: GuestsPanelProps) {
  const [search, setSearch] = useState("");
  const [rsvpFilter, setRsvpFilter] = useState<RsvpStatus | "">("");
  const [sideFilter, setSideFilter] = useState<Side | "">("");
  const [groupFilter, setGroupFilter] = useState("");
  const [mealFilter, setMealFilter] = useState("");
  const [elderlyOnly, setElderlyOnly] = useState(false);
  const [wheelchairOnly, setWheelchairOnly] = useState(false);

  const [cursorStack, setCursorStack] = useState<(string | null)[]>([null]);
  const [currentCursor, setCurrentCursor] = useState<string | null>(null);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [guests, setGuests] = useState<Guest[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchPage = useCallback(
    async (cursor: string | null) => {
      setLoading(true);
      setError(null);
      try {
        const res = await listGuests(eventId, {
          limit: PAGE_SIZE,
          cursor,
          search,
          group_id: groupFilter,
          rsvp_status: rsvpFilter,
          side: sideFilter,
          meal_tag: mealFilter,
          is_elderly: elderlyOnly ? true : null,
          needs_wheelchair: wheelchairOnly ? true : null,
        });
        setGuests(res.items);
        setNextCursor(res.next_cursor);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load guests");
      } finally {
        setLoading(false);
      }
    },
    [
      eventId,
      search,
      groupFilter,
      rsvpFilter,
      sideFilter,
      mealFilter,
      elderlyOnly,
      wheelchairOnly,
    ]
  );

  // Reset pagination whenever filters, event, or external mutations change
  useEffect(() => {
    setCursorStack([null]);
    setCurrentCursor(null);
  }, [
    eventId,
    search,
    groupFilter,
    rsvpFilter,
    sideFilter,
    mealFilter,
    elderlyOnly,
    wheelchairOnly,
    refreshToken,
  ]);

  useEffect(() => {
    void fetchPage(currentCursor);
  }, [fetchPage, currentCursor, refreshToken]);

  const handleNextPage = () => {
    if (!nextCursor) return;
    setCursorStack((prev) => [...prev, nextCursor]);
    setCurrentCursor(nextCursor);
  };

  const handlePrevPage = () => {
    if (cursorStack.length <= 1) return;
    const updated = cursorStack.slice(0, -1);
    setCursorStack(updated);
    setCurrentCursor(updated[updated.length - 1] ?? null);
  };

  const resetFilters = () => {
    setSearch("");
    setRsvpFilter("");
    setSideFilter("");
    setGroupFilter("");
    setMealFilter("");
    setElderlyOnly(false);
    setWheelchairOnly(false);
  };

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#E7DDD0] bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-[#2B1D1B]">Guest Directory</h2>
            <p className="text-xs text-[#6B544F]">
              Search and filter attendees by family group, RSVP status, side, or accessibility needs.
            </p>
          </div>
          <button
            type="button"
            onClick={onAddGuest}
            className="rounded-lg bg-[#6D1D3A] px-4 py-2 text-sm font-medium text-white hover:bg-[#56142C]"
          >
            + Add Guest
          </button>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <input
            type="search"
            aria-label="Search guests"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name, group, or meal..."
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] placeholder:text-[#9A857E] focus:border-[#6D1D3A] focus:outline-none lg:col-span-2"
          />

          <select
            aria-label="Filter by RSVP status"
            value={rsvpFilter}
            onChange={(e) => setRsvpFilter(e.target.value as RsvpStatus | "")}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          >
            <option value="">All RSVP statuses</option>
            <option value="confirmed">Confirmed</option>
            <option value="late_rsvp">Late RSVP</option>
            <option value="declined">Declined</option>
          </select>

          <select
            aria-label="Filter by side"
            value={sideFilter}
            onChange={(e) => setSideFilter(e.target.value as Side | "")}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          >
            <option value="">All sides</option>
            <option value="bride">Bride Side</option>
            <option value="groom">Groom Side</option>
            <option value="mutual">Mutual</option>
          </select>

          <select
            aria-label="Filter by group"
            value={groupFilter}
            onChange={(e) => setGroupFilter(e.target.value)}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          >
            <option value="">All family/friend groups</option>
            {groups.map((grp) => (
              <option key={grp} value={grp}>
                {grp}
              </option>
            ))}
          </select>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-4 text-sm text-[#5A4540]">
            <select
              aria-label="Filter by dietary tag"
              value={mealFilter}
              onChange={(e) => setMealFilter(e.target.value)}
              className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-1.5 text-xs text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
            >
              <option value="">All dietary preferences</option>
              <option value="Vegetarian">Vegetarian</option>
              <option value="Jain">Jain</option>
              <option value="Vegan">Vegan</option>
              <option value="Gluten-Free">Gluten-Free</option>
              <option value="Non-Veg">Non-Veg</option>
            </select>

            <label className="flex items-center gap-2 text-xs font-medium">
              <input
                type="checkbox"
                checked={elderlyOnly}
                onChange={(e) => setElderlyOnly(e.target.checked)}
                className="h-3.5 w-3.5 accent-[#6D1D3A]"
              />
              Elderly only
            </label>

            <label className="flex items-center gap-2 text-xs font-medium">
              <input
                type="checkbox"
                checked={wheelchairOnly}
                onChange={(e) => setWheelchairOnly(e.target.checked)}
                className="h-3.5 w-3.5 accent-[#6D1D3A]"
              />
              Wheelchair required
            </label>
          </div>

          <button
            type="button"
            onClick={resetFilters}
            className="text-xs font-medium text-[#6D1D3A] hover:underline"
          >
            Clear filters
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700"
        >
          {error}
        </div>
      )}

      <div className="overflow-hidden rounded-xl border border-[#E7DDD0] bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-[#EFE7DC] text-left text-sm">
            <thead className="bg-[#FAF7F2] text-xs font-semibold uppercase tracking-wider text-[#7A635E]">
              <tr>
                <th className="px-4 py-3">Guest</th>
                <th className="px-4 py-3">Group &amp; Side</th>
                <th className="px-4 py-3">RSVP</th>
                <th className="px-4 py-3">Accessibility &amp; Tier</th>
                <th className="px-4 py-3">Dietary</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F3ECE2]">
              {loading && guests.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-sm text-[#7A635E]">
                    Loading guests...
                  </td>
                </tr>
              )}
              {!loading && guests.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-sm text-[#7A635E]">
                    No guests match the current filters.
                  </td>
                </tr>
              )}
              {guests.map((guest) => (
                <tr key={guest.guest_id} className="hover:bg-[#FAF7F2]/60">
                  <td className="px-4 py-3">
                    <div className="font-medium text-[#2B1D1B]">{guest.name}</div>
                    {guest.notes && (
                      <div className="mt-0.5 text-xs text-[#7A635E]">{guest.notes}</div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <div className="font-medium text-[#3D2B27]">{guest.group_id}</div>
                    <div className="mt-0.5 text-xs text-[#7A635E]">
                      {SIDE_LABEL[guest.side]}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-medium ${RSVP_BADGE[guest.rsvp_status]}`}
                    >
                      {guest.rsvp_status === "late_rsvp"
                        ? "Late RSVP"
                        : guest.rsvp_status === "confirmed"
                          ? "Confirmed"
                          : guest.rsvp_status === "pending"
                            ? "Pending"
                            : "Declined"}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1.5">
                      {guest.needs_wheelchair && (
                        <span className="rounded-md border border-[#D8B4C2] bg-[#F8EFF2] px-2 py-0.5 text-xs font-medium text-[#6D1D3A]">
                          Wheelchair
                        </span>
                      )}
                      {guest.is_elderly && (
                        <span className="rounded-md border border-[#E5D3B3] bg-[#FBF6EC] px-2 py-0.5 text-xs font-medium text-[#8C6223]">
                          Elderly
                        </span>
                      )}
                      {guest.vip_tier > 0 && (
                        <span className="rounded-md border border-[#DDD0C0] bg-[#FAF7F2] px-2 py-0.5 text-xs font-medium text-[#5A4540]">
                          VIP {guest.vip_tier}
                        </span>
                      )}
                      {!guest.needs_wheelchair && !guest.is_elderly && guest.vip_tier === 0 && (
                        <span className="text-xs text-[#9A857E]">Standard</span>
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-[#5A4540]">
                    {guest.meal_tag ?? "—"}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => onEditGuest(guest)}
                        className="rounded-md border border-[#DDD0C0] px-2.5 py-1 text-xs font-medium text-[#4B3834] hover:bg-[#FAF7F2]"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        onClick={() => void onDeleteGuest(guest)}
                        className="rounded-md border border-rose-200 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                      >
                        Remove
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="flex items-center justify-between border-t border-[#EFE7DC] bg-[#FAF7F2]/60 px-4 py-3 text-xs text-[#6B544F]">
          <span>
            Page {cursorStack.length} · Showing {guests.length} guest
            {guests.length === 1 ? "" : "s"}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={cursorStack.length <= 1 || loading}
              onClick={handlePrevPage}
              className="rounded-lg border border-[#DDD0C0] bg-white px-3 py-1.5 font-medium text-[#3D2B27] hover:bg-[#FAF7F2] disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={!nextCursor || loading}
              onClick={handleNextPage}
              className="rounded-lg border border-[#DDD0C0] bg-white px-3 py-1.5 font-medium text-[#3D2B27] hover:bg-[#FAF7F2] disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
