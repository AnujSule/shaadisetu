import { useState } from "react";
import type { ConflictCreateInput, Guest, GuestConflict } from "../types/domain";

interface ConflictsPanelProps {
  guests: Guest[];
  conflicts: GuestConflict[];
  onAddConflict: (payload: ConflictCreateInput) => Promise<void>;
  onDeleteConflict: (conflictId: string) => Promise<void>;
}

export function ConflictsPanel({
  guests,
  conflicts,
  onAddConflict,
  onDeleteConflict,
}: ConflictsPanelProps) {
  const [guestAId, setGuestAId] = useState("");
  const [guestBId, setGuestBId] = useState("");
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const guestMap = new Map(guests.map((g) => [g.guest_id, g]));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!guestAId || !guestBId) {
      setError("Please select two guests.");
      return;
    }
    if (guestAId === guestBId) {
      setError("A guest cannot have a conflict with themselves.");
      return;
    }
    setSubmitting(true);
    try {
      await onAddConflict({
        guest_a_id: guestAId,
        guest_b_id: guestBId,
        reason: reason.trim() || null,
      });
      setGuestAId("");
      setGuestBId("");
      setReason("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add conflict");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#E7DDD0] bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-[#2B1D1B]">
          Symmetric Guest Conflicts
        </h2>
        <p className="text-xs text-[#6B544F]">
          Define pairs of guests who must never be seated at the same table. Duplicates and self-conflicts are prevented automatically.
        </p>

        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-4"
        >
          <select
            aria-label="First conflict guest"
            value={guestAId}
            onChange={(e) => setGuestAId(e.target.value)}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          >
            <option value="">Select Guest A...</option>
            {guests.map((g) => (
              <option key={g.guest_id} value={g.guest_id}>
                {g.name} ({g.group_id})
              </option>
            ))}
          </select>

          <select
            aria-label="Second conflict guest"
            value={guestBId}
            onChange={(e) => setGuestBId(e.target.value)}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          >
            <option value="">Select Guest B...</option>
            {guests
              .filter((g) => g.guest_id !== guestAId)
              .map((g) => (
                <option key={g.guest_id} value={g.guest_id}>
                  {g.name} ({g.group_id})
                </option>
              ))}
          </select>

          <input
            type="text"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Reason (optional)"
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          />

          <button
            type="submit"
            disabled={submitting || guests.length < 2}
            className="rounded-lg bg-[#6D1D3A] px-4 py-2 text-sm font-medium text-white hover:bg-[#56142C] disabled:opacity-50"
          >
            {submitting ? "Adding..." : "+ Add Conflict"}
          </button>
        </form>

        {error && (
          <div
            role="alert"
            className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700"
          >
            {error}
          </div>
        )}
      </div>

      <div className="overflow-hidden rounded-xl border border-[#E7DDD0] bg-white shadow-sm">
        {conflicts.length === 0 ? (
          <p className="px-4 py-10 text-center text-sm text-[#7A635E]">
            No seating conflicts defined for this wedding yet.
          </p>
        ) : (
          <ul className="divide-y divide-[#F3ECE2]">
            {conflicts.map((conflict) => {
              const ga = guestMap.get(conflict.guest_a_id);
              const gb = guestMap.get(conflict.guest_b_id);
              return (
                <li
                  key={conflict.conflict_id}
                  className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 hover:bg-[#FAF7F2]/60"
                >
                  <div>
                    <div className="text-sm font-medium text-[#2B1D1B]">
                      {ga ? ga.name : conflict.guest_a_id}{" "}
                      <span className="mx-1.5 text-[#6D1D3A]">&harr;</span>{" "}
                      {gb ? gb.name : conflict.guest_b_id}
                    </div>
                    <div className="mt-0.5 text-xs text-[#6B544F]">
                      {ga?.group_id ?? "Unknown group"} · {gb?.group_id ?? "Unknown group"}
                      {conflict.reason ? ` — ${conflict.reason}` : ""}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void onDeleteConflict(conflict.conflict_id)}
                    className="rounded-md border border-rose-200 px-3 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50"
                  >
                    Remove
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
