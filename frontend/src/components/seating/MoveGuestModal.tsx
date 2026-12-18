import { useState } from "react";
import type { Guest, SeatAssignment, VenueTable } from "../../types/domain";

interface MoveGuestModalProps {
  guest: Guest;
  currentAssignment: SeatAssignment;
  tables: VenueTable[];
  allAssignments: SeatAssignment[];
  onClose: () => void;
  onMove: (
    guestId: string,
    targetTableId: string,
    lockAfterMove: boolean | null
  ) => Promise<void>;
}

export function MoveGuestModal({
  guest,
  currentAssignment,
  tables,
  allAssignments,
  onClose,
  onMove,
}: MoveGuestModalProps) {
  const [targetTableId, setTargetTableId] = useState(currentAssignment.table_id);
  const [lockAfterMove, setLockAfterMove] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const occupancyByTable = new Map<string, number>();
  for (const a of allAssignments) {
    occupancyByTable.set(a.table_id, (occupancyByTable.get(a.table_id) ?? 0) + 1);
  }

  const sortedTables = [...tables].sort((a, b) => a.label.localeCompare(b.label));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await onMove(
        guest.guest_id,
        targetTableId,
        lockAfterMove ? true : null
      );
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to move guest");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="move-guest-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#2B1D1B]/45 p-4"
    >
      <div className="w-full max-w-md rounded-2xl border border-[#E7DDD0] bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-[#EFE7DC] pb-3.5">
          <div>
            <h2 id="move-guest-title" className="text-lg font-semibold text-[#2B1D1B]">
              Move Guest
            </h2>
            <p className="text-xs text-[#6B544F]">
              {guest.name} · {guest.group_id}
              {guest.needs_wheelchair ? " · Wheelchair Required" : ""}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg px-2.5 py-1 text-sm text-[#6B544F] hover:bg-[#FAF7F2]"
          >
            Close
          </button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-4">
          {error && (
            <div
              role="alert"
              className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700"
            >
              {error}
            </div>
          )}

          <div>
            <label
              htmlFor="move-target-table"
              className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]"
            >
              Target Table (validated by backend)
            </label>
            <select
              id="move-target-table"
              value={targetTableId}
              onChange={(e) => setTargetTableId(e.target.value)}
              className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
            >
              {sortedTables.map((t) => {
                const occ = occupancyByTable.get(t.table_id) ?? 0;
                return (
                  <option key={t.table_id} value={t.table_id}>
                    {t.label} ({occ}/{t.capacity} seats)
                    {t.is_wheelchair_accessible ? " · Wheelchair OK" : ""}
                    {t.table_id === currentAssignment.table_id ? " [Current]" : ""}
                  </option>
                );
              })}
            </select>
          </div>

          <label className="flex items-center gap-2.5 rounded-lg border border-[#E7DDD0] bg-[#FAF7F2]/70 px-3.5 py-2.5 text-xs font-medium text-[#2B1D1B]">
            <input
              type="checkbox"
              checked={lockAfterMove}
              onChange={(e) => setLockAfterMove(e.target.checked)}
              className="h-3.5 w-3.5 accent-[#6D1D3A]"
            />
            Lock guest at destination table after moving
          </label>

          <div className="flex justify-end gap-3 border-t border-[#EFE7DC] pt-4">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-[#DDD0C0] px-4 py-2 text-sm font-medium text-[#5A4540] hover:bg-[#FAF7F2]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || targetTableId === currentAssignment.table_id}
              className="rounded-lg bg-[#6D1D3A] px-4 py-2 text-sm font-medium text-white hover:bg-[#56142C] disabled:opacity-50"
            >
              {submitting ? "Validating & Moving..." : "Confirm Move"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
