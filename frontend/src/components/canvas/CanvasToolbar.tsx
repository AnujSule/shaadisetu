import type { FixtureKind, LayoutIssue } from "../../types/domain";
import { FIXTURE_KIND_ORDER, FIXTURE_STYLES } from "./fixtureStyles";
import type { CanvasMode } from "./VenueCanvas";

interface CanvasToolbarProps {
  mode: CanvasMode;
  fixtureKind: FixtureKind;
  snapToGrid: boolean;
  gridSize: number;
  colourByGroup: boolean;
  zoomPct: number;
  dirty: boolean;
  saving: boolean;
  canUndo: boolean;
  canRedo: boolean;
  nextUndoLabel: string | null;
  nextRedoLabel: string | null;
  issues: LayoutIssue[];
  onModeChange: (mode: CanvasMode) => void;
  onFixtureKindChange: (kind: FixtureKind) => void;
  onToggleSnap: () => void;
  onGridSizeChange: (size: number) => void;
  onToggleColourByGroup: () => void;
  onZoomIn: () => void;
  onZoomOut: () => void;
  onFit: () => void;
  onUndo: () => void;
  onRedo: () => void;
  onSave: () => void;
  onDiscard: () => void;
}

const BTN =
  "rounded-lg border border-[#DDD0C0] bg-white px-3 py-1.5 text-xs font-semibold text-[#3D2B27] hover:bg-[#FAF7F2] disabled:cursor-not-allowed disabled:opacity-45";
const BTN_ACTIVE =
  "rounded-lg border border-[#6D1D3A] bg-[#6D1D3A] px-3 py-1.5 text-xs font-semibold text-white";

export function CanvasToolbar({
  mode,
  fixtureKind,
  snapToGrid,
  gridSize,
  colourByGroup,
  zoomPct,
  dirty,
  saving,
  canUndo,
  canRedo,
  nextUndoLabel,
  nextRedoLabel,
  issues,
  onModeChange,
  onFixtureKindChange,
  onToggleSnap,
  onGridSizeChange,
  onToggleColourByGroup,
  onZoomIn,
  onZoomOut,
  onFit,
  onUndo,
  onRedo,
  onSave,
  onDiscard,
}: CanvasToolbarProps) {
  const errors = issues.filter((i) => i.severity === "error");
  const warnings = issues.filter((i) => i.severity === "warning");

  return (
    <div className="space-y-3 rounded-xl border border-[#E7DDD0] bg-white px-4 py-3 shadow-sm">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1.5" role="group" aria-label="Canvas tool">
          <button
            type="button"
            aria-pressed={mode === "select"}
            onClick={() => onModeChange("select")}
            className={mode === "select" ? BTN_ACTIVE : BTN}
          >
            Select &amp; Move
          </button>
          <button
            type="button"
            aria-pressed={mode === "add-table"}
            onClick={() => onModeChange("add-table")}
            className={mode === "add-table" ? BTN_ACTIVE : BTN}
          >
            + Add Table
          </button>
          <button
            type="button"
            aria-pressed={mode === "add-fixture"}
            onClick={() => onModeChange("add-fixture")}
            className={mode === "add-fixture" ? BTN_ACTIVE : BTN}
          >
            + Draw Fixture
          </button>
          {mode === "add-fixture" && (
            <select
              aria-label="Fixture type"
              value={fixtureKind}
              onChange={(e) => onFixtureKindChange(e.target.value as FixtureKind)}
              className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-2 py-1.5 text-xs font-medium text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
            >
              {FIXTURE_KIND_ORDER.map((kind) => (
                <option key={kind} value={kind}>
                  {FIXTURE_STYLES[kind].label}
                </option>
              ))}
            </select>
          )}
        </div>

        <span className="mx-1 h-5 w-px bg-[#E7DDD0]" aria-hidden />

        <button type="button" className={BTN} onClick={onZoomOut} aria-label="Zoom out">
          −
        </button>
        <span className="min-w-[3.2rem] text-center text-xs font-semibold text-[#6B544F]">
          {zoomPct}%
        </span>
        <button type="button" className={BTN} onClick={onZoomIn} aria-label="Zoom in">
          +
        </button>
        <button type="button" className={BTN} onClick={onFit}>
          Fit to Screen
        </button>

        <span className="mx-1 h-5 w-px bg-[#E7DDD0]" aria-hidden />

        <button
          type="button"
          aria-pressed={snapToGrid}
          onClick={onToggleSnap}
          className={snapToGrid ? BTN_ACTIVE : BTN}
        >
          Snap to Grid
        </button>
        <label className="flex items-center gap-1.5 text-xs font-medium text-[#6B544F]">
          Grid
          <select
            aria-label="Grid size"
            value={gridSize}
            onChange={(e) => onGridSizeChange(Number(e.target.value))}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-2 py-1 text-xs text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
          >
            {[5, 10, 25, 50, 100].map((size) => (
              <option key={size} value={size}>
                {size} cm
              </option>
            ))}
          </select>
        </label>

        <button
          type="button"
          aria-pressed={colourByGroup}
          onClick={onToggleColourByGroup}
          className={colourByGroup ? BTN_ACTIVE : BTN}
        >
          Colour by Family
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          className={BTN}
          disabled={!canUndo}
          onClick={onUndo}
          title={nextUndoLabel ? `Undo ${nextUndoLabel}` : "Nothing to undo"}
        >
          ↶ Undo
        </button>
        <button
          type="button"
          className={BTN}
          disabled={!canRedo}
          onClick={onRedo}
          title={nextRedoLabel ? `Redo ${nextRedoLabel}` : "Nothing to redo"}
        >
          ↷ Redo
        </button>

        <span className="mx-1 h-5 w-px bg-[#E7DDD0]" aria-hidden />

        <button
          type="button"
          onClick={onSave}
          disabled={!dirty || saving || errors.length > 0}
          className="rounded-lg bg-[#6D1D3A] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#56142C] disabled:cursor-not-allowed disabled:opacity-45"
        >
          {saving ? "Saving Layout..." : "Save Layout"}
        </button>
        <button type="button" className={BTN} disabled={!dirty || saving} onClick={onDiscard}>
          Discard Changes
        </button>

        {dirty && (
          <span
            role="status"
            className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-800"
          >
            Unsaved layout changes
          </span>
        )}
        {errors.length > 0 && (
          <span
            role="alert"
            className="rounded-full border border-rose-200 bg-rose-50 px-2.5 py-0.5 text-[11px] font-medium text-rose-800"
          >
            {errors.length} placement error{errors.length === 1 ? "" : "s"} — fix before saving
          </span>
        )}
        {errors.length === 0 && warnings.length > 0 && (
          <span className="rounded-full border border-[#E5D3B3] bg-[#FBF6EC] px-2.5 py-0.5 text-[11px] font-medium text-[#8C6223]">
            {warnings.length} layout warning{warnings.length === 1 ? "" : "s"}
          </span>
        )}
      </div>

      {errors.length > 0 && (
        <ul className="list-disc space-y-1 rounded-lg border border-rose-200 bg-rose-50 px-5 py-2.5 text-xs text-rose-900">
          {errors.slice(0, 5).map((issue, idx) => (
            <li key={`${issue.code}-${idx}`}>{issue.message}</li>
          ))}
          {errors.length > 5 && <li>+{errors.length - 5} more…</li>}
        </ul>
      )}
    </div>
  );
}
