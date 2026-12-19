import { useCallback, useEffect, useState } from "react";
import {
  activatePlan,
  comparePlans,
  getPlanDetail,
  listPlans,
  moveGuestInPlan,
  optimizePlan,
  setAssignmentLock,
} from "../../api/client";
import type {
  DiagnosticItem,
  EventWorkspace,
  Guest,
  OptimizePlanRequest,
  PlanComparisonResponse,
  PlanDetailResponse,
  PlanStatus,
  SeatAssignment,
  SeatingPlan,
} from "../../types/domain";
import { GuestAssignmentInspector } from "./GuestAssignmentInspector";
import { MoveGuestModal } from "./MoveGuestModal";
import { OptimizerControlsPanel } from "./OptimizerControlsPanel";
import { PlanComparisonPanel } from "./PlanComparisonPanel";
import { SeatingOverviewCards } from "./SeatingOverviewCards";
import { SeatingTablesGrid } from "./SeatingTablesGrid";

interface SeatingPlanTabProps {
  workspace: EventWorkspace;
  onWorkspaceUpdated: () => Promise<void>;
}

interface FailedOptimizationState {
  status: PlanStatus;
  diagnostics: DiagnosticItem[];
  executionTimeMs: number;
}

export function SeatingPlanTab({
  workspace,
  onWorkspaceUpdated,
}: SeatingPlanTabProps) {
  const eventId = workspace.event.event_id;
  const activePlanId = workspace.event.active_plan_id;

  const [plans, setPlans] = useState<SeatingPlan[]>([]);
  const [inspectedPlanId, setInspectedPlanId] = useState<string | null>(activePlanId);
  const [planDetail, setPlanDetail] = useState<PlanDetailResponse | null>(null);
  const [comparison, setComparison] = useState<PlanComparisonResponse | null>(null);
  const [baselinePlanId, setBaselinePlanId] = useState<string>("");

  const [loadingPlan, setLoadingPlan] = useState(false);
  const [optimizing, setOptimizing] = useState(false);
  const [loadingComparison, setLoadingComparison] = useState(false);
  const [activating, setActivating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [failedOptimization, setFailedOptimization] =
    useState<FailedOptimizationState | null>(null);

  const [selectedGuestId, setSelectedGuestId] = useState<string | null>(null);
  const [moveTarget, setMoveTarget] = useState<{
    guest: Guest;
    assignment: SeatAssignment;
  } | null>(null);

  const loadPlansAndDetail = useCallback(
    async (targetPlanId: string | null) => {
      setLoadingPlan(true);
      setError(null);
      try {
        const plansPage = await listPlans(eventId, 50);
        setPlans(plansPage.items);

        const effectiveId =
          targetPlanId && plansPage.items.some((p) => p.plan_id === targetPlanId)
            ? targetPlanId
            : activePlanId && plansPage.items.some((p) => p.plan_id === activePlanId)
              ? activePlanId
              : plansPage.items[plansPage.items.length - 1]?.plan_id ?? null;

        setInspectedPlanId(effectiveId);
        if (effectiveId) {
          const detail = await getPlanDetail(eventId, effectiveId);
          setPlanDetail(detail);
          setBaselinePlanId(
            effectiveId !== activePlanId && activePlanId ? activePlanId : ""
          );
        } else {
          setPlanDetail(null);
          setBaselinePlanId("");
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load seating plans");
      } finally {
        setLoadingPlan(false);
      }
    },
    [eventId, activePlanId]
  );

  useEffect(() => {
    setSelectedGuestId(null);
    setFailedOptimization(null);
    void loadPlansAndDetail(activePlanId);
  }, [eventId, activePlanId, loadPlansAndDetail]);

  const loadComparison = useCallback(
    async (candidateId: string, baseId: string) => {
      setLoadingComparison(true);
      try {
        const cmp = await comparePlans(eventId, candidateId, baseId || null);
        setComparison(cmp);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to compare plans");
      } finally {
        setLoadingComparison(false);
      }
    },
    [eventId]
  );

  useEffect(() => {
    if (!planDetail) {
      setComparison(null);
      return;
    }
    const inspectedId = planDetail.plan.plan_id;
    const isInspectedActive = inspectedId === activePlanId;
    const validBaseline =
      baselinePlanId && baselinePlanId !== inspectedId ? baselinePlanId : "";

    // Only compare when inspecting a non-active candidate plan OR when user
    // explicitly picks another saved plan to compare against the active plan.
    if (!isInspectedActive || validBaseline) {
      void loadComparison(inspectedId, validBaseline);
    } else {
      setComparison(null);
    }
  }, [planDetail, activePlanId, baselinePlanId, loadComparison]);

  const handleSelectPlan = async (planId: string) => {
    setFailedOptimization(null);
    setInspectedPlanId(planId);
    setLoadingPlan(true);
    setError(null);
    try {
      const detail = await getPlanDetail(eventId, planId);
      setPlanDetail(detail);
      if (planId === activePlanId) {
        // Selecting the active plan clears any candidate baseline comparison
        setBaselinePlanId("");
        setComparison(null);
      } else {
        // Selecting a candidate automatically compares it against the active plan
        setBaselinePlanId(activePlanId ?? "");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load plan details");
    } finally {
      setLoadingPlan(false);
    }
  };

  const handleRunOptimize = async (payload: OptimizePlanRequest) => {
    setOptimizing(true);
    setError(null);
    setFailedOptimization(null);
    try {
      const result = await optimizePlan(eventId, payload);
      if (result.status !== "optimal" && result.status !== "feasible") {
        setFailedOptimization({
          status: result.status,
          diagnostics: result.diagnostics,
          executionTimeMs: result.summary.execution_time_ms,
        });
        return;
      }

      if (result.plan) {
        await loadPlansAndDetail(result.plan.plan_id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Optimization request failed");
    } finally {
      setOptimizing(false);
    }
  };

  const handleActivatePlan = async () => {
    if (!planDetail) return;
    setActivating(true);
    setError(null);
    try {
      await activatePlan(eventId, planDetail.plan.plan_id);
      setBaselinePlanId("");
      setComparison(null);
      await onWorkspaceUpdated();
      await loadPlansAndDetail(planDetail.plan.plan_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to activate plan");
    } finally {
      setActivating(false);
    }
  };

  const handleMoveGuest = async (
    guestId: string,
    targetTableId: string,
    lockAfterMove: boolean | null
  ) => {
    if (!planDetail) return;
    const updated = await moveGuestInPlan(eventId, planDetail.plan.plan_id, {
      guest_id: guestId,
      target_table_id: targetTableId,
      lock_after_move: lockAfterMove,
      ...(planDetail.plan.revision !== undefined
        ? { expected_revision: planDetail.plan.revision }
        : {}),
    });
    setPlanDetail(updated);
    setPlans((prev) =>
      prev.map((p) => (p.plan_id === updated.plan.plan_id ? updated.plan : p))
    );
    if (planDetail.plan.plan_id === activePlanId) {
      await onWorkspaceUpdated();
    }
  };

  const handleToggleLock = async (guestId: string, nextLocked: boolean) => {
    if (!planDetail) return;
    setError(null);
    try {
      await setAssignmentLock(
        eventId,
        planDetail.plan.plan_id,
        guestId,
        nextLocked,
        planDetail.plan.revision
      );
      const refreshed = await getPlanDetail(eventId, planDetail.plan.plan_id);
      setPlanDetail(refreshed);
      if (planDetail.plan.plan_id === activePlanId) {
        await onWorkspaceUpdated();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update seat lock");
    }
  };

  const isInspectedActive =
    Boolean(planDetail) && planDetail?.plan.plan_id === activePlanId;
  const validBaselineForPanel =
    planDetail && baselinePlanId && baselinePlanId !== planDetail.plan.plan_id
      ? baselinePlanId
      : "";
  const showComparisonPanel =
    Boolean(planDetail) && (!isInspectedActive || Boolean(validBaselineForPanel));
  const otherPlans = planDetail
    ? plans.filter((p) => p.plan_id !== planDetail.plan.plan_id)
    : [];

  return (
    <div className="space-y-6">
      <OptimizerControlsPanel
        plans={plans}
        activePlanId={activePlanId}
        currentAssignments={planDetail?.assignments ?? []}
        guests={workspace.guests}
        tables={workspace.tables}
        isOptimizing={optimizing}
        onRunOptimize={handleRunOptimize}
      />

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {error}
        </div>
      )}

      {failedOptimization && (
        <section
          role="alert"
          aria-label="Optimization failure diagnostics"
          className="rounded-xl border border-rose-300 bg-rose-50 p-5 text-rose-900 shadow-sm"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-semibold">
              Optimization did not produce a valid seating plan (
              {failedOptimization.status.toUpperCase()})
            </h3>
            <span className="text-xs font-medium">
              {failedOptimization.executionTimeMs.toFixed(1)} ms · Active plan unchanged
            </span>
          </div>
          {failedOptimization.diagnostics.length > 0 ? (
            <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm">
              {failedOptimization.diagnostics.map((d, idx) => (
                <li key={`${d.code}-${idx}`}>
                  <span className="font-semibold">{d.code}:</span> {d.message}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-sm">
              The solver stopped with status <code>{failedOptimization.status}</code>.
            </p>
          )}
        </section>
      )}

      {plans.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E7DDD0] bg-white px-5 py-3 shadow-sm">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="text-xs font-semibold uppercase tracking-wide text-[#6B544F]">
              Saved Seating Plans ({plans.length})
            </span>
            {activePlanId === null && (
              <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-800">
                No active plan yet — approve a plan to activate
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {plans.length > 1 && (
              <select
                aria-label="Select seating plan version"
                value={inspectedPlanId ?? ""}
                onChange={(e) => void handleSelectPlan(e.target.value)}
                className="rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3 py-1.5 text-sm font-medium text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              >
                {plans.map((p) => (
                  <option key={p.plan_id} value={p.plan_id}>
                    v{p.version} · {p.status} · {p.assignment_count} guests
                    {p.plan_id === activePlanId ? " [Active]" : " [Candidate]"}
                  </option>
                ))}
              </select>
            )}

            {isInspectedActive && otherPlans.length > 0 && !validBaselineForPanel && (
              <select
                aria-label="Compare active plan with another saved plan"
                value=""
                onChange={(e) => setBaselinePlanId(e.target.value)}
                className="rounded-lg border border-[#DDD0C0] bg-white px-3 py-1.5 text-xs font-medium text-[#4B3834] focus:border-[#6D1D3A] focus:outline-none"
              >
                <option value="">Compare active plan with...</option>
                {otherPlans.map((p) => (
                  <option key={p.plan_id} value={p.plan_id}>
                    v{p.version} ({p.status})
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>
      )}

      {loadingPlan && !planDetail && (
        <div className="rounded-xl border border-[#E7DDD0] bg-white p-10 text-center text-sm text-[#6B544F]">
          Loading seating plan...
        </div>
      )}

      {!loadingPlan && !planDetail && (
        <div className="rounded-xl border border-[#E7DDD0] bg-white p-10 text-center shadow-sm">
          <h3 className="text-lg font-semibold text-[#2B1D1B]">
            No active seating plan yet
          </h3>
          <p className="mx-auto mt-1.5 max-w-lg text-sm text-[#6B544F]">
            Click <strong>Generate Seating Plan</strong> above to run the OR-Tools CP-SAT optimizer on your confirmed guests. You can review the generated plan before approving and activating it.
          </p>
        </div>
      )}

      {planDetail && planDetail.summary && (
        <>
          {showComparisonPanel && (
            <PlanComparisonPanel
              inspectedPlan={planDetail.plan}
              activePlanId={activePlanId}
              baselinePlans={plans}
              selectedBaselineId={validBaselineForPanel}
              comparison={comparison}
              loading={loadingComparison}
              activating={activating}
              isInspectedActive={isInspectedActive}
              onSelectBaseline={(id) => setBaselinePlanId(id)}
              onActivatePlan={handleActivatePlan}
              onReturnToActive={
                activePlanId && activePlanId !== planDetail.plan.plan_id
                  ? () => void handleSelectPlan(activePlanId)
                  : undefined
              }
            />
          )}

          <SeatingOverviewCards
            plan={planDetail.plan}
            summary={planDetail.summary}
            isActivePlan={isInspectedActive}
          />

          <GuestAssignmentInspector
            guests={workspace.guests}
            tables={workspace.tables}
            assignments={planDetail.assignments}
            selectedGuestId={selectedGuestId}
            onSelectGuest={setSelectedGuestId}
            onRequestMoveGuest={(guest, assignment) =>
              setMoveTarget({ guest, assignment })
            }
            onToggleLock={handleToggleLock}
          />

          <SeatingTablesGrid
            tables={workspace.tables}
            zones={workspace.event.zones}
            guests={workspace.guests}
            assignments={planDetail.assignments}
            tableOccupancies={planDetail.summary.table_occupancies}
            onInspectGuest={setSelectedGuestId}
            onRequestMoveGuest={(guest, assignment) =>
              setMoveTarget({ guest, assignment })
            }
            onToggleLock={handleToggleLock}
          />
        </>
      )}

      {moveTarget && planDetail && (
        <MoveGuestModal
          guest={moveTarget.guest}
          currentAssignment={moveTarget.assignment}
          tables={workspace.tables}
          allAssignments={planDetail.assignments}
          onClose={() => setMoveTarget(null)}
          onMove={handleMoveGuest}
        />
      )}
    </div>
  );
}
