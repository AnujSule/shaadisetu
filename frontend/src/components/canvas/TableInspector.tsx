import type { TablePurpose, TableShape, VenueTable, VenueZone } from "../../types/domain";
import { defaultTableFootprint } from "./geometry";

const SHAPES: TableShape[] = ["round", "rect", "square", "oval"];
const PURPOSES: TablePurpose[] = [
  "standard",
  "head",
  "sweetheart",
  "vip",
  "family",
  "kids",
  "elders",
  "staff",
];

export interface TableGeometryPatch {
  label?: string;
  capacity?: number;
  shape?: TableShape;
  purpose?: TablePurpose;
  rotation_deg?: number;
  width?: number;
  height?: number;
  zone_id?: string | null;
  is_wheelchair_accessible?: boolean;
  is_warm_comfort?: boolean;
  away_from_draughts?: boolean;
  vip_priority?: number;
}

interface TableInspectorProps {
  tables: VenueTable[];
  zones: VenueZone[];
  seatedCounts: Map<string, number>;
  onPatch: (tableIds: string[], patch: TableGeometryPatch, label: string) => void;
  onDelete: (tableId: string) => void;
  deleting: boolean;
}

const FIELD =
  "w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-2.5 py-1.5 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none";
const LABEL = "block text-[11px] font-semibold uppercase tracking-wide text-[#8A7468]";

export function TableInspector({
  tables,
  zones,
  seatedCounts,
  onPatch,
  onDelete,
  deleting,
}: TableInspectorProps) {
  if (tables.length === 0) {
    return (
      <p className="text-sm text-[#6B544F]">
        Click a table on the floor plan to rotate, resize or reconfigure it. Shift-click
        or drag a box across empty floor to select several at once.
      </p>
    );
  }

  const ids = tables.map((t) => t.table_id);
  const multi = tables.length > 1;
  const first = tables[0];
  const seated = ids.reduce((sum, id) => sum + (seatedCounts.get(id) ?? 0), 0);

  const shared = <K extends keyof VenueTable>(key: K): VenueTable[K] | null => {
    const value = first[key];
    return tables.every((t) => t[key] === value) ? value : null;
  };

  const sharedShape = shared("shape");
  const sharedPurpose = shared("purpose");
  const sharedRotation = shared("rotation_deg");
  const sharedZone = shared("zone_id");

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h4 className="text-sm font-semibold text-[#2B1D1B]">
          {multi ? `${tables.length} tables selected` : first.label}
        </h4>
        <span className="text-xs text-[#8A7468]">{seated} guest(s) seated</span>
      </div>

      {!multi && (
        <div className="grid grid-cols-2 gap-2.5">
          <label className="space-y-1">
            <span className={LABEL}>Label</span>
            <input
              className={FIELD}
              defaultValue={first.label}
              key={`label-${first.table_id}-${first.label}`}
              onBlur={(e) => {
                const next = e.target.value.trim();
                if (next && next !== first.label) {
                  onPatch(ids, { label: next }, `rename ${first.label}`);
                }
              }}
            />
          </label>
          <label className="space-y-1">
            <span className={LABEL}>Capacity</span>
            <input
              type="number"
              min={1}
              max={24}
              className={FIELD}
              defaultValue={first.capacity}
              key={`cap-${first.table_id}-${first.capacity}`}
              onBlur={(e) => {
                const next = Number(e.target.value);
                if (
                  Number.isFinite(next) &&
                  next >= 1 &&
                  next <= 24 &&
                  next !== first.capacity
                ) {
                  onPatch(ids, { capacity: next }, `resize ${first.label} seating`);
                }
              }}
            />
          </label>
        </div>
      )}

      <div className="grid grid-cols-2 gap-2.5">
        <label className="space-y-1">
          <span className={LABEL}>Shape</span>
          <select
            className={FIELD}
            value={sharedShape ?? ""}
            onChange={(e) => {
              const shape = e.target.value as TableShape;
              const capacity = multi ? null : first.capacity;
              const footprint =
                capacity != null ? defaultTableFootprint(shape, capacity) : null;
              onPatch(
                ids,
                footprint
                  ? { shape, width: footprint.width, height: footprint.height }
                  : { shape },
                "change table shape"
              );
            }}
          >
            {sharedShape === null && <option value="">Mixed</option>}
            {SHAPES.map((shape) => (
              <option key={shape} value={shape}>
                {shape === "rect" ? "Rectangular" : shape[0].toUpperCase() + shape.slice(1)}
              </option>
            ))}
          </select>
        </label>

        <label className="space-y-1">
          <span className={LABEL}>Purpose</span>
          <select
            className={FIELD}
            value={sharedPurpose ?? ""}
            onChange={(e) =>
              onPatch(
                ids,
                { purpose: e.target.value as TablePurpose },
                "change table purpose"
              )
            }
          >
            {sharedPurpose === null && <option value="">Mixed</option>}
            {PURPOSES.map((purpose) => (
              <option key={purpose} value={purpose}>
                {purpose[0].toUpperCase() + purpose.slice(1)}
              </option>
            ))}
          </select>
        </label>
      </div>

      <label className="space-y-1">
        <span className={LABEL}>
          Rotation {sharedRotation !== null ? `(${Math.round(sharedRotation)}°)` : "(mixed)"}
        </span>
        <div className="flex items-center gap-2">
          <input
            type="range"
            min={0}
            max={359}
            step={1}
            aria-label="Table rotation"
            className="w-full accent-[#6D1D3A]"
            value={sharedRotation ?? 0}
            onChange={(e) =>
              onPatch(ids, { rotation_deg: Number(e.target.value) }, "rotate table")
            }
          />
          <button
            type="button"
            className="shrink-0 rounded-lg border border-[#DDD0C0] bg-white px-2.5 py-1 text-xs font-semibold text-[#3D2B27] hover:bg-[#FAF7F2]"
            onClick={() =>
              onPatch(
                ids,
                { rotation_deg: ((sharedRotation ?? 0) + 90) % 360 },
                "rotate table 90°"
              )
            }
          >
            +90°
          </button>
        </div>
      </label>

      {!multi && (
        <div className="grid grid-cols-2 gap-2.5">
          <label className="space-y-1">
            <span className={LABEL}>Width (cm)</span>
            <input
              type="number"
              min={40}
              max={2000}
              className={FIELD}
              defaultValue={Math.round(first.width)}
              key={`w-${first.table_id}-${first.width}`}
              onBlur={(e) => {
                const next = Number(e.target.value);
                if (Number.isFinite(next) && next >= 40 && next !== first.width) {
                  onPatch(ids, { width: next }, `resize ${first.label}`);
                }
              }}
            />
          </label>
          <label className="space-y-1">
            <span className={LABEL}>Height (cm)</span>
            <input
              type="number"
              min={40}
              max={2000}
              className={FIELD}
              defaultValue={Math.round(first.height)}
              key={`h-${first.table_id}-${first.height}`}
              onBlur={(e) => {
                const next = Number(e.target.value);
                if (Number.isFinite(next) && next >= 40 && next !== first.height) {
                  onPatch(ids, { height: next }, `resize ${first.label}`);
                }
              }}
            />
          </label>
        </div>
      )}

      <label className="space-y-1">
        <span className={LABEL}>Zone</span>
        <select
          className={FIELD}
          value={sharedZone ?? ""}
          onChange={(e) =>
            onPatch(ids, { zone_id: e.target.value || null }, "change table zone")
          }
        >
          <option value="">No zone</option>
          {zones.map((zone) => (
            <option key={zone.zone_id} value={zone.zone_id}>
              {zone.name}
            </option>
          ))}
        </select>
      </label>

      <div className="space-y-1.5 rounded-lg border border-[#EFE6DA] bg-[#FDFBF7] px-3 py-2.5">
        {(
          [
            ["is_wheelchair_accessible", "Wheelchair accessible"],
            ["is_warm_comfort", "Warm / sheltered"],
            ["away_from_draughts", "Away from draughts"],
          ] as const
        ).map(([key, text]) => {
          const value = shared(key);
          return (
            <label key={key} className="flex items-center gap-2 text-sm text-[#3D2B27]">
              <input
                type="checkbox"
                className="accent-[#6D1D3A]"
                checked={value === true}
                ref={(el) => {
                  if (el) el.indeterminate = value === null;
                }}
                onChange={(e) =>
                  onPatch(ids, { [key]: e.target.checked }, `update ${text.toLowerCase()}`)
                }
              />
              {text}
            </label>
          );
        })}
      </div>

      {!multi && (
        <div className="space-y-1.5">
          <button
            type="button"
            disabled={deleting || seated > 0}
            onClick={() => onDelete(first.table_id)}
            className="w-full rounded-lg border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {deleting ? "Removing..." : `Remove ${first.label} from floor plan`}
          </button>
          {seated > 0 && (
            <p className="text-[11px] text-[#8A7468]">
              {seated} guest(s) are still seated here. Drag them to another table or to the
              unassigned list first.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
