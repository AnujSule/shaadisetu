import { useState } from "react";
import type { TableShape, TableUpsertInput, VenueTable, VenueZone } from "../types/domain";

interface VenueTablesPanelProps {
  tables: VenueTable[];
  zones: VenueZone[];
  onAddTable: (payload: TableUpsertInput) => Promise<void>;
  onUpdateTable: (tableId: string, payload: Partial<TableUpsertInput>) => Promise<void>;
}

export function VenueTablesPanel({
  tables,
  zones,
  onAddTable,
  onUpdateTable,
}: VenueTablesPanelProps) {
  const [zoneFilter, setZoneFilter] = useState("");
  const [accessibleOnly, setAccessibleOnly] = useState(false);
  const [editingTable, setEditingTable] = useState<VenueTable | null>(null);
  const [showAddModal, setShowAddModal] = useState(false);

  const zoneMap = new Map(zones.map((z) => [z.zone_id, z.name]));

  const filteredTables = tables.filter((t) => {
    if (zoneFilter && t.zone_id !== zoneFilter) return false;
    if (accessibleOnly && !t.is_wheelchair_accessible) return false;
    return true;
  });

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#E7DDD0] bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-[#2B1D1B]">Venue Floor Plan Tables</h2>
            <p className="text-xs text-[#6B544F]">
              Configure table capacities, shapes, coordinates, zones, and comfort/accessibility attributes.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowAddModal(true)}
            className="rounded-lg bg-[#6D1D3A] px-4 py-2 text-sm font-medium text-white hover:bg-[#56142C]"
          >
            + Add Table
          </button>
        </div>

        {zones.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">
            {zones.map((zone) => (
              <div
                key={zone.zone_id}
                className="rounded-lg border border-[#E7DDD0] bg-[#FAF7F2] px-3 py-1.5 text-xs text-[#4B3834]"
              >
                <span className="font-semibold">{zone.name}</span>
                {" · "}
                <span>{zone.is_warm ? "Warm" : "Cooler"}</span>
                {zone.near_draught ? " · Breezy" : " · Draught-free"}
                {zone.is_accessible_route ? " · Accessible route" : ""}
              </div>
            ))}
          </div>
        )}

        <div className="mt-4 flex flex-wrap items-center gap-4">
          <select
            aria-label="Filter tables by zone"
            value={zoneFilter}
            onChange={(e) => setZoneFilter(e.target.value)}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          >
            <option value="">All venue zones</option>
            {zones.map((zone) => (
              <option key={zone.zone_id} value={zone.zone_id}>
                {zone.name}
              </option>
            ))}
          </select>

          <label className="flex items-center gap-2 text-xs font-medium text-[#5A4540]">
            <input
              type="checkbox"
              checked={accessibleOnly}
              onChange={(e) => setAccessibleOnly(e.target.checked)}
              className="h-3.5 w-3.5 accent-[#6D1D3A]"
            />
            Wheelchair-accessible tables only
          </label>
        </div>
      </div>

      {filteredTables.length === 0 ? (
        <div className="rounded-xl border border-[#E7DDD0] bg-white p-10 text-center text-sm text-[#7A635E]">
          No venue tables configured yet. Add a table or load the 400-guest demo wedding.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {filteredTables.map((table) => (
            <article
              key={table.table_id}
              className="rounded-xl border border-[#E7DDD0] bg-white p-4 shadow-sm"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-base font-semibold text-[#2B1D1B]">{table.label}</h3>
                  <p className="text-xs text-[#6B544F]">
                    {table.zone_id ? zoneMap.get(table.zone_id) ?? table.zone_id : "Unassigned zone"}
                  </p>
                </div>
                <span className="rounded-md border border-[#E7DDD0] bg-[#FAF7F2] px-2.5 py-0.5 text-xs font-semibold text-[#6D1D3A]">
                  {table.capacity} seats
                </span>
              </div>

              <div className="mt-3 flex flex-wrap gap-1.5 text-xs">
                <span className="rounded bg-[#F4EDE3] px-2 py-0.5 text-[#5A4540]">
                  {table.shape === "rect" ? "Rectangular" : "Round"}
                </span>
                <span className="rounded bg-[#F4EDE3] px-2 py-0.5 text-[#5A4540]">
                  ({Math.round(table.x)}, {Math.round(table.y)})
                </span>
                {table.is_wheelchair_accessible && (
                  <span className="rounded border border-[#D8B4C2] bg-[#F8EFF2] px-2 py-0.5 font-medium text-[#6D1D3A]">
                    Wheelchair OK
                  </span>
                )}
                {table.is_warm_comfort && table.away_from_draughts && (
                  <span className="rounded border border-[#E5D3B3] bg-[#FBF6EC] px-2 py-0.5 font-medium text-[#8C6223]">
                    Warm &amp; Draught-free
                  </span>
                )}
              </div>

              <div className="mt-4 flex justify-end border-t border-[#F3ECE2] pt-3">
                <button
                  type="button"
                  onClick={() => setEditingTable(table)}
                  className="rounded-md border border-[#DDD0C0] px-3 py-1 text-xs font-medium text-[#4B3834] hover:bg-[#FAF7F2]"
                >
                  Configure Table
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      {(showAddModal || editingTable) && (
        <TableFormModal
          initialTable={editingTable}
          zones={zones}
          nextIndex={tables.length + 1}
          onClose={() => {
            setShowAddModal(false);
            setEditingTable(null);
          }}
          onSave={async (payload, tableId) => {
            if (tableId) {
              await onUpdateTable(tableId, payload);
            } else {
              await onAddTable(payload);
            }
          }}
        />
      )}
    </div>
  );
}

interface TableFormModalProps {
  initialTable: VenueTable | null;
  zones: VenueZone[];
  nextIndex: number;
  onClose: () => void;
  onSave: (payload: TableUpsertInput, tableId?: string) => Promise<void>;
}

function TableFormModal({
  initialTable,
  zones,
  nextIndex,
  onClose,
  onSave,
}: TableFormModalProps) {
  const [label, setLabel] = useState(
    initialTable?.label ?? `TABLE-${String(nextIndex).padStart(2, "0")}`
  );
  const [capacity, setCapacity] = useState(initialTable?.capacity ?? 10);
  const [shape, setShape] = useState<TableShape>(initialTable?.shape ?? "round");
  const [x, setX] = useState(initialTable?.x ?? 200);
  const [y, setY] = useState(initialTable?.y ?? 200);
  const [zoneId, setZoneId] = useState(initialTable?.zone_id ?? "");
  const [accessible, setAccessible] = useState(
    initialTable?.is_wheelchair_accessible ?? false
  );
  const [warm, setWarm] = useState(initialTable?.is_warm_comfort ?? true);
  const [draughtFree, setDraughtFree] = useState(
    initialTable?.away_from_draughts ?? true
  );
  const [vipPriority, setVipPriority] = useState(initialTable?.vip_priority ?? 0);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await onSave(
        {
          label,
          capacity: Number(capacity),
          shape,
          x: Number(x),
          y: Number(y),
          zone_id: zoneId || null,
          is_wheelchair_accessible: accessible,
          is_warm_comfort: warm,
          away_from_draughts: draughtFree,
          vip_priority: Number(vipPriority),
        },
        initialTable?.table_id
      );
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save table");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="table-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#2B1D1B]/45 p-4"
    >
      <div className="w-full max-w-lg rounded-2xl border border-[#E7DDD0] bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-[#EFE7DC] pb-4">
          <h2 id="table-modal-title" className="text-lg font-semibold text-[#2B1D1B]">
            {initialTable ? `Configure ${initialTable.label}` : "Add Venue Table"}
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

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                Label
              </label>
              <input
                type="text"
                required
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                Capacity (1–24)
              </label>
              <input
                type="number"
                min={1}
                max={24}
                required
                value={capacity}
                onChange={(e) => setCapacity(Number(e.target.value))}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                Shape
              </label>
              <select
                value={shape}
                onChange={(e) => setShape(e.target.value as TableShape)}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              >
                <option value="round">Round</option>
                <option value="rect">Rectangular</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                X Coordinate
              </label>
              <input
                type="number"
                min={0}
                max={5000}
                value={x}
                onChange={(e) => setX(Number(e.target.value))}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                Y Coordinate
              </label>
              <input
                type="number"
                min={0}
                max={5000}
                value={y}
                onChange={(e) => setY(Number(e.target.value))}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                VIP Priority (0–10)
              </label>
              <input
                type="number"
                min={0}
                max={10}
                value={vipPriority}
                onChange={(e) => setVipPriority(Number(e.target.value))}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              />
            </div>
          </div>

          {zones.length > 0 && (
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
                Venue Zone
              </label>
              <select
                value={zoneId}
                onChange={(e) => setZoneId(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              >
                <option value="">No zone</option>
                {zones.map((z) => (
                  <option key={z.zone_id} value={z.zone_id}>
                    {z.name}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <label className="flex items-center gap-2 rounded-lg border border-[#E7DDD0] bg-[#FAF7F2]/70 px-3 py-2 text-xs font-medium text-[#2B1D1B]">
              <input
                type="checkbox"
                checked={accessible}
                onChange={(e) => setAccessible(e.target.checked)}
                className="h-3.5 w-3.5 accent-[#6D1D3A]"
              />
              Wheelchair OK
            </label>
            <label className="flex items-center gap-2 rounded-lg border border-[#E7DDD0] bg-[#FAF7F2]/70 px-3 py-2 text-xs font-medium text-[#2B1D1B]">
              <input
                type="checkbox"
                checked={warm}
                onChange={(e) => setWarm(e.target.checked)}
                className="h-3.5 w-3.5 accent-[#6D1D3A]"
              />
              Warm Comfort
            </label>
            <label className="flex items-center gap-2 rounded-lg border border-[#E7DDD0] bg-[#FAF7F2]/70 px-3 py-2 text-xs font-medium text-[#2B1D1B]">
              <input
                type="checkbox"
                checked={draughtFree}
                onChange={(e) => setDraughtFree(e.target.checked)}
                className="h-3.5 w-3.5 accent-[#6D1D3A]"
              />
              Draught-Free
            </label>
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
              {submitting ? "Saving..." : "Save Table"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
