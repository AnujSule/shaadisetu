import { useState } from "react";
import type { Event, EventCreateInput, EventUpdateInput } from "../types/domain";

interface EventModalProps {
  mode: "create" | "edit";
  initialEvent?: Event | null;
  onClose: () => void;
  onSaveCreate: (payload: EventCreateInput) => Promise<void>;
  onSaveEdit: (eventId: string, payload: EventUpdateInput) => Promise<void>;
}

export function EventModal({
  mode,
  initialEvent,
  onClose,
  onSaveCreate,
  onSaveEdit,
}: EventModalProps) {
  const [name, setName] = useState(initialEvent?.name ?? "");
  const [date, setDate] = useState(initialEvent?.date ?? "2026-12-20");
  const [venueName, setVenueName] = useState(initialEvent?.venue_name ?? "");
  const [status, setStatus] = useState(initialEvent?.status ?? "planning");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "create") {
        await onSaveCreate({ name, date, venue_name: venueName });
      } else if (initialEvent) {
        await onSaveEdit(initialEvent.event_id, {
          name,
          date,
          venue_name: venueName,
          status,
        });
      }
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save wedding");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="event-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#2B1D1B]/45 p-4"
    >
      <div className="w-full max-w-lg rounded-2xl border border-[#E7DDD0] bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-[#EFE7DC] pb-4">
          <h2 id="event-modal-title" className="text-lg font-semibold text-[#2B1D1B]">
            {mode === "create" ? "Create New Wedding Event" : "Edit Wedding Details"}
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg px-2.5 py-1 text-sm text-[#6B544F] hover:bg-[#FAF7F2]"
          >
            Close
          </button>
        </div>

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-5 space-y-4">
          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-700">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
              Wedding Event Name
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Meera & Kabir Reception"
              className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3.5 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                Event Date
              </label>
              <input
                type="date"
                required
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3.5 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              />
            </div>

            {mode === "edit" && (
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                  Status
                </label>
                <select
                  value={status}
                  onChange={(e) => setStatus(e.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3.5 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
                >
                  <option value="draft">Draft</option>
                  <option value="planning">Planning</option>
                  <option value="ready">Ready</option>
                </select>
              </div>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
              Venue Name
            </label>
            <input
              type="text"
              required
              value={venueName}
              onChange={(e) => setVenueName(e.target.value)}
              placeholder="e.g., Rambagh Palace Courtyard"
              className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3.5 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
            />
          </div>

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
              disabled={submitting}
              className="rounded-lg bg-[#6D1D3A] px-4 py-2 text-sm font-medium text-white hover:bg-[#56142C] disabled:opacity-60"
            >
              {submitting
                ? "Saving..."
                : mode === "create"
                  ? "Create Wedding"
                  : "Save Changes"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
