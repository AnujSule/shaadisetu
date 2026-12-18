import type { PlanComparisonResponse, SeatingPlan } from "../../types/domain";

interface PlanComparisonPanelProps {
  inspectedPlan: SeatingPlan;
  activePlanId: string | null;
  baselinePlans: SeatingPlan[];
  selectedBaselineId: string;
  comparison: PlanComparisonResponse | null;
  loading: boolean;
  activating: boolean;
  isInspectedActive: boolean;
  onSelectBaseline: (baselineId: string) => void;
  onActivatePlan: () => Promise<void>;
  onReturnToActive?: () => void;
}

export function PlanComparisonPanel({
  inspectedPlan,
  activePlanId,
  baselinePlans,
  selectedBaselineId,
  comparison,
  loading,
  activating,
  isInspectedActive,
  onSelectBaseline,
  onActivatePlan,
  onReturnToActive,
}: PlanComparisonPanelProps) {
  const otherPlans = baselinePlans.filter(
    (p) => p.plan_id !== inspectedPlan.plan_id
  );
  const isEligibleToActivate =
    !isInspectedActive &&
    (inspectedPlan.status === "optimal" || inspectedPlan.status === "feasible");
  const isInitialPlanReview = !isInspectedActive && activePlanId === null;

  const eyebrow = isInspectedActive
    ? "Active Plan Comparison"
    : isInitialPlanReview
      ? "Initial Plan Review & Approval"
      : "Candidate Review & Approval";

  const heading = isInspectedActive
    ? `Active Plan v${inspectedPlan.version} (${inspectedPlan.status})`
    : isInitialPlanReview
      ? `Reviewing Initial Plan v${inspectedPlan.version} (${inspectedPlan.status})`
      : `Reviewing Candidate Plan v${inspectedPlan.version} (${inspectedPlan.status})`;

  const validSelectedBaseline = otherPlans.some(
    (p) => p.plan_id === selectedBaselineId
  )
    ? selectedBaselineId
    : "";

  return (
    <section
      aria-label="Plan comparison and approval"
      className="rounded-xl border border-[#D8B4C2] bg-white p-5 shadow-sm"
    >
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#EFE7DC] pb-4">
        <div>
          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#6D1D3A]">
            {eyebrow}
          </span>
          <h3 className="mt-0.5 text-lg font-semibold text-[#2B1D1B]">{heading}</h3>
          {isInitialPlanReview && (
            <p className="mt-1 text-xs text-[#6B544F]">
              No active seating plan exists yet. Review the assignments below and approve to make this plan active.
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {otherPlans.length > 0 && (
            <select
              aria-label="Baseline plan for comparison"
              value={validSelectedBaseline}
              onChange={(e) => onSelectBaseline(e.target.value)}
              className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3 py-2 text-xs font-medium text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
            >
              <option value="">
                {isInspectedActive ? "Close comparison" : "No baseline selected"}
              </option>
              {otherPlans.map((p) => (
                <option key={p.plan_id} value={p.plan_id}>
                  Compare vs v{p.version} ({p.status})
                  {p.plan_id === activePlanId ? " [Active]" : ""}
                </option>
              ))}
            </select>
          )}

          {!isInspectedActive && onReturnToActive && (
            <button
              type="button"
              onClick={onReturnToActive}
              className="rounded-lg border border-[#DDD0C0] bg-white px-3.5 py-2 text-xs font-medium text-[#4B3834] hover:bg-[#FAF7F2]"
            >
              View Active Plan
            </button>
          )}

          {isEligibleToActivate && (
            <button
              type="button"
              disabled={activating}
              onClick={() => void onActivatePlan()}
              className="rounded-lg bg-[#6D1D3A] px-4 py-2 text-sm font-medium text-white hover:bg-[#56142C] disabled:opacity-60"
            >
              {activating ? "Activating..." : "Approve & Activate Plan"}
            </button>
          )}
        </div>
      </div>

      {loading && (
        <p className="mt-4 text-sm text-[#6B544F]">
          Computing server-side plan comparison...
        </p>
      )}

      {!loading && comparison && (
        <div className="mt-4 space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded-lg border border-[#EFE7DC] bg-[#FAF7F2] p-3">
              <p className="text-[11px] font-semibold uppercase text-[#7A635E]">Changed</p>
              <p className="mt-1 text-xl font-semibold text-[#6D1D3A]">
                {comparison.changed_count}
              </p>
            </div>
            <div className="rounded-lg border border-[#EFE7DC] bg-[#FAF7F2] p-3">
              <p className="text-[11px] font-semibold uppercase text-[#7A635E]">Unchanged</p>
              <p className="mt-1 text-xl font-semibold text-emerald-800">
                {comparison.unchanged_count}
              </p>
            </div>
            <div className="rounded-lg border border-[#EFE7DC] bg-[#FAF7F2] p-3">
              <p className="text-[11px] font-semibold uppercase text-[#7A635E]">
                Newly Assigned
              </p>
              <p className="mt-1 text-xl font-semibold text-[#2B1D1B]">
                {comparison.newly_assigned_count}
              </p>
            </div>
            <div className="rounded-lg border border-[#EFE7DC] bg-[#FAF7F2] p-3">
              <p className="text-[11px] font-semibold uppercase text-[#7A635E]">
                Removed / Declined
              </p>
              <p className="mt-1 text-xl font-semibold text-[#2B1D1B]">
                {comparison.removed_or_unconfirmed_count}
              </p>
            </div>
            <div className="rounded-lg border border-[#EFE7DC] bg-[#FAF7F2] p-3">
              <p className="text-[11px] font-semibold uppercase text-[#7A635E]">
                Unassigned Confirmed
              </p>
              <p className="mt-1 text-xl font-semibold text-[#2B1D1B]">
                {comparison.unassigned_confirmed_count}
              </p>
            </div>
            <div className="rounded-lg border border-[#EFE7DC] bg-[#FAF7F2] p-3">
              <p className="text-[11px] font-semibold uppercase text-[#7A635E]">
                Cohesion Change
              </p>
              <p className="mt-1 text-xl font-semibold text-[#2B1D1B]">
                {comparison.group_cohesion_delta_pct !== null
                  ? `${comparison.group_cohesion_delta_pct >= 0 ? "+" : ""}${comparison.group_cohesion_delta_pct.toFixed(1)}%`
                  : `${comparison.candidate_group_cohesion_pct.toFixed(1)}%`}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg border border-[#EFE7DC] p-3.5">
              <h4 className="text-xs font-semibold uppercase tracking-wide text-[#5A4540]">
                Guest Assignment Changes (
                {comparison.changed_count +
                  comparison.newly_assigned_count +
                  comparison.removed_or_unconfirmed_count}
                )
              </h4>
              {comparison.changed_count === 0 &&
              comparison.newly_assigned_count === 0 &&
              comparison.removed_or_unconfirmed_count === 0 ? (
                <p className="mt-2 text-xs text-[#7A635E]">
                  No assignment changes relative to baseline.
                </p>
              ) : (
                <ul className="mt-2 max-h-48 space-y-1.5 overflow-y-auto text-xs">
                  {comparison.changed_guests.map((item) => (
                    <li
                      key={`chg-${item.guest_id}`}
                      className="flex items-center justify-between gap-2 rounded bg-[#FAF7F2] px-2.5 py-1.5"
                    >
                      <span className="font-medium text-[#2B1D1B]">
                        {item.name}{" "}
                        <span className="text-[#7A635E]">({item.group_id})</span>
                      </span>
                      <span className="font-medium text-[#6D1D3A]">
                        {item.baseline_table_label} &rarr; {item.candidate_table_label}
                      </span>
                    </li>
                  ))}
                  {comparison.newly_assigned_guests.map((item) => (
                    <li
                      key={`new-${item.guest_id}`}
                      className="flex items-center justify-between gap-2 rounded bg-emerald-50/70 px-2.5 py-1.5"
                    >
                      <span className="font-medium text-[#2B1D1B]">{item.name}</span>
                      <span className="font-medium text-emerald-800">
                        + {item.candidate_table_label}
                      </span>
                    </li>
                  ))}
                  {comparison.removed_or_unconfirmed_guests.map((item) => (
                    <li
                      key={`rem-${item.guest_id}`}
                      className="flex items-center justify-between gap-2 rounded bg-rose-50/70 px-2.5 py-1.5"
                    >
                      <span className="font-medium text-[#2B1D1B]">{item.name}</span>
                      <span className="font-medium text-rose-700">
                        Removed from {item.baseline_table_label} ({item.rsvp_status})
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-lg border border-[#EFE7DC] p-3.5">
              <h4 className="text-xs font-semibold uppercase tracking-wide text-[#5A4540]">
                Table Occupancy Changes
              </h4>
              <div className="mt-2 max-h-48 space-y-1.5 overflow-y-auto text-xs">
                {comparison.table_occupancy_deltas
                  .filter((d) => d.delta !== 0 || d.candidate_count > 0)
                  .map((d) => (
                    <div
                      key={d.table_id}
                      className="flex items-center justify-between rounded bg-[#FAF7F2] px-2.5 py-1.5"
                    >
                      <span className="font-medium text-[#2B1D1B]">
                        {d.label} ({d.candidate_count}/{d.capacity})
                      </span>
                      <span
                        className={
                          d.delta > 0
                            ? "font-semibold text-emerald-700"
                            : d.delta < 0
                              ? "font-semibold text-amber-700"
                              : "text-[#7A635E]"
                        }
                      >
                        {d.baseline_count} &rarr; {d.candidate_count} (
                        {d.delta >= 0 ? `+${d.delta}` : d.delta})
                      </span>
                    </div>
                  ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
