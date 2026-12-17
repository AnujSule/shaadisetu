import { useState } from "react";
import type { Guest, GuestCreateInput, RsvpStatus, Side } from "../types/domain";

interface GuestModalProps {
  mode: "create" | "edit";
  initialGuest?: Guest | null;
  existingGroups: string[];
  onClose: () => void;
  onSave: (payload: GuestCreateInput, guestId?: string) => Promise<void>;
}

const MEAL_OPTIONS = ["Vegetarian", "Jain", "Vegan", "Gluten-Free", "Non-Veg"];

export function GuestModal({
  mode,
  initialGuest,
  existingGroups,
  onClose,
  onSave,
}: GuestModalProps) {
  const [name, setName] = useState(initialGuest?.name ?? "");
  const [side, setSide] = useState<Side>(initialGuest?.side ?? "bride");
  const [groupId, setGroupId] = useState(initialGuest?.group_id ?? "");
  const [rsvpStatus, setRsvpStatus] = useState<RsvpStatus>(
    initialGuest?.rsvp_status ?? "confirmed"
  );
  const [isElderly, setIsElderly] = useState(initialGuest?.is_elderly ?? false);
  const [needsWheelchair, setNeedsWheelchair] = useState(
    initialGuest?.needs_wheelchair ?? false
  );
  const [vipTier, setVipTier] = useState<number>(initialGuest?.vip_tier ?? 0);
  const [mealTag, setMealTag] = useState(initialGuest?.meal_tag ?? "Vegetarian");
  const [notes, setNotes] = useState(initialGuest?.notes ?? "");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await onSave(
        {
          name,
          side,
          group_id: groupId,
          rsvp_status: rsvpStatus,
          is_elderly: isElderly,
          needs_wheelchair: needsWheelchair,
          vip_tier: vipTier,
          meal_tag: mealTag || null,
          notes: notes.trim() || null,
        },
        initialGuest?.guest_id
      );
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save guest");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="guest-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#2B1D1B]/45 p-4"
    >
      <div className="w-full max-w-xl rounded-2xl border border-[#E7DDD0] bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-[#EFE7DC] pb-4">
          <h2 id="guest-modal-title" className="text-lg font-semibold text-[#2B1D1B]">
            {mode === "create" ? "Add Wedding Guest" : `Edit ${initialGuest?.name}`}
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

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                Full Name
              </label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g., Dadi Savitri Sharma"
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3.5 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                Family / Friend Group
              </label>
              <input
                type="text"
                required
                list="existing-guest-groups"
                value={groupId}
                onChange={(e) => setGroupId(e.target.value)}
                placeholder="e.g., Sharma Immediate Family"
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3.5 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              />
              <datalist id="existing-guest-groups">
                {existingGroups.map((grp) => (
                  <option key={grp} value={grp} />
                ))}
              </datalist>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                Wedding Side
              </label>
              <select
                value={side}
                onChange={(e) => setSide(e.target.value as Side)}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              >
                <option value="bride">Bride Side</option>
                <option value="groom">Groom Side</option>
                <option value="mutual">Mutual</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                RSVP Status
              </label>
              <select
                value={rsvpStatus}
                onChange={(e) => setRsvpStatus(e.target.value as RsvpStatus)}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              >
                <option value="confirmed">Confirmed</option>
                <option value="late_rsvp">Late RSVP</option>
                <option value="declined">Declined</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                Dietary Tag
              </label>
              <select
                value={mealTag}
                onChange={(e) => setMealTag(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              >
                {MEAL_OPTIONS.map((meal) => (
                  <option key={meal} value={meal}>
                    {meal}
                  </option>
                ))}
                <option value="">Unspecified</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                VIP Tier (0–3)
              </label>
              <select
                value={vipTier}
                onChange={(e) => setVipTier(Number(e.target.value))}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              >
                <option value={0}>0 — Standard</option>
                <option value={1}>1 — Close Family</option>
                <option value={2}>2 — Elder / Honored</option>
                <option value={3}>3 — Head Table VIP</option>
              </select>
            </div>

            <label className="flex items-center gap-2.5 self-end rounded-lg border border-[#E7DDD0] bg-[#FAF7F2]/70 px-3.5 py-2.5 text-sm text-[#2B1D1B]">
              <input
                type="checkbox"
                checked={isElderly}
                onChange={(e) => setIsElderly(e.target.checked)}
                className="h-4 w-4 accent-[#6D1D3A]"
              />
              Elderly Guest
            </label>

            <label className="flex items-center gap-2.5 self-end rounded-lg border border-[#E7DDD0] bg-[#FAF7F2]/70 px-3.5 py-2.5 text-sm text-[#2B1D1B]">
              <input
                type="checkbox"
                checked={needsWheelchair}
                onChange={(e) => setNeedsWheelchair(e.target.checked)}
                className="h-4 w-4 accent-[#6D1D3A]"
              />
              Wheelchair Access
            </label>
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
              Seating Notes (Optional)
            </label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g., Prefers aisle seat away from AC vents"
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
                  ? "Add Guest"
                  : "Save Guest"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
