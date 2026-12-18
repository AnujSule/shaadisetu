import type { PlanStatus, SeatingPlan, SeatingPlanSummary } from "../../types/domain";

interface SeatingOverviewCardsProps {
  plan: SeatingPlan | null;
  summary: SeatingPlanSummary;
  isActivePlan: boolean;
}

const STATUS_BADGE: Record<PlanStatus, string> = {
  optimal: "border-emerald-200 bg-emerald-50 text-emerald-800",
  feasible: "border-amber-200 bg-amber-50 text-amber-800",
  infeasible: "border-rose-200 bg-rose-50 text-rose-800",
  unknown: "border-orange-200 bg-orange-50 text-orange-800",
  model_invalid: "border-rose-300 bg-rose-100 text-rose-900",
};

export function SeatingOverviewCards({
  plan,
  summary,
  isActivePlan,
}: SeatingOverviewCardsProps) {
  return (
    <section aria-label="Seating plan metrics" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E7DDD0] bg-white px-5 py-3.5 shadow-sm">
        <div className="flex flex-wrap items-center gap-2.5">
          <span
            className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wide ${STATUS_BADGE[summary.solver_status]}`}
          >
            {summary.solver_status}
          </span>
          {plan && (
            <span className="text-sm font-semibold text-[#2B1D1B]">
              Plan v{plan.version} ({plan.trigger.replace("_", " ")})
            </span>
          )}
          <span
            className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
              isActivePlan
                ? "border-[#6D1D3A]/30 bg-[#F8EFF2] text-[#6D1D3A]"
                : "border-[#E5D3B3] bg-[#FBF6EC] text-[#8C6223]"
            }`}
          >
            {isActivePlan ? "Active Plan" : "Candidate Draft (Not Active)"}
          </span>
          {summary.optimality_proven && (
            <span className="text-xs text-emerald-700">Optimality proven</span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs text-[#6B544F]">
          <span>
            Execution time:{" "}
            <strong className="text-[#2B1D1B]">
              {summary.execution_time_ms.toFixed(1)} ms
            </strong>
          </span>
          {summary.objective_score !== null && (
            <span>
              Objective:{" "}
              <strong className="text-[#2B1D1B]">{summary.objective_score}</strong>
            </span>
          )}
          {summary.churn_count > 0 && (
            <span>
              Moved guests:{" "}
              <strong className="text-[#6D1D3A]">{summary.churn_count}</strong>
            </span>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-[#E7DDD0] bg-white p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-[#7A635E]">
            Confirmed Guests Seated
          </p>
          <p className="mt-1.5 text-2xl font-semibold text-[#2B1D1B]">
            {summary.assigned_guests} / {summary.total_confirmed_guests}
          </p>
          <p className="mt-1 text-xs text-[#6B544F]">
            Unassigned confirmed:{" "}
            <span
              className={
                summary.unassigned_guests > 0
                  ? "font-semibold text-rose-700"
                  : "font-medium text-emerald-700"
              }
            >
              {summary.unassigned_guests}
            </span>
          </p>
        </div>

        <div className="rounded-xl border border-[#E7DDD0] bg-white p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-[#7A635E]">
            Tables &amp; Seat Occupancy
          </p>
          <p className="mt-1.5 text-2xl font-semibold text-[#2B1D1B]">
            {summary.occupancy_pct.toFixed(1)}%
          </p>
          <p className="mt-1 text-xs text-[#6B544F]">
            {summary.tables_used} / {summary.total_tables} tables occupied ·{" "}
            {summary.total_available_seats} total seats
          </p>
        </div>

        <div className="rounded-xl border border-[#E7DDD0] bg-white p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-[#7A635E]">
            Group Cohesion
          </p>
          <p className="mt-1.5 text-2xl font-semibold text-[#2B1D1B]">
            {summary.group_cohesion_pct.toFixed(1)}%
          </p>
          <p className="mt-1 text-xs text-[#6B544F]">
            Group split count:{" "}
            <span className="font-medium text-[#2B1D1B]">
              {summary.group_split_count}
            </span>
          </p>
        </div>

        <div className="rounded-xl border border-[#E7DDD0] bg-white p-4 shadow-sm">
          <p className="text-xs font-semibold uppercase tracking-wider text-[#7A635E]">
            Elderly Comfort
          </p>
          <p className="mt-1.5 text-2xl font-semibold text-[#2B1D1B]">
            {summary.elderly_comfort_pct.toFixed(1)}%
          </p>
          <p className="mt-1 text-xs text-[#6B544F]">
            Warm &amp; draught-free seating adherence
          </p>
        </div>
      </div>
    </section>
  );
}
