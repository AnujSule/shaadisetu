import { useState } from "react";
import type {
  AssignmentLockInput,
  Guest,
  OptimizerWeights,
  OptimizePlanRequest,
  PlanTrigger,
  SeatAssignment,
  SeatingPlan,
  VenueTable,
} from "../../types/domain";

interface OptimizerControlsPanelProps {
  plans: SeatingPlan[];
  activePlanId: string | null;
  currentAssignments: SeatAssignment[];
  guests: Guest[];
  tables: VenueTable[];
  isOptimizing: boolean;
  onRunOptimize: (payload: OptimizePlanRequest) => Promise<void>;
}

const DEFAULT_WEIGHTS: OptimizerWeights = {
  group_split_weight: 100,
  elderly_comfort_weight: 35,
  occupancy_imbalance_weight: 10,
  side_cohesion_weight: 5,
  churn_weight: 80,
};

export function OptimizerControlsPanel({
  plans,
  activePlanId,
  currentAssignments,
  guests,
  tables,
  isOptimizing,
  onRunOptimize,
}: OptimizerControlsPanelProps) {
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [timeLimitSec, setTimeLimitSec] = useState(5);
  const [trigger, setTrigger] = useState<PlanTrigger>(
    activePlanId ? "late_rsvp" : "initial"
  );
  const [previousPlanId, setPreviousPlanId] = useState<string>(activePlanId ?? "");
  const [preserveLocked, setPreserveLocked] = useState(true);
  const [weights, setWeights] = useState<OptimizerWeights>(DEFAULT_WEIGHTS);

  const lockedAssignments = currentAssignments.filter((a) => a.is_locked);
  const guestMap = new Map(guests.map((g) => [g.guest_id, g.name]));
  const tableMap = new Map(tables.map((t) => [t.table_id, t.label]));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const lockedPayload: AssignmentLockInput[] = currentAssignments
      .filter((a) => a.is_locked)
      .map((a) => ({
        guest_id: a.guest_id,
        table_id: a.table_id,
        is_locked: preserveLocked,
      }));

    await onRunOptimize({
      time_limit_sec: timeLimitSec,
      trigger,
      previous_plan_id: previousPlanId || null,
      locked_assignments: lockedPayload,
      weights,
      persist: true,
      activate: false, // Always review candidate plan before activating
    });
  };

  return (
    <form
      onSubmit={(e) => void handleSubmit(e)}
      className="rounded-xl border border-[#E7DDD0] bg-white p-5 shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-[#2B1D1B]">
            Constraint-Based Seating Optimizer
          </h2>
          <p className="text-xs text-[#6B544F]">
            Generates a candidate seating plan for review without overwriting the active plan until approved.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3.5 py-2 text-xs font-medium text-[#4B3834] hover:bg-[#F1E8DC]"
          >
            {showAdvanced ? "Hide Solver Settings" : "Solver Settings"}
          </button>

          <button
            type="submit"
            disabled={isOptimizing}
            className="rounded-lg bg-[#6D1D3A] px-4 py-2 text-sm font-medium text-white hover:bg-[#56142C] disabled:opacity-60"
          >
            {isOptimizing ? "Running CP-SAT Optimizer..." : "Generate Seating Plan"}
          </button>
        </div>
      </div>

      {showAdvanced && (
        <div className="mt-5 space-y-4 border-t border-[#EFE7DC] pt-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label
                htmlFor="solver-time-limit"
                className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]"
              >
                Solver Time Limit (sec)
              </label>
              <input
                id="solver-time-limit"
                type="number"
                min={1}
                max={60}
                step={1}
                value={timeLimitSec}
                onChange={(e) => setTimeLimitSec(Number(e.target.value))}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="optimization-mode"
                className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]"
              >
                Optimization Mode
              </label>
              <select
                id="optimization-mode"
                value={trigger}
                onChange={(e) => setTrigger(e.target.value as PlanTrigger)}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              >
                <option value="initial">Initial Full Optimization</option>
                <option value="late_rsvp">Incremental / Late RSVP Update</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="previous-plan-select"
                className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]"
              >
                Previous Plan Reference
              </label>
              <select
                id="previous-plan-select"
                value={previousPlanId}
                onChange={(e) => setPreviousPlanId(e.target.value)}
                className="mt-1.5 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              >
                <option value="">None (use active plan if incremental)</option>
                {plans.map((p) => (
                  <option key={p.plan_id} value={p.plan_id}>
                    v{p.version} · {p.status} ({p.assignment_count} seated)
                    {p.plan_id === activePlanId ? " [Active]" : ""}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {(
              [
                ["group_split_weight", "Group Cohesion"],
                ["elderly_comfort_weight", "Elderly Comfort"],
                ["occupancy_imbalance_weight", "Table Balance"],
                ["side_cohesion_weight", "Side Cohesion"],
                ["churn_weight", "Move Penalty"],
              ] as const
            ).map(([key, label]) => (
              <div key={key}>
                <label
                  htmlFor={`weight-${key}`}
                  className="block text-[11px] font-semibold uppercase tracking-wide text-[#6B544F]"
                >
                  {label}
                </label>
                <input
                  id={`weight-${key}`}
                  type="number"
                  min={0}
                  max={10000}
                  value={weights[key]}
                  onChange={(e) =>
                    setWeights((prev) => ({
                      ...prev,
                      [key]: Math.max(0, Number(e.target.value)),
                    }))
                  }
                  className="mt-1 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2]/60 px-2.5 py-1.5 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
                />
              </div>
            ))}
          </div>

          <div className="rounded-lg border border-[#EFE7DC] bg-[#FAF7F2]/70 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-[#3D2B27]">
                Locked Assignments ({lockedAssignments.length})
              </span>
              <label className="flex items-center gap-2 text-xs text-[#5A4540]">
                <input
                  type="checkbox"
                  checked={preserveLocked}
                  onChange={(e) => setPreserveLocked(e.target.checked)}
                  className="h-3.5 w-3.5 accent-[#6D1D3A]"
                />
                Respect existing locked seats in this run
              </label>
            </div>
            {lockedAssignments.length > 0 ? (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {lockedAssignments.slice(0, 12).map((a) => (
                  <span
                    key={a.guest_id}
                    className="rounded border border-[#D8B4C2] bg-[#F8EFF2] px-2 py-0.5 text-[11px] text-[#6D1D3A]"
                  >
                    {guestMap.get(a.guest_id) ?? a.guest_id} &rarr;{" "}
                    {tableMap.get(a.table_id) ?? a.table_id}
                  </span>
                ))}
                {lockedAssignments.length > 12 && (
                  <span className="text-[11px] text-[#6B544F]">
                    +{lockedAssignments.length - 12} more
                  </span>
                )}
              </div>
            ) : (
              <p className="mt-1 text-xs text-[#7A635E]">
                No locked seats in the inspected plan. Lock individual seats on any table card below.
              </p>
            )}
          </div>
        </div>
      )}
    </form>
  );
}
