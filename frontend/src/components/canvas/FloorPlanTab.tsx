import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  activatePlan,
  assignSeat,
  comparePlans,
  createLayoutSnapshot,
  deleteLayoutSnapshot,
  deleteTable,
  getPlanDetail,
  getVenueLayout,
  listLayoutSnapshots,
  listPlans,
  optimizePlan,
  putTables,
  putVenueLayout,
  restoreLayoutSnapshot,
} from "../../api/client";
import type {
  EventWorkspace,
  FixtureKind,
  Guest,
  OptimizePlanRequest,
  PlanDetailResponse,
  SeatAssignment,
  SeatingPlan,
  VenueFixture,
  VenueLayout,
  VenueLayoutSnapshot,
  VenueTable,
} from "../../types/domain";
import { OptimizerControlsPanel } from "../seating/OptimizerControlsPanel";
import { SeatingOverviewCards } from "../seating/SeatingOverviewCards";
import { CanvasToolbar } from "./CanvasToolbar";
import { FIXTURE_DEFAULT_SIZE, FIXTURE_STYLES } from "./fixtureStyles";
import { clampTableCentre, defaultTableFootprint, snap } from "./geometry";
import { LayoutSnapshotsPanel } from "./LayoutSnapshotsPanel";
import { TableInspector, type TableGeometryPatch } from "./TableInspector";
import { UnassignedGuestsPanel } from "./UnassignedGuestsPanel";
import { useUndoRedo } from "./useUndoRedo";
import {
  VenueCanvas,
  type CanvasMode,
  type ChairHit,
  type TableMove,
  type VenueCanvasHandle,
} from "./VenueCanvas";
import { validateDraftLayout } from "./validateLayout";

interface FloorPlanTabProps {
  workspace: EventWorkspace;
  onWorkspaceUpdated: () => Promise<void>;
}

interface Draft {
  venueWidth: number;
  venueHeight: number;
  gridSize: number;
  fixtures: VenueFixture[];
  tables: VenueTable[];
}

type SidePanel = "guests" | "table" | "layouts";

function draftFromLayout(layout: VenueLayout): Draft {
  return {
    venueWidth: layout.venue_width,
    venueHeight: layout.venue_height,
    gridSize: layout.grid_size,
    fixtures: layout.fixtures.map((f) => ({ ...f })),
    tables: layout.tables.map((t) => ({ ...t })),
  };
}

function tableToUpsert(table: VenueTable) {
  return {
    table_id: table.table_id,
    label: table.label,
    capacity: table.capacity,
    shape: table.shape,
    x: table.x,
    y: table.y,
    width: table.width,
    height: table.height,
    rotation_deg: table.rotation_deg,
    purpose: table.purpose,
    zone_id: table.zone_id,
    is_wheelchair_accessible: table.is_wheelchair_accessible,
    is_warm_comfort: table.is_warm_comfort,
    away_from_draughts: table.away_from_draughts,
    vip_priority: table.vip_priority,
  };
}

/** Everything the layout PUT persists, used to detect unsaved changes. */
function geometrySignature(draft: Draft): string {
  return JSON.stringify({
    w: draft.venueWidth,
    h: draft.venueHeight,
    g: draft.gridSize,
    f: draft.fixtures.map((f) => [
      f.fixture_id,
      f.kind,
      f.label,
      f.x,
      f.y,
      f.width,
      f.height,
      f.rotation_deg,
      f.is_blocking,
    ]),
    t: [...draft.tables]
      .sort((a, b) => a.table_id.localeCompare(b.table_id))
      .map((t) => [
        t.table_id,
        t.label,
        t.capacity,
        t.shape,
        t.purpose,
        t.x,
        t.y,
        t.width,
        t.height,
        t.rotation_deg,
        t.zone_id,
        t.is_wheelchair_accessible,
        t.is_warm_comfort,
        t.away_from_draughts,
        t.vip_priority,
      ]),
  });
}

export function FloorPlanTab({ workspace, onWorkspaceUpdated }: FloorPlanTabProps) {
  const eventId = workspace.event.event_id;
  const activePlanId = workspace.event.active_plan_id;

  const [layout, setLayout] = useState<VenueLayout | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [savedSignature, setSavedSignature] = useState<string>("");
  const [snapshots, setSnapshots] = useState<VenueLayoutSnapshot[]>([]);

  const [plans, setPlans] = useState<SeatingPlan[]>([]);
  const [planDetail, setPlanDetail] = useState<PlanDetailResponse | null>(null);
  const [changedGuestIds, setChangedGuestIds] = useState<Set<string>>(new Set());
  const [highlightChanges, setHighlightChanges] = useState(true);

  const [mode, setMode] = useState<CanvasMode>("select");
  const [fixtureKind, setFixtureKind] = useState<FixtureKind>("obstacle");
  const [snapToGrid, setSnapToGrid] = useState(true);
  const [colourByGroup, setColourByGroup] = useState(false);
  const [zoomPct, setZoomPct] = useState(50);
  const [sidePanel, setSidePanel] = useState<SidePanel>("guests");

  const [selectedTableIds, setSelectedTableIds] = useState<Set<string>>(new Set());
  const [selectedGuestId, setSelectedGuestId] = useState<string | null>(null);
  const [guestQuery, setGuestQuery] = useState("");

  const [dragging, setDragging] = useState<{ guestId: string } | null>(null);
  const [hoveredChair, setHoveredChair] = useState<ChairHit | null>(null);
  const [overUnassigned, setOverUnassigned] = useState(false);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [busy, setBusy] = useState(false);
  const [optimizing, setOptimizing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  const canvasRef = useRef<VenueCanvasHandle | null>(null);
  const unassignedPanelRef = useRef<HTMLDivElement | null>(null);
  const history = useUndoRedo();
  const clearHistory = history.clear;

  const guestById = useMemo(
    () => new Map(workspace.guests.map((g) => [g.guest_id, g])),
    [workspace.guests]
  );

  const conflictPartners = useMemo(() => {
    const map = new Map<string, Set<string>>();
    const add = (a: string, b: string) => {
      const bucket = map.get(a);
      if (bucket) bucket.add(b);
      else map.set(a, new Set([b]));
    };
    workspace.conflicts.forEach((conflict) => {
      add(conflict.guest_a_id, conflict.guest_b_id);
      add(conflict.guest_b_id, conflict.guest_a_id);
    });
    return map;
  }, [workspace.conflicts]);

  const assignmentByGuest = useMemo(() => {
    const map = new Map<string, SeatAssignment>();
    planDetail?.assignments.forEach((a) => map.set(a.guest_id, a));
    return map;
  }, [planDetail]);

  const seatedCounts = useMemo(() => {
    const counts = new Map<string, number>();
    assignmentByGuest.forEach((a) => {
      counts.set(a.table_id, (counts.get(a.table_id) ?? 0) + 1);
    });
    return counts;
  }, [assignmentByGuest]);

  const unassignedGuests = useMemo<Guest[]>(() => {
    if (!planDetail) return [];
    return workspace.guests
      .filter((g) => g.rsvp_status === "confirmed" && !assignmentByGuest.has(g.guest_id))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [workspace.guests, assignmentByGuest, planDetail]);

  const matchedGuestIds = useMemo(() => {
    const needle = guestQuery.trim().toLowerCase();
    if (!needle) return new Set<string>();
    return new Set(
      workspace.guests
        .filter(
          (g) =>
            g.name.toLowerCase().includes(needle) ||
            g.group_id.toLowerCase().includes(needle)
        )
        .map((g) => g.guest_id)
    );
  }, [guestQuery, workspace.guests]);

  const issues = useMemo(() => {
    if (!draft) return [];
    return validateDraftLayout({
      venueWidth: draft.venueWidth,
      venueHeight: draft.venueHeight,
      zones: workspace.event.zones,
      fixtures: draft.fixtures,
      tables: draft.tables,
    });
  }, [draft, workspace.event.zones]);

  const invalidTableIds = useMemo(() => {
    const ids = new Set<string>();
    issues
      .filter((i) => i.severity === "error")
      .forEach((i) => i.table_ids.forEach((id) => ids.add(id)));
    return ids;
  }, [issues]);

  const dirty = draft != null && geometrySignature(draft) !== savedSignature;

  // --- Loading -------------------------------------------------------------

  const loadLayout = useCallback(async () => {
    const fresh = await getVenueLayout(eventId);
    setLayout(fresh);
    const nextDraft = draftFromLayout(fresh);
    setDraft(nextDraft);
    setSavedSignature(geometrySignature(nextDraft));
    return fresh;
  }, [eventId]);

  const loadPlan = useCallback(
    async (planId: string | null) => {
      const page = await listPlans(eventId, 50);
      setPlans(page.items);
      const target =
        planId && page.items.some((p) => p.plan_id === planId)
          ? planId
          : activePlanId && page.items.some((p) => p.plan_id === activePlanId)
            ? activePlanId
            : (page.items[page.items.length - 1]?.plan_id ?? null);
      if (!target) {
        setPlanDetail(null);
        return;
      }
      setPlanDetail(await getPlanDetail(eventId, target));
    },
    [eventId, activePlanId]
  );

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    clearHistory();
    (async () => {
      try {
        const [, , snaps] = await Promise.all([
          loadLayout(),
          loadPlan(activePlanId),
          listLayoutSnapshots(eventId),
        ]);
        if (!cancelled) setSnapshots(snaps.items);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load the floor plan");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [eventId, activePlanId, clearHistory, loadLayout, loadPlan]);

  // Highlight assignments that differ from the plan this candidate was built on.
  const inspectedPlan = planDetail?.plan ?? null;
  useEffect(() => {
    let cancelled = false;
    if (!inspectedPlan || !highlightChanges) {
      setChangedGuestIds(new Set());
      return;
    }
    const baseline =
      inspectedPlan.baseline_plan_id ??
      (inspectedPlan.plan_id === activePlanId ? null : activePlanId);
    if (!baseline || baseline === inspectedPlan.plan_id) {
      setChangedGuestIds(new Set());
      return;
    }
    (async () => {
      try {
        const diff = await comparePlans(eventId, inspectedPlan.plan_id, baseline);
        if (!cancelled) {
          setChangedGuestIds(new Set(diff.changed_guests.map((g) => g.guest_id)));
        }
      } catch {
        if (!cancelled) setChangedGuestIds(new Set());
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [inspectedPlan, highlightChanges, activePlanId, eventId]);

  // Guard against losing unsaved geometry on a browser navigation.
  useEffect(() => {
    if (!dirty) return undefined;
    const handler = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [dirty]);

  // --- Draft mutation ------------------------------------------------------

  const applyTables = useCallback((updater: (tables: VenueTable[]) => VenueTable[]) => {
    setDraft((prev) => (prev ? { ...prev, tables: updater(prev.tables) } : prev));
  }, []);

  const handleCommitTableMoves = useCallback(
    (moves: TableMove[]) => {
      if (!draft) return;
      const venueWidth = draft.venueWidth;
      const venueHeight = draft.venueHeight;
      const apply = (useTarget: boolean) => {
        applyTables((tables) =>
          tables.map((table) => {
            const move = moves.find((m) => m.tableId === table.table_id);
            if (!move) return table;
            const candidate = useTarget
              ? { ...table, x: move.toX, y: move.toY }
              : { ...table, x: move.fromX, y: move.fromY };
            const clamped = clampTableCentre(candidate, venueWidth, venueHeight);
            return { ...table, x: clamped.x, y: clamped.y };
          })
        );
      };
      apply(true);
      history.push({
        label: moves.length > 1 ? `move ${moves.length} tables` : "move table",
        undo: () => apply(false),
        redo: () => apply(true),
      });
    },
    [applyTables, draft, history]
  );

  const handlePatchTables = useCallback(
    (tableIds: string[], patch: TableGeometryPatch, label: string) => {
      if (!draft) return;
      const previous = new Map(
        draft.tables
          .filter((t) => tableIds.includes(t.table_id))
          .map((t) => [t.table_id, { ...t }])
      );
      const apply = (forward: boolean) => {
        applyTables((tables) =>
          tables.map((table) => {
            if (!tableIds.includes(table.table_id)) return table;
            if (!forward) return previous.get(table.table_id) ?? table;
            const next = { ...table, ...patch } as VenueTable;
            if (patch.capacity !== undefined && patch.width === undefined) {
              const footprint = defaultTableFootprint(next.shape, next.capacity);
              next.width = footprint.width;
              next.height = footprint.height;
            }
            return next;
          })
        );
      };
      apply(true);
      history.push({ label, undo: () => apply(false), redo: () => apply(true) });
    },
    [applyTables, draft, history]
  );

  const handlePlaceTable = useCallback(
    async (x: number, y: number) => {
      if (!draft) return;
      setBusy(true);
      setError(null);
      try {
        const taken = new Set(draft.tables.map((t) => t.label.toLowerCase()));
        let attempt = draft.tables.length + 1;
        let label = `T-${attempt}`;
        while (taken.has(label.toLowerCase())) {
          attempt += 1;
          label = `T-${attempt}`;
        }
        const footprint = defaultTableFootprint("round", 10);
        const created = await putTables(
          eventId,
          [
            {
              label,
              capacity: 10,
              shape: "round",
              x: snap(x, draft.gridSize, snapToGrid),
              y: snap(y, draft.gridSize, snapToGrid),
              width: footprint.width,
              height: footprint.height,
              rotation_deg: 0,
              purpose: "standard",
              zone_id: null,
              is_wheelchair_accessible: false,
              is_warm_comfort: true,
              away_from_draughts: true,
              vip_priority: 0,
            },
          ],
          false
        );
        const table = created[0];
        applyTables((tables) => [...tables, table]);
        setSelectedTableIds(new Set([table.table_id]));
        setSidePanel("table");
        setMode("select");
        setStatus(`Added ${table.label}.`);
        history.push({
          label: `add ${table.label}`,
          undo: async () => {
            await deleteTable(eventId, table.table_id);
            applyTables((tables) => tables.filter((t) => t.table_id !== table.table_id));
          },
          redo: async () => {
            const again = await putTables(eventId, [tableToUpsert(table)], false);
            applyTables((tables) => [...tables, again[0]]);
          },
        });
        await onWorkspaceUpdated();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not add a table");
      } finally {
        setBusy(false);
      }
    },
    [applyTables, draft, eventId, history, onWorkspaceUpdated, snapToGrid]
  );

  const handleDeleteTable = useCallback(
    async (tableId: string) => {
      if (!draft) return;
      const table = draft.tables.find((t) => t.table_id === tableId);
      if (!table) return;
      setBusy(true);
      setError(null);
      try {
        await deleteTable(eventId, tableId);
        applyTables((tables) => tables.filter((t) => t.table_id !== tableId));
        setSelectedTableIds(new Set());
        setStatus(`Removed ${table.label}.`);
        history.push({
          label: `remove ${table.label}`,
          undo: async () => {
            const restored = await putTables(eventId, [tableToUpsert(table)], false);
            applyTables((tables) => [...tables, restored[0]]);
          },
          redo: async () => {
            await deleteTable(eventId, table.table_id);
            applyTables((tables) => tables.filter((t) => t.table_id !== table.table_id));
          },
        });
        await onWorkspaceUpdated();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not remove the table");
      } finally {
        setBusy(false);
      }
    },
    [applyTables, draft, eventId, history, onWorkspaceUpdated]
  );

  const handleDrawFixture = useCallback(
    (x: number, y: number, width: number, height: number) => {
      if (!draft) return;
      const fallback = FIXTURE_DEFAULT_SIZE[fixtureKind] ?? { w: 160, h: 120 };
      const w = width > 20 ? width : fallback.w;
      const h = height > 20 ? height : fallback.h;
      const fixture: VenueFixture = {
        fixture_id: `fx_${fixtureKind}_${Date.now().toString(36)}`,
        kind: fixtureKind,
        label: FIXTURE_STYLES[fixtureKind].label,
        x: snap(x, draft.gridSize, snapToGrid),
        y: snap(y, draft.gridSize, snapToGrid),
        width: snap(w, draft.gridSize, snapToGrid),
        height: snap(h, draft.gridSize, snapToGrid),
        rotation_deg: 0,
        is_blocking: true,
        notes: null,
      };
      setDraft((prev) =>
        prev ? { ...prev, fixtures: [...prev.fixtures, fixture] } : prev
      );
      setMode("select");
      history.push({
        label: `add ${fixture.label}`,
        undo: () =>
          setDraft((prev) =>
            prev
              ? {
                  ...prev,
                  fixtures: prev.fixtures.filter(
                    (f) => f.fixture_id !== fixture.fixture_id
                  ),
                }
              : prev
          ),
        redo: () =>
          setDraft((prev) =>
            prev ? { ...prev, fixtures: [...prev.fixtures, fixture] } : prev
          ),
      });
    },
    [draft, fixtureKind, history, snapToGrid]
  );

  // --- Saving --------------------------------------------------------------

  const handleSaveLayout = useCallback(async () => {
    if (!draft) return;
    setSaving(true);
    setError(null);
    setStatus(null);
    try {
      const saved = await putVenueLayout(eventId, {
        venue_width: draft.venueWidth,
        venue_height: draft.venueHeight,
        grid_size: draft.gridSize,
        fixtures: draft.fixtures,
        ...(layout?.event_version !== undefined
          ? { expected_version: layout.event_version }
          : {}),
        tables: draft.tables.map((t) => ({
          table_id: t.table_id,
          x: t.x,
          y: t.y,
          width: t.width,
          height: t.height,
          rotation_deg: t.rotation_deg,
          shape: t.shape,
          purpose: t.purpose,
          zone_id: t.zone_id,
        })),
      });
      setLayout(saved);
      const nextDraft = draftFromLayout(saved);
      setDraft(nextDraft);
      setSavedSignature(geometrySignature(nextDraft));
      clearHistory();
      setStatus("Floor plan saved.");
      await onWorkspaceUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the floor plan");
    } finally {
      setSaving(false);
    }
  }, [clearHistory, draft, eventId, layout?.event_version, onWorkspaceUpdated]);

  const handleDiscard = useCallback(() => {
    if (!layout) return;
    const confirmed = window.confirm(
      "Discard your unsaved floor-plan changes and reload the last saved layout?"
    );
    if (!confirmed) return;
    const nextDraft = draftFromLayout(layout);
    setDraft(nextDraft);
    setSavedSignature(geometrySignature(nextDraft));
    clearHistory();
    setStatus("Reverted to the last saved floor plan.");
  }, [clearHistory, layout]);

  // --- Guest drag and drop -------------------------------------------------

  const applySeat = useCallback(
    async (guestId: string, tableId: string | null, seatIndex: number | null) => {
      if (!planDetail) return;
      const updated = await assignSeat(eventId, planDetail.plan.plan_id, {
        guest_id: guestId,
        target_table_id: tableId,
        target_seat_index: seatIndex,
        on_occupied: "swap",
        ...(planDetail.plan.revision !== undefined
          ? { expected_revision: planDetail.plan.revision }
          : {}),
      });
      setPlanDetail(updated);
      setPlans((prev) =>
        prev.map((p) => (p.plan_id === updated.plan.plan_id ? updated.plan : p))
      );
      if (updated.plan.plan_id === activePlanId) await onWorkspaceUpdated();
    },
    [activePlanId, eventId, onWorkspaceUpdated, planDetail]
  );

  const dropGuest = useCallback(
    async (guestId: string, tableId: string | null, seatIndex: number | null) => {
      const guest = guestById.get(guestId);
      const before = assignmentByGuest.get(guestId);
      const unchanged =
        before != null &&
        before.table_id === tableId &&
        (seatIndex === null || before.seat_index === seatIndex);
      if (unchanged || (before == null && tableId == null)) return;

      setBusy(true);
      setError(null);
      setStatus(null);
      try {
        await applySeat(guestId, tableId, seatIndex);
        setStatus(
          tableId
            ? `${guest?.name ?? "Guest"} reseated.`
            : `${guest?.name ?? "Guest"} moved to the unassigned list.`
        );
        history.push({
          label: `reseat ${guest?.name ?? "guest"}`,
          undo: () =>
            applySeat(
              guestId,
              before ? before.table_id : null,
              before ? before.seat_index : null
            ),
          redo: () => applySeat(guestId, tableId, seatIndex),
        });
      } catch (err) {
        setError(err instanceof Error ? err.message : "The server rejected that move");
      } finally {
        setBusy(false);
      }
    },
    [applySeat, assignmentByGuest, guestById, history]
  );

  const startGuestDrag = useCallback((guestId: string) => {
    setDragging({ guestId });
    setSelectedGuestId(guestId);
  }, []);

  useEffect(() => {
    if (!dragging) return undefined;
    const inUnassignedPanel = (clientX: number, clientY: number) => {
      const panel = unassignedPanelRef.current?.getBoundingClientRect();
      return Boolean(
        panel &&
          clientX >= panel.left &&
          clientX <= panel.right &&
          clientY >= panel.top &&
          clientY <= panel.bottom
      );
    };

    const handleMove = (event: PointerEvent) => {
      const inPanel = inUnassignedPanel(event.clientX, event.clientY);
      setOverUnassigned(inPanel);
      setHoveredChair(
        inPanel ? null : (canvasRef.current?.chairAt(event.clientX, event.clientY) ?? null)
      );
    };

    const handleUp = (event: PointerEvent) => {
      const guestId = dragging.guestId;
      const inPanel = inUnassignedPanel(event.clientX, event.clientY);
      const chair = inPanel
        ? null
        : (canvasRef.current?.chairAt(event.clientX, event.clientY) ?? null);
      const tableId =
        inPanel || chair
          ? null
          : (canvasRef.current?.tableAt(event.clientX, event.clientY) ?? null);

      setDragging(null);
      setHoveredChair(null);
      setOverUnassigned(false);

      if (inPanel) void dropGuest(guestId, null, null);
      else if (chair) void dropGuest(guestId, chair.tableId, chair.seatIndex);
      else if (tableId) void dropGuest(guestId, tableId, null);
    };

    window.addEventListener("pointermove", handleMove);
    window.addEventListener("pointerup", handleUp);
    return () => {
      window.removeEventListener("pointermove", handleMove);
      window.removeEventListener("pointerup", handleUp);
    };
  }, [dragging, dropGuest]);

  // --- Plan workflows ------------------------------------------------------

  const handleRunOptimize = async (payload: OptimizePlanRequest) => {
    setOptimizing(true);
    setError(null);
    setStatus(null);
    try {
      const result = await optimizePlan(eventId, payload);
      if (result.status !== "optimal" && result.status !== "feasible") {
        setError(
          `The optimizer returned ${result.status.toUpperCase()}: ${
            result.diagnostics[0]?.message ?? "no valid seating plan was produced."
          }`
        );
        return;
      }
      if (result.plan) {
        await loadPlan(result.plan.plan_id);
        setStatus(`Generated plan v${result.plan.version}.`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Optimization request failed");
    } finally {
      setOptimizing(false);
    }
  };

  const handleActivate = async () => {
    if (!planDetail) return;
    setBusy(true);
    setError(null);
    try {
      await activatePlan(eventId, planDetail.plan.plan_id);
      await onWorkspaceUpdated();
      await loadPlan(planDetail.plan.plan_id);
      setStatus("Plan activated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not activate the plan");
    } finally {
      setBusy(false);
    }
  };

  const handleSelectPlan = async (planId: string) => {
    setBusy(true);
    setError(null);
    try {
      setPlanDetail(await getPlanDetail(eventId, planId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load that plan");
    } finally {
      setBusy(false);
    }
  };

  // --- Snapshots -----------------------------------------------------------

  const refreshSnapshots = useCallback(async () => {
    setSnapshots((await listLayoutSnapshots(eventId)).items);
  }, [eventId]);

  const handleSaveSnapshot = async (name: string) => {
    setBusy(true);
    setError(null);
    try {
      await createLayoutSnapshot(eventId, name);
      await refreshSnapshots();
      setStatus(`Saved layout "${name}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the layout");
    } finally {
      setBusy(false);
    }
  };

  const handleRestoreSnapshot = async (snapshotId: string) => {
    if (
      dirty &&
      !window.confirm("Restoring discards your unsaved floor-plan changes. Continue?")
    ) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const restored = await restoreLayoutSnapshot(eventId, snapshotId);
      setLayout(restored);
      const nextDraft = draftFromLayout(restored);
      setDraft(nextDraft);
      setSavedSignature(geometrySignature(nextDraft));
      clearHistory();
      await onWorkspaceUpdated();
      setStatus("Venue layout restored.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not restore that layout");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteSnapshot = async (snapshotId: string) => {
    setBusy(true);
    try {
      await deleteLayoutSnapshot(eventId, snapshotId);
      await refreshSnapshots();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete that layout");
    } finally {
      setBusy(false);
    }
  };

  // --- Guest search --------------------------------------------------------

  const focusGuest = (guestId: string) => {
    setSelectedGuestId(guestId);
    const assignment = assignmentByGuest.get(guestId);
    if (assignment) {
      canvasRef.current?.centreOnTable(assignment.table_id);
      setSelectedTableIds(new Set([assignment.table_id]));
    }
  };

  const searchResults = useMemo(() => {
    if (!guestQuery.trim()) return [];
    return workspace.guests.filter((g) => matchedGuestIds.has(g.guest_id)).slice(0, 12);
  }, [guestQuery, matchedGuestIds, workspace.guests]);

  const selectedTables = useMemo(
    () => (draft ? draft.tables.filter((t) => selectedTableIds.has(t.table_id)) : []),
    [draft, selectedTableIds]
  );

  const selectedGuest = selectedGuestId ? guestById.get(selectedGuestId) : undefined;
  const selectedAssignment = selectedGuestId
    ? assignmentByGuest.get(selectedGuestId)
    : undefined;

  if (loading || !draft) {
    return (
      <div className="rounded-xl border border-[#E7DDD0] bg-white p-10 text-center text-sm text-[#6B544F]">
        {error ?? "Loading venue floor plan..."}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <CanvasToolbar
        mode={mode}
        fixtureKind={fixtureKind}
        snapToGrid={snapToGrid}
        gridSize={draft.gridSize}
        colourByGroup={colourByGroup}
        zoomPct={zoomPct}
        dirty={dirty}
        saving={saving}
        canUndo={history.canUndo}
        canRedo={history.canRedo}
        nextUndoLabel={history.nextUndoLabel}
        nextRedoLabel={history.nextRedoLabel}
        issues={issues}
        onModeChange={setMode}
        onFixtureKindChange={setFixtureKind}
        onToggleSnap={() => setSnapToGrid((v) => !v)}
        onGridSizeChange={(size) =>
          setDraft((prev) => (prev ? { ...prev, gridSize: size } : prev))
        }
        onToggleColourByGroup={() => setColourByGroup((v) => !v)}
        onZoomIn={() => canvasRef.current?.zoomIn()}
        onZoomOut={() => canvasRef.current?.zoomOut()}
        onFit={() => canvasRef.current?.fitToScreen()}
        onUndo={() => void history.undo()}
        onRedo={() => void history.redo()}
        onSave={() => void handleSaveLayout()}
        onDiscard={handleDiscard}
      />

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {error}
        </div>
      )}
      {status && !error && (
        <div
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800"
        >
          {status}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-3">
          <VenueCanvas
            ref={canvasRef}
            venueWidth={draft.venueWidth}
            venueHeight={draft.venueHeight}
            gridSize={draft.gridSize}
            snapToGrid={snapToGrid}
            zones={workspace.event.zones}
            fixtures={draft.fixtures}
            tables={draft.tables}
            guestById={guestById}
            assignmentByGuest={assignmentByGuest}
            conflictPartners={conflictPartners}
            mode={mode}
            selectedTableIds={selectedTableIds}
            selectedGuestId={selectedGuestId}
            matchedGuestIds={matchedGuestIds}
            changedGuestIds={highlightChanges ? changedGuestIds : new Set()}
            invalidTableIds={invalidTableIds}
            colourByGroup={colourByGroup}
            draggingGuestId={dragging?.guestId ?? null}
            hoveredChair={hoveredChair}
            onSelectTables={(ids) => setSelectedTableIds(new Set(ids))}
            onCommitTableMoves={handleCommitTableMoves}
            onSelectGuest={setSelectedGuestId}
            onStartGuestDrag={(guestId) => startGuestDrag(guestId)}
            onPlaceTable={(x, y) => void handlePlaceTable(x, y)}
            onDrawFixture={handleDrawFixture}
            onZoomChange={(zoom) => setZoomPct(Math.round(zoom * 100))}
          />

          {dragging && (
            <p
              role="status"
              className="rounded-lg border border-[#E5D3B3] bg-[#FBF6EC] px-3 py-2 text-xs font-medium text-[#8C6223]"
            >
              Dragging {guestById.get(dragging.guestId)?.name ?? "guest"} —{" "}
              {overUnassigned
                ? "release to unseat them"
                : hoveredChair
                  ? "release to drop into this chair"
                  : "hover a chair, a table, or the unassigned list"}
            </p>
          )}

          <OptimizerControlsPanel
            plans={plans}
            activePlanId={activePlanId}
            currentAssignments={planDetail?.assignments ?? []}
            guests={workspace.guests}
            tables={workspace.tables}
            isOptimizing={optimizing}
            onRunOptimize={handleRunOptimize}
          />

          {planDetail?.summary && (
            <SeatingOverviewCards
              plan={planDetail.plan}
              summary={planDetail.summary}
              isActivePlan={planDetail.plan.plan_id === activePlanId}
            />
          )}
        </div>

        <aside className="space-y-4">
          <section className="space-y-2.5 rounded-xl border border-[#E7DDD0] bg-white p-4 shadow-sm">
            <h3 className="text-sm font-semibold text-[#2B1D1B]">Seating Plan</h3>
            {plans.length === 0 ? (
              <p className="text-xs text-[#6B544F]">
                No plans yet. Run the optimizer below the canvas to generate one, then
                refine it by dragging guests between chairs.
              </p>
            ) : (
              <>
                <select
                  aria-label="Seating plan version"
                  value={planDetail?.plan.plan_id ?? ""}
                  onChange={(e) => void handleSelectPlan(e.target.value)}
                  className="w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-2.5 py-1.5 text-sm font-medium text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
                >
                  {plans.map((plan) => (
                    <option key={plan.plan_id} value={plan.plan_id}>
                      v{plan.version} · {plan.status} ·{" "}
                      {plan.plan_id === activePlanId ? "Active" : "Candidate"}
                    </option>
                  ))}
                </select>
                <label className="flex items-center gap-2 text-xs text-[#3D2B27]">
                  <input
                    type="checkbox"
                    className="accent-[#6D1D3A]"
                    checked={highlightChanges}
                    onChange={(e) => setHighlightChanges(e.target.checked)}
                  />
                  Highlight seats changed vs the baseline plan
                  {changedGuestIds.size > 0 && ` (${changedGuestIds.size})`}
                </label>
                {planDetail && planDetail.plan.plan_id !== activePlanId && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleActivate()}
                    className="w-full rounded-lg bg-[#6D1D3A] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#56142C] disabled:opacity-45"
                  >
                    Approve &amp; Activate This Plan
                  </button>
                )}
              </>
            )}
          </section>

          <section className="space-y-2.5 rounded-xl border border-[#E7DDD0] bg-white p-4 shadow-sm">
            <h3 className="text-sm font-semibold text-[#2B1D1B]">Find a Guest</h3>
            <input
              type="search"
              aria-label="Search guests to highlight on the floor plan"
              placeholder="Search by name or family..."
              value={guestQuery}
              onChange={(e) => setGuestQuery(e.target.value)}
              className="w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-2.5 py-1.5 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
            />
            {searchResults.length > 0 && (
              <ul className="max-h-48 space-y-1 overflow-y-auto">
                {searchResults.map((guest) => {
                  const assignment = assignmentByGuest.get(guest.guest_id);
                  const table = assignment
                    ? draft.tables.find((t) => t.table_id === assignment.table_id)
                    : undefined;
                  return (
                    <li key={guest.guest_id}>
                      <button
                        type="button"
                        onClick={() => focusGuest(guest.guest_id)}
                        className="w-full rounded-md border border-[#E7DDD0] bg-white px-2.5 py-1.5 text-left text-xs hover:bg-[#FAF7F2]"
                      >
                        <span className="font-semibold text-[#2B1D1B]">{guest.name}</span>
                        <span className="block text-[11px] text-[#8A7468]">
                          {table && assignment
                            ? `${table.label} · chair ${assignment.seat_index + 1}`
                            : "Not seated"}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
            {selectedGuest && (
              <div className="rounded-lg border border-[#EFE6DA] bg-[#FDFBF7] px-3 py-2 text-xs text-[#4B3834]">
                <p className="font-semibold text-[#2B1D1B]">{selectedGuest.name}</p>
                <p className="text-[11px] text-[#8A7468]">
                  {selectedGuest.group_id} · {selectedGuest.side}
                  {selectedAssignment
                    ? ` · chair ${selectedAssignment.seat_index + 1} at ${
                        draft.tables.find(
                          (t) => t.table_id === selectedAssignment.table_id
                        )?.label ?? "a table"
                      }`
                    : " · unseated"}
                </p>
                {selectedAssignment?.reasons.slice(0, 2).map((reason) => (
                  <p key={reason} className="mt-1 text-[11px] text-[#6B544F]">
                    {reason}
                  </p>
                ))}
              </div>
            )}
          </section>

          <section className="rounded-xl border border-[#E7DDD0] bg-white p-4 shadow-sm">
            <nav className="mb-3 flex gap-1.5" aria-label="Floor plan side panel">
              {(
                [
                  [
                    "guests",
                    `Guests${unassignedGuests.length ? ` (${unassignedGuests.length})` : ""}`,
                  ],
                  [
                    "table",
                    `Table${selectedTables.length ? ` (${selectedTables.length})` : ""}`,
                  ],
                  ["layouts", "Layouts"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={sidePanel === key}
                  onClick={() => setSidePanel(key)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                    sidePanel === key
                      ? "bg-[#6D1D3A] text-white"
                      : "border border-[#DDD0C0] bg-white text-[#3D2B27] hover:bg-[#FAF7F2]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </nav>

            {sidePanel === "guests" && (
              <UnassignedGuestsPanel
                ref={unassignedPanelRef}
                guests={unassignedGuests}
                draggingGuestId={dragging?.guestId ?? null}
                colourByGroup={colourByGroup}
                hasPlan={planDetail != null}
                onStartDrag={(guestId) => startGuestDrag(guestId)}
                onSelectGuest={focusGuest}
              />
            )}

            {sidePanel === "table" && (
              <TableInspector
                tables={selectedTables}
                zones={workspace.event.zones}
                seatedCounts={seatedCounts}
                onPatch={handlePatchTables}
                onDelete={(tableId) => void handleDeleteTable(tableId)}
                deleting={busy}
              />
            )}

            {sidePanel === "layouts" && (
              <LayoutSnapshotsPanel
                snapshots={snapshots}
                busy={busy}
                dirty={dirty}
                onSave={(name) => void handleSaveSnapshot(name)}
                onRestore={(id) => void handleRestoreSnapshot(id)}
                onDelete={(id) => void handleDeleteSnapshot(id)}
              />
            )}
          </section>

          {selectedTables.length === 1 && planDetail && (
            <section className="rounded-xl border border-[#E7DDD0] bg-white p-4 shadow-sm">
              <h3 className="mb-2 text-sm font-semibold text-[#2B1D1B]">
                Guests at {selectedTables[0].label}
              </h3>
              <ul className="max-h-56 space-y-1 overflow-y-auto">
                {planDetail.assignments
                  .filter((a) => a.table_id === selectedTables[0].table_id)
                  .sort((a, b) => a.seat_index - b.seat_index)
                  .map((a) => {
                    const guest = guestById.get(a.guest_id);
                    return (
                      <li key={a.guest_id}>
                        <button
                          type="button"
                          onClick={() => setSelectedGuestId(a.guest_id)}
                          className={`w-full rounded-md border px-2.5 py-1 text-left text-xs hover:bg-[#FAF7F2] ${
                            selectedGuestId === a.guest_id
                              ? "border-[#6D1D3A] bg-[#FBF1F4]"
                              : "border-[#E7DDD0] bg-white"
                          }`}
                        >
                          <span className="font-semibold text-[#2B1D1B]">
                            Chair {a.seat_index + 1} · {guest?.name ?? a.guest_id}
                          </span>
                          <span className="block text-[11px] text-[#8A7468]">
                            {guest?.group_id}
                            {a.is_manual ? " · manual" : " · optimizer"}
                            {a.is_locked ? " · 🔒 locked" : ""}
                          </span>
                        </button>
                      </li>
                    );
                  })}
                {!seatedCounts.has(selectedTables[0].table_id) && (
                  <li className="text-xs text-[#8A7468]">No guests seated here yet.</li>
                )}
              </ul>
            </section>
          )}

          <section className="rounded-xl border border-[#E7DDD0] bg-white p-4 text-[11px] leading-relaxed text-[#6B544F] shadow-sm">
            <h3 className="mb-1.5 text-sm font-semibold text-[#2B1D1B]">Legend</h3>
            <p>★ VIP table · ♿ wheelchair accessible · 🔒 locked seat</p>
            <p>
              Dashed purple tables are special-purpose (head, couple, family, kids,
              elders, staff); the purpose is printed above the table name.
            </p>
            <p>
              Purple chairs are manual placements, blue chairs come from the optimizer, a
              gold ring marks a seat changed since the baseline plan, and a red ring marks
              a guest sharing a table with someone they conflict with.
            </p>
            <p className="mt-1.5">
              Scroll to zoom, Alt-drag to pan, Shift-click or box-drag to multi-select
              tables.
            </p>
          </section>
        </aside>
      </div>
    </div>
  );
}
