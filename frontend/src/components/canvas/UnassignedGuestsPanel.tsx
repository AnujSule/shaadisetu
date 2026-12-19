import { forwardRef, useMemo, useState } from "react";
import type { Guest } from "../../types/domain";
import { groupHue } from "./geometry";

interface UnassignedGuestsPanelProps {
  guests: Guest[];
  draggingGuestId: string | null;
  colourByGroup: boolean;
  hasPlan: boolean;
  onStartDrag: (guestId: string, clientX: number, clientY: number) => void;
  onSelectGuest: (guestId: string) => void;
}

export const UnassignedGuestsPanel = forwardRef<
  HTMLDivElement,
  UnassignedGuestsPanelProps
>(function UnassignedGuestsPanel(
  { guests, draggingGuestId, colourByGroup, hasPlan, onStartDrag, onSelectGuest },
  ref
) {
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return guests;
    return guests.filter(
      (g) =>
        g.name.toLowerCase().includes(needle) ||
        g.group_id.toLowerCase().includes(needle)
    );
  }, [guests, query]);

  return (
    <div
      ref={ref}
      data-testid="unassigned-guests-panel"
      className="space-y-2.5 rounded-lg border border-dashed border-[#D9C8AE] bg-[#FDFBF7] p-3"
    >
      <div className="flex items-center justify-between gap-2">
        <h4 className="text-sm font-semibold text-[#2B1D1B]">
          Unassigned Guests ({guests.length})
        </h4>
      </div>

      {!hasPlan ? (
        <p className="text-xs text-[#6B544F]">
          Generate a seating plan to start placing guests on the floor plan.
        </p>
      ) : guests.length === 0 ? (
        <p className="text-xs text-[#6B544F]">
          Every confirmed guest has a seat. Drag a guest here to unseat them.
        </p>
      ) : (
        <>
          <input
            type="search"
            aria-label="Search unassigned guests"
            placeholder="Filter unassigned..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="w-full rounded-lg border border-[#DDD0C0] bg-white px-2.5 py-1.5 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          />
          <ul className="max-h-60 space-y-1 overflow-y-auto pr-1">
            {filtered.map((guest) => (
              <li key={guest.guest_id}>
                <button
                  type="button"
                  onPointerDown={(e) => {
                    e.preventDefault();
                    onStartDrag(guest.guest_id, e.clientX, e.clientY);
                  }}
                  onClick={() => onSelectGuest(guest.guest_id)}
                  style={
                    colourByGroup
                      ? { borderLeftColor: `hsl(${groupHue(guest.group_id)} 55% 55%)` }
                      : undefined
                  }
                  className={`w-full cursor-grab touch-none rounded-md border border-[#E7DDD0] border-l-4 bg-white px-2.5 py-1.5 text-left text-xs transition-colors hover:bg-[#FAF7F2] ${
                    draggingGuestId === guest.guest_id ? "opacity-40" : ""
                  }`}
                >
                  <span className="block font-semibold text-[#2B1D1B]">{guest.name}</span>
                  <span className="block text-[11px] text-[#8A7468]">
                    {guest.group_id} · {guest.side}
                    {guest.needs_wheelchair ? " · ♿" : ""}
                    {guest.is_elderly ? " · elder" : ""}
                  </span>
                </button>
              </li>
            ))}
            {filtered.length === 0 && (
              <li className="px-1 py-2 text-xs text-[#8A7468]">No guests match.</li>
            )}
          </ul>
          <p className="text-[11px] text-[#8A7468]">
            Drag a guest onto a chair to seat them. Every drop is validated by the server.
          </p>
        </>
      )}
    </div>
  );
});
