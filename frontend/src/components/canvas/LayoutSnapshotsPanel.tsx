import { useState } from "react";
import type { VenueLayoutSnapshot } from "../../types/domain";

interface LayoutSnapshotsPanelProps {
  snapshots: VenueLayoutSnapshot[];
  busy: boolean;
  dirty: boolean;
  onSave: (name: string) => void;
  onRestore: (snapshotId: string) => void;
  onDelete: (snapshotId: string) => void;
}

export function LayoutSnapshotsPanel({
  snapshots,
  busy,
  dirty,
  onSave,
  onRestore,
  onDelete,
}: LayoutSnapshotsPanelProps) {
  const [name, setName] = useState("");

  return (
    <div className="space-y-2.5">
      <h4 className="text-sm font-semibold text-[#2B1D1B]">Saved Venue Layouts</h4>

      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          const trimmed = name.trim();
          if (!trimmed) return;
          onSave(trimmed);
          setName("");
        }}
      >
        <input
          aria-label="Layout name"
          placeholder="e.g. Sangeet arrangement"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="flex-1 rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-2.5 py-1.5 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
        />
        <button
          type="submit"
          disabled={busy || !name.trim()}
          className="rounded-lg bg-[#6D1D3A] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#56142C] disabled:opacity-45"
        >
          Save
        </button>
      </form>
      {dirty && (
        <p className="text-[11px] text-amber-800">
          Saving captures the layout stored on the server, not your unsaved edits.
        </p>
      )}

      {snapshots.length === 0 ? (
        <p className="text-xs text-[#6B544F]">
          No saved layouts yet. Save one before a big rearrangement so you can roll back.
        </p>
      ) : (
        <ul className="space-y-1.5">
          {snapshots.map((snapshot) => (
            <li
              key={snapshot.snapshot_id}
              className="flex items-center justify-between gap-2 rounded-lg border border-[#E7DDD0] bg-white px-2.5 py-1.5"
            >
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-[#2B1D1B]">
                  {snapshot.name}
                </p>
                <p className="text-[11px] text-[#8A7468]">
                  {snapshot.tables.length} tables ·{" "}
                  {new Date(snapshot.created_at).toLocaleString()}
                </p>
              </div>
              <div className="flex shrink-0 gap-1.5">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onRestore(snapshot.snapshot_id)}
                  className="rounded-md border border-[#DDD0C0] bg-[#FAF7F2] px-2 py-1 text-[11px] font-semibold text-[#3D2B27] hover:bg-[#F1E8DC] disabled:opacity-45"
                >
                  Restore
                </button>
                <button
                  type="button"
                  disabled={busy}
                  aria-label={`Delete layout ${snapshot.name}`}
                  onClick={() => onDelete(snapshot.snapshot_id)}
                  className="rounded-md border border-rose-200 bg-rose-50 px-2 py-1 text-[11px] font-semibold text-rose-800 hover:bg-rose-100 disabled:opacity-45"
                >
                  ✕
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
