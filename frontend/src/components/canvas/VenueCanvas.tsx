import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
} from "react";
import type {
  Guest,
  SeatAssignment,
  TablePurpose,
  VenueFixture,
  VenueTable,
  VenueZone,
} from "../../types/domain";
import { FIXTURE_STYLES } from "./fixtureStyles";
import {
  CHAIR_SIZE,
  boxesOverlap,
  groupHue,
  guestInitials,
  seatSlots,
  shortGuestName,
  tableBox,
  tableFootprint,
} from "./geometry";
import { useViewport } from "./useViewport";

export type CanvasMode = "select" | "add-table" | "add-fixture";

export interface ChairHit {
  tableId: string;
  seatIndex: number;
}

export interface TableMove {
  tableId: string;
  fromX: number;
  fromY: number;
  toX: number;
  toY: number;
}

export interface VenueCanvasHandle {
  zoomIn: () => void;
  zoomOut: () => void;
  fitToScreen: () => void;
  centreOnTable: (tableId: string) => void;
  /** Resolve the chair (if any) under a screen point — used for cross-panel drags. */
  chairAt: (clientX: number, clientY: number) => ChairHit | null;
  /** Resolve the table under a screen point, ignoring chairs. */
  tableAt: (clientX: number, clientY: number) => string | null;
  isInside: (clientX: number, clientY: number) => boolean;
}

interface VenueCanvasProps {
  venueWidth: number;
  venueHeight: number;
  gridSize: number;
  snapToGrid: boolean;
  zones: VenueZone[];
  fixtures: VenueFixture[];
  tables: VenueTable[];
  guestById: Map<string, Guest>;
  assignmentByGuest: Map<string, SeatAssignment>;
  conflictPartners: Map<string, Set<string>>;
  mode: CanvasMode;
  selectedTableIds: Set<string>;
  selectedGuestId: string | null;
  matchedGuestIds: Set<string>;
  changedGuestIds: Set<string>;
  invalidTableIds: Set<string>;
  colourByGroup: boolean;
  draggingGuestId: string | null;
  hoveredChair: ChairHit | null;
  onSelectTables: (ids: string[], additive: boolean) => void;
  onCommitTableMoves: (moves: TableMove[]) => void;
  onSelectGuest: (guestId: string | null) => void;
  onStartGuestDrag: (guestId: string, clientX: number, clientY: number) => void;
  onPlaceTable: (x: number, y: number) => void;
  onDrawFixture: (x: number, y: number, width: number, height: number) => void;
  onZoomChange?: (zoom: number) => void;
}

const SEAT_KEY = (tableId: string, seatIndex: number) => `${tableId}:${seatIndex}`;

const PURPOSE_TAGS: Partial<Record<TablePurpose, string>> = {
  head: "HEAD",
  sweetheart: "COUPLE",
  family: "FAMILY",
  kids: "KIDS",
  elders: "ELDERS",
  staff: "STAFF",
};

export const VenueCanvas = forwardRef<VenueCanvasHandle, VenueCanvasProps>(
  function VenueCanvas(props, ref) {
    const {
      venueWidth,
      venueHeight,
      gridSize,
      snapToGrid,
      zones,
      fixtures,
      tables,
      guestById,
      assignmentByGuest,
      conflictPartners,
      mode,
      selectedTableIds,
      selectedGuestId,
      matchedGuestIds,
      changedGuestIds,
      invalidTableIds,
      colourByGroup,
      draggingGuestId,
      hoveredChair,
      onSelectTables,
      onCommitTableMoves,
      onSelectGuest,
      onStartGuestDrag,
      onPlaceTable,
      onDrawFixture,
      onZoomChange,
    } = props;

    const containerRef = useRef<HTMLDivElement | null>(null);
    const {
      viewport,
      toCanvas,
      zoomAt,
      zoomBy,
      fitToScreen,
      centreOn,
      beginPan,
      updatePan,
      endPan,
    } = useViewport();

    const [tableDrag, setTableDrag] = useState<{
      ids: string[];
      dx: number;
      dy: number;
      origin: Map<string, { x: number; y: number }>;
      startX: number;
      startY: number;
      moved: boolean;
    } | null>(null);
    const [marquee, setMarquee] = useState<{
      x0: number;
      y0: number;
      x1: number;
      y1: number;
      additive: boolean;
    } | null>(null);
    const [drawing, setDrawing] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(
      null
    );
    const [didFit, setDidFit] = useState(false);

    const tableById = useMemo(
      () => new Map(tables.map((t) => [t.table_id, t])),
      [tables]
    );

    const seatOccupant = useMemo(() => {
      const map = new Map<string, string>();
      assignmentByGuest.forEach((assignment, guestId) => {
        map.set(SEAT_KEY(assignment.table_id, assignment.seat_index), guestId);
      });
      return map;
    }, [assignmentByGuest]);

    const guestsAtTable = useMemo(() => {
      const map = new Map<string, string[]>();
      assignmentByGuest.forEach((assignment, guestId) => {
        const bucket = map.get(assignment.table_id);
        if (bucket) bucket.push(guestId);
        else map.set(assignment.table_id, [guestId]);
      });
      return map;
    }, [assignmentByGuest]);

    /** Guests whose conflict partner sits at the same table right now. */
    const conflictingGuestIds = useMemo(() => {
      const flagged = new Set<string>();
      guestsAtTable.forEach((guestIds) => {
        const seated = new Set(guestIds);
        guestIds.forEach((guestId) => {
          const partners = conflictPartners.get(guestId);
          if (!partners) return;
          for (const partner of partners) {
            if (seated.has(partner)) {
              flagged.add(guestId);
              flagged.add(partner);
            }
          }
        });
      });
      return flagged;
    }, [guestsAtTable, conflictPartners]);

    const rect = () => containerRef.current?.getBoundingClientRect() ?? null;

    // Fit the whole venue the first time the container has a measurable size.
    useEffect(() => {
      if (didFit) return;
      const r = rect();
      if (!r || r.width <= 0) return;
      fitToScreen(venueWidth, venueHeight, r);
      setDidFit(true);
    }, [didFit, fitToScreen, venueWidth, venueHeight]);

    useEffect(() => {
      onZoomChange?.(viewport.zoom);
    }, [viewport.zoom, onZoomChange]);

    const effectiveTable = useCallback(
      (table: VenueTable): VenueTable => {
        if (!tableDrag || !tableDrag.ids.includes(table.table_id)) return table;
        const origin = tableDrag.origin.get(table.table_id);
        if (!origin) return table;
        return { ...table, x: origin.x + tableDrag.dx, y: origin.y + tableDrag.dy };
      },
      [tableDrag]
    );

    const renderedTables = useMemo(
      () => tables.map(effectiveTable),
      [tables, effectiveTable]
    );

    const chairAt = useCallback(
      (clientX: number, clientY: number): ChairHit | null => {
        const r = rect();
        if (!r) return null;
        const point = toCanvas(clientX, clientY, r);
        const radius = CHAIR_SIZE * 0.75;
        for (const table of renderedTables) {
          const box = tableBox(table);
          const pad = CHAIR_SIZE * 1.6;
          if (
            point.x < box.minX - pad ||
            point.x > box.maxX + pad ||
            point.y < box.minY - pad ||
            point.y > box.maxY + pad
          ) {
            continue;
          }
          for (const slot of seatSlots(table)) {
            if (
              Math.abs(point.x - slot.x) <= radius &&
              Math.abs(point.y - slot.y) <= radius
            ) {
              return { tableId: table.table_id, seatIndex: slot.index };
            }
          }
        }
        return null;
      },
      [renderedTables, toCanvas]
    );

    const tableAt = useCallback(
      (clientX: number, clientY: number): string | null => {
        const r = rect();
        if (!r) return null;
        const point = toCanvas(clientX, clientY, r);
        for (let i = renderedTables.length - 1; i >= 0; i -= 1) {
          const box = tableBox(renderedTables[i]);
          if (
            point.x >= box.minX &&
            point.x <= box.maxX &&
            point.y >= box.minY &&
            point.y <= box.maxY
          ) {
            return renderedTables[i].table_id;
          }
        }
        return null;
      },
      [renderedTables, toCanvas]
    );

    useImperativeHandle(
      ref,
      () => ({
        zoomIn: () => zoomBy(1.25, rect()),
        zoomOut: () => zoomBy(1 / 1.25, rect()),
        fitToScreen: () => fitToScreen(venueWidth, venueHeight, rect()),
        centreOnTable: (tableId: string) => {
          const table = tableById.get(tableId);
          if (table) centreOn(table.x, table.y, rect());
        },
        chairAt,
        tableAt,
        isInside: (clientX: number, clientY: number) => {
          const r = rect();
          if (!r) return false;
          return (
            clientX >= r.left &&
            clientX <= r.right &&
            clientY >= r.top &&
            clientY <= r.bottom
          );
        },
      }),
      [zoomBy, fitToScreen, centreOn, venueWidth, venueHeight, tableById, chairAt, tableAt]
    );

    // --- Pointer interaction -------------------------------------------------

    const handleWheel = (event: React.WheelEvent) => {
      const r = rect();
      if (!r) return;
      event.preventDefault();
      zoomAt(
        event.deltaY < 0 ? 1.12 : 1 / 1.12,
        event.clientX - r.left,
        event.clientY - r.top
      );
    };

    const handlePointerDown = (event: React.PointerEvent) => {
      const r = rect();
      if (!r) return;
      const point = toCanvas(event.clientX, event.clientY, r);

      // Middle mouse, space-less right drag, or the pan modifier always pans.
      if (event.button === 1 || event.altKey) {
        beginPan(event.clientX, event.clientY);
        (event.target as Element).setPointerCapture?.(event.pointerId);
        return;
      }
      if (event.button !== 0) return;

      if (mode === "add-table") {
        onPlaceTable(point.x, point.y);
        return;
      }
      if (mode === "add-fixture") {
        setDrawing({ x0: point.x, y0: point.y, x1: point.x, y1: point.y });
        (event.target as Element).setPointerCapture?.(event.pointerId);
        return;
      }

      const chair = chairAt(event.clientX, event.clientY);
      if (chair) {
        const occupant = seatOccupant.get(SEAT_KEY(chair.tableId, chair.seatIndex));
        if (occupant) {
          onSelectGuest(occupant);
          onStartGuestDrag(occupant, event.clientX, event.clientY);
          return;
        }
      }

      const tableId = tableAt(event.clientX, event.clientY);
      if (tableId) {
        const additive = event.shiftKey || event.metaKey || event.ctrlKey;
        const ids =
          additive || selectedTableIds.has(tableId)
            ? Array.from(new Set([...selectedTableIds, tableId]))
            : [tableId];
        onSelectTables(ids, additive);
        const origin = new Map<string, { x: number; y: number }>();
        ids.forEach((id) => {
          const table = tableById.get(id);
          if (table) origin.set(id, { x: table.x, y: table.y });
        });
        setTableDrag({
          ids,
          dx: 0,
          dy: 0,
          origin,
          startX: point.x,
          startY: point.y,
          moved: false,
        });
        (event.target as Element).setPointerCapture?.(event.pointerId);
        return;
      }

      // Empty canvas: marquee-select.
      setMarquee({
        x0: point.x,
        y0: point.y,
        x1: point.x,
        y1: point.y,
        additive: event.shiftKey,
      });
      (event.target as Element).setPointerCapture?.(event.pointerId);
    };

    const handlePointerMove = (event: React.PointerEvent) => {
      const r = rect();
      if (!r) return;
      updatePan(event.clientX, event.clientY);
      const point = toCanvas(event.clientX, event.clientY, r);

      if (tableDrag) {
        const rawDx = point.x - tableDrag.startX;
        const rawDy = point.y - tableDrag.startY;
        const anchorId = tableDrag.ids[0];
        const anchor = tableDrag.origin.get(anchorId);
        let dx = rawDx;
        let dy = rawDy;
        if (snapToGrid && anchor && gridSize > 0) {
          dx = Math.round((anchor.x + rawDx) / gridSize) * gridSize - anchor.x;
          dy = Math.round((anchor.y + rawDy) / gridSize) * gridSize - anchor.y;
        }
        setTableDrag({ ...tableDrag, dx, dy, moved: true });
        return;
      }
      if (marquee) {
        setMarquee({ ...marquee, x1: point.x, y1: point.y });
        return;
      }
      if (drawing) {
        setDrawing({ ...drawing, x1: point.x, y1: point.y });
      }
    };

    const handlePointerUp = (event: React.PointerEvent) => {
      endPan();

      if (tableDrag) {
        if (tableDrag.moved && (tableDrag.dx !== 0 || tableDrag.dy !== 0)) {
          const moves: TableMove[] = [];
          tableDrag.ids.forEach((id) => {
            const origin = tableDrag.origin.get(id);
            if (!origin) return;
            moves.push({
              tableId: id,
              fromX: origin.x,
              fromY: origin.y,
              toX: origin.x + tableDrag.dx,
              toY: origin.y + tableDrag.dy,
            });
          });
          if (moves.length) onCommitTableMoves(moves);
        }
        setTableDrag(null);
        return;
      }

      if (marquee) {
        const minX = Math.min(marquee.x0, marquee.x1);
        const maxX = Math.max(marquee.x0, marquee.x1);
        const minY = Math.min(marquee.y0, marquee.y1);
        const maxY = Math.max(marquee.y0, marquee.y1);
        const dragged = maxX - minX > 4 || maxY - minY > 4;
        if (dragged) {
          const box = { minX, minY, maxX, maxY };
          const hits = tables
            .filter((t) => boxesOverlap(tableBox(t), box, 0))
            .map((t) => t.table_id);
          onSelectTables(
            marquee.additive
              ? Array.from(new Set([...selectedTableIds, ...hits]))
              : hits,
            marquee.additive
          );
        } else if (!marquee.additive) {
          onSelectTables([], false);
          onSelectGuest(null);
        }
        setMarquee(null);
        return;
      }

      if (drawing) {
        const x = Math.min(drawing.x0, drawing.x1);
        const y = Math.min(drawing.y0, drawing.y1);
        const width = Math.abs(drawing.x1 - drawing.x0);
        const height = Math.abs(drawing.y1 - drawing.y0);
        onDrawFixture(x, y, width, height);
        setDrawing(null);
      }
      void event;
    };

    // --- Rendering -----------------------------------------------------------

    const zoom = viewport.zoom;
    const showChairs = zoom >= 0.22;
    const showInitials = zoom >= 0.45;
    const showNames = zoom >= 0.95;
    const showTableLabels = zoom >= 0.18;

    const gridLines = useMemo(() => {
      if (gridSize <= 0) return null;
      const step = gridSize * (zoom < 0.3 ? 10 : zoom < 0.7 ? 5 : 1);
      const vertical: number[] = [];
      const horizontal: number[] = [];
      for (let x = 0; x <= venueWidth; x += step) vertical.push(x);
      for (let y = 0; y <= venueHeight; y += step) horizontal.push(y);
      return { vertical, horizontal };
    }, [gridSize, zoom, venueWidth, venueHeight]);

    return (
      <div
        ref={containerRef}
        data-testid="venue-canvas"
        className={`relative h-[640px] w-full overflow-hidden rounded-xl border border-[#E7DDD0] bg-[#F3EEE6] ${
          mode === "select" ? "cursor-default" : "cursor-crosshair"
        }`}
        onWheel={handleWheel}
      >
        <svg
          role="application"
          aria-label="Venue floor plan"
          className="h-full w-full touch-none select-none"
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerCancel={handlePointerUp}
        >
          <defs>
            <pattern
              id="fixture-hatch"
              width="8"
              height="8"
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <line x1="0" y1="0" x2="0" y2="8" stroke="#B9A894" strokeWidth="2" />
            </pattern>
          </defs>

          <g transform={`translate(${viewport.panX} ${viewport.panY}) scale(${zoom})`}>
            {/* Venue floor */}
            <rect
              x={0}
              y={0}
              width={venueWidth}
              height={venueHeight}
              fill="#FFFDF9"
              stroke="#C9B9A4"
              strokeWidth={3 / zoom}
            />

            {gridLines && zoom >= 0.18 && (
              <g opacity={0.5}>
                {gridLines.vertical.map((x) => (
                  <line
                    key={`v${x}`}
                    x1={x}
                    y1={0}
                    x2={x}
                    y2={venueHeight}
                    stroke="#E6DCCB"
                    strokeWidth={1 / zoom}
                  />
                ))}
                {gridLines.horizontal.map((y) => (
                  <line
                    key={`h${y}`}
                    x1={0}
                    y1={y}
                    x2={venueWidth}
                    y2={y}
                    stroke="#E6DCCB"
                    strokeWidth={1 / zoom}
                  />
                ))}
              </g>
            )}

            {/* Zones */}
            {zones.map((zone) => (
              <g key={zone.zone_id}>
                <rect
                  x={zone.x}
                  y={zone.y}
                  width={zone.width}
                  height={zone.height}
                  fill={zone.near_draught ? "#EAF2F6" : "#FBF3E7"}
                  fillOpacity={0.75}
                  stroke="#D9C8AE"
                  strokeDasharray={`${10 / zoom} ${7 / zoom}`}
                  strokeWidth={1.5 / zoom}
                  rx={10}
                />
                {showTableLabels && (
                  <text
                    x={zone.x + 12}
                    y={zone.y + 26}
                    fontSize={18}
                    fontWeight={600}
                    fill="#9A8569"
                  >
                    {zone.name}
                  </text>
                )}
              </g>
            ))}

            {/* Fixtures */}
            {fixtures.map((fixture) => {
              const style = FIXTURE_STYLES[fixture.kind];
              const cx = fixture.x + fixture.width / 2;
              const cy = fixture.y + fixture.height / 2;
              return (
                <g
                  key={fixture.fixture_id}
                  transform={`rotate(${fixture.rotation_deg ?? 0} ${cx} ${cy})`}
                >
                  <rect
                    x={fixture.x}
                    y={fixture.y}
                    width={fixture.width}
                    height={fixture.height}
                    fill={style.fill}
                    stroke={style.stroke}
                    strokeWidth={2 / zoom}
                    rx={fixture.kind === "pillar" ? 6 : 4}
                  />
                  {style.hatched && (
                    <rect
                      x={fixture.x}
                      y={fixture.y}
                      width={fixture.width}
                      height={fixture.height}
                      fill="url(#fixture-hatch)"
                      opacity={0.35}
                      rx={4}
                    />
                  )}
                  {showTableLabels && fixture.width > 80 && fixture.height > 34 && (
                    <text
                      x={cx}
                      y={cy + 6}
                      textAnchor="middle"
                      fontSize={17}
                      fontWeight={600}
                      fill={fixture.kind === "wall" || fixture.kind === "pillar" ? "#FFF6EA" : style.stroke}
                    >
                      {fixture.label}
                    </text>
                  )}
                </g>
              );
            })}

            {/* Tables and chairs */}
            {renderedTables.map((table) => {
              const { width, height } = tableFootprint(table);
              const selected = selectedTableIds.has(table.table_id);
              const invalid = invalidTableIds.has(table.table_id);
              const seated = guestsAtTable.get(table.table_id)?.length ?? 0;
              const isVip = table.purpose === "vip" || table.vip_priority >= 7;
              const accessible = table.is_wheelchair_accessible;
              const purposeTag = PURPOSE_TAGS[table.purpose];
              const special = purposeTag !== undefined && !isVip;

              const fill = invalid
                ? "#FCE8E6"
                : isVip
                  ? "#F7E7D4"
                  : accessible
                    ? "#E3F1EA"
                    : special
                      ? "#F1EBF7"
                      : "#FFFFFF";
              const stroke = invalid
                ? "#B3261E"
                : selected
                  ? "#6D1D3A"
                  : isVip
                    ? "#B4843D"
                    : accessible
                      ? "#2E7D52"
                      : special
                        ? "#6B4FA0"
                        : "#C2B2A0";
              const dash = special && !invalid && !selected ? `${8 / zoom} ${5 / zoom}` : undefined;

              return (
                <g key={table.table_id} data-table-id={table.table_id}>
                  <g transform={`rotate(${table.rotation_deg ?? 0} ${table.x} ${table.y})`}>
                    {table.shape === "round" || table.shape === "oval" ? (
                      <ellipse
                        cx={table.x}
                        cy={table.y}
                        rx={width / 2}
                        ry={height / 2}
                        fill={fill}
                        stroke={stroke}
                        strokeWidth={(selected ? 4 : 2.2) / zoom}
                        strokeDasharray={dash}
                      />
                    ) : (
                      <rect
                        x={table.x - width / 2}
                        y={table.y - height / 2}
                        width={width}
                        height={height}
                        rx={8}
                        fill={fill}
                        stroke={stroke}
                        strokeWidth={(selected ? 4 : 2.2) / zoom}
                        strokeDasharray={dash}
                      />
                    )}
                  </g>

                  {showTableLabels && purposeTag && (
                    <text
                      x={table.x}
                      y={table.y - 24}
                      textAnchor="middle"
                      fontSize={11}
                      fontWeight={700}
                      letterSpacing={1}
                      fill="#6B4FA0"
                      pointerEvents="none"
                    >
                      {purposeTag}
                    </text>
                  )}
                  {showTableLabels && (
                    <text
                      x={table.x}
                      y={table.y - 2}
                      textAnchor="middle"
                      fontSize={19}
                      fontWeight={700}
                      fill="#4B3834"
                      pointerEvents="none"
                    >
                      {table.label}
                    </text>
                  )}
                  {showInitials && (
                    <text
                      x={table.x}
                      y={table.y + 20}
                      textAnchor="middle"
                      fontSize={15}
                      fill="#8A7468"
                      pointerEvents="none"
                    >
                      {seated}/{table.capacity}
                      {accessible ? " ♿" : ""}
                      {isVip ? " ★" : ""}
                    </text>
                  )}

                  {showChairs &&
                    seatSlots(table).map((slot) => {
                      const occupantId = seatOccupant.get(
                        SEAT_KEY(table.table_id, slot.index)
                      );
                      const guest = occupantId ? guestById.get(occupantId) : undefined;
                      const assignment = occupantId
                        ? assignmentByGuest.get(occupantId)
                        : undefined;
                      const isDropTarget =
                        hoveredChair?.tableId === table.table_id &&
                        hoveredChair?.seatIndex === slot.index;
                      const isDragged = occupantId != null && occupantId === draggingGuestId;
                      const isSelected = occupantId != null && occupantId === selectedGuestId;
                      const isMatch = occupantId != null && matchedGuestIds.has(occupantId);
                      const isChanged = occupantId != null && changedGuestIds.has(occupantId);
                      const hasConflict =
                        occupantId != null && conflictingGuestIds.has(occupantId);

                      let chairFill = "#F1EBE2";
                      if (guest) {
                        chairFill =
                          colourByGroup
                            ? `hsl(${groupHue(guest.group_id)} 62% 86%)`
                            : assignment?.is_manual
                              ? "#E7D7EC"
                              : "#DCE9F5";
                      }
                      if (isDropTarget) chairFill = "#CFEBD8";

                      const chairStroke = hasConflict
                        ? "#B3261E"
                        : isSelected || isMatch
                          ? "#6D1D3A"
                          : isChanged
                            ? "#B4843D"
                            : guest
                              ? "#A9968A"
                              : "#D6CBBC";

                      return (
                        <g
                          key={slot.index}
                          opacity={isDragged ? 0.35 : 1}
                          data-seat-index={slot.index}
                        >
                          <g transform={`rotate(${slot.angleDeg} ${slot.x} ${slot.y})`}>
                            <rect
                              x={slot.x - CHAIR_SIZE / 2}
                              y={slot.y - CHAIR_SIZE / 2}
                              width={CHAIR_SIZE}
                              height={CHAIR_SIZE}
                              rx={7}
                              fill={chairFill}
                              stroke={chairStroke}
                              strokeWidth={(isMatch || isSelected || hasConflict ? 3.5 : 1.6) / zoom}
                            />
                          </g>
                          {showInitials && guest && (
                            <text
                              x={slot.x}
                              y={slot.y + 5}
                              textAnchor="middle"
                              fontSize={14}
                              fontWeight={700}
                              fill="#4B3834"
                              pointerEvents="none"
                            >
                              {guestInitials(guest.name)}
                            </text>
                          )}
                          {showNames && guest && (
                            <g
                              transform={`rotate(${
                                slot.angleDeg > 90 || slot.angleDeg < -90
                                  ? slot.angleDeg + 180
                                  : slot.angleDeg
                              } ${slot.x} ${slot.y})`}
                            >
                              <text
                                x={
                                  slot.angleDeg > 90 || slot.angleDeg < -90
                                    ? slot.x - CHAIR_SIZE / 2 - 6
                                    : slot.x + CHAIR_SIZE / 2 + 6
                                }
                                y={slot.y + 4}
                                textAnchor={
                                  slot.angleDeg > 90 || slot.angleDeg < -90 ? "end" : "start"
                                }
                                fontSize={13}
                                fill="#5C4A42"
                                pointerEvents="none"
                              >
                                {shortGuestName(guest.name)}
                              </text>
                            </g>
                          )}
                          {assignment?.is_locked && (
                            <text
                              x={slot.x + CHAIR_SIZE / 2 - 3}
                              y={slot.y - CHAIR_SIZE / 2 + 11}
                              textAnchor="middle"
                              fontSize={14}
                              pointerEvents="none"
                            >
                              🔒
                            </text>
                          )}
                        </g>
                      );
                    })}
                </g>
              );
            })}

            {marquee && (
              <rect
                x={Math.min(marquee.x0, marquee.x1)}
                y={Math.min(marquee.y0, marquee.y1)}
                width={Math.abs(marquee.x1 - marquee.x0)}
                height={Math.abs(marquee.y1 - marquee.y0)}
                fill="#6D1D3A"
                fillOpacity={0.08}
                stroke="#6D1D3A"
                strokeWidth={1.5 / zoom}
                strokeDasharray={`${6 / zoom} ${4 / zoom}`}
              />
            )}

            {drawing && (
              <rect
                x={Math.min(drawing.x0, drawing.x1)}
                y={Math.min(drawing.y0, drawing.y1)}
                width={Math.abs(drawing.x1 - drawing.x0)}
                height={Math.abs(drawing.y1 - drawing.y0)}
                fill="#2F5D9E"
                fillOpacity={0.15}
                stroke="#2F5D9E"
                strokeWidth={2 / zoom}
              />
            )}
          </g>
        </svg>

        <div className="pointer-events-none absolute bottom-2 right-3 rounded-md bg-white/85 px-2 py-1 text-[11px] font-medium text-[#6B544F] shadow-sm">
          {Math.round(zoom * 100)}% · {Math.round(venueWidth)} × {Math.round(venueHeight)} cm
        </div>
      </div>
    );
  }
);
