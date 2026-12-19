# ShaadiSetu: Phase 4 changes and results (interactive visual seating editor)

This document covers everything changed for **Phase 4**, the interactive top-down seating editor, and the results of the test and build runs that followed. It builds on the Phase 1–3B baseline described in [DOCUMENTATION.md](DOCUMENTATION.md).

---

## 1. Summary

Organizers now have a **Floor Plan** tab. It shows the venue from above with walls, entrances, exits, stage/mandap, dance floor, buffet, pathways and obstacles. Every table and chair is drawn, and each guest's name sits on their chair. From this tab an organizer can:

- generate an optimizer plan and see it on the canvas, with seats that changed from the active plan highlighted;
- drag guests between chairs and tables, or onto and off the unassigned list. The backend validates every change, and metrics are recalculated after each one;
- drag, multi-select, rotate, resize, reshape, add and remove tables. Invalid or overlapping placement is blocked;
- undo and redo, search for a guest and have their seat highlighted, save named layouts and restore them, and confirm before unsaved changes are discarded.

| Area | Files added | Files modified | Lines added (approx.) |
|---|---|---|---|
| Backend (app) | 2 | 12 | ~1,700 |
| Backend (tests) | 2 | 0 | 670 |
| Frontend (app) | 11 | 3 | ~3,900 |
| Frontend (tests) | 2 | 2 | ~970 |

**Results at a glance:** the frontend has 30 of 30 tests passing and a clean production build. On the backend, 63 of 65 tests pass, and all 14 new Phase 4 tests pass. The 2 failures are in tests that existed before Phase 4. They come from the environment and have nothing to do with these changes (see §8.3).

---

## 2. How the requirements were met

### 4.1 Venue canvas
| Requirement | Implementation |
|---|---|
| Large top-down interactive canvas | `VenueCanvas.tsx`: an SVG canvas with a viewport transform (`translate(panX panY) scale(zoom)`) |
| Boundaries, walls, entrances, exits, dance floor, stage, buffet, pathways, obstacles | New `VenueFixture` model with 14 kinds: wall, entrance, exit, stage, mandap, dance_floor, buffet, bar, pathway, pillar, restroom, gift_table, dj_booth, obstacle. Each kind has its own style in `fixtureStyles.ts`. The dance floor and pathways are drawn hatched |
| Zoom, pan, fit to screen | `useViewport.ts`: zoom range 0.08×–4×. Zoom with the mouse wheel (anchored at the cursor) or the toolbar −/+ buttons. Pan with Alt-drag or middle-mouse drag. **Fit to Screen** centres the whole venue with 32 px padding |
| Grid snapping | **Snap to Grid** toggle plus a grid-size selector (5/10/25/50/100). The grid size is saved per event (`grid_size`) |
| Different venue dimensions and layouts | `Event.venue_width` / `venue_height` (defaults 1200 × 820, minimum 200, coordinates capped at 5000). Fixtures can be drawn on the canvas with **+ Draw Fixture** |

### 4.2 Visual table editor
| Requirement | Implementation |
|---|---|
| Round, rectangular and other shapes | `TableShape` now includes `square` and `oval` alongside round and rectangular |
| Individual chairs | `seatSlots()` in `geometry.ts`. Round and oval tables space chairs evenly clockwise from 12 o'clock. Rectangular and square tables fill the long sides first, at a 50 px pitch, then the ends |
| Drag tables | Drag snaps to the grid and keeps the table's whole footprint inside the venue (`clampTableCentre`) |
| Rotate, resize, configure | `TableInspector.tsx`: label, capacity, shape, purpose, rotation slider and **+90°** button, width/height, zone, and accessibility/warm/draught flags |
| Add and remove tables on the canvas | **+ Add Table**, then click on the canvas, creates the table on the server. **Remove … from floor plan** calls the new `DELETE /tables/{id}` |
| Prevent invalid or overlapping placement | The client (`validateLayout.ts`) and the server (`layout_geometry.py`) apply the same rules. Tables that are out of bounds, overlapping, or on a blocking fixture are errors and turn red; **Save Layout** stays disabled while any error remains. The server refuses such layouts with 422 |
| Distinguish VIP, accessible and special-purpose tables | New `TablePurpose` values: standard, head, sweetheart, vip, family, kids, elders, staff. VIP tables (purpose `vip` or VIP priority ≥ 7) are drawn in gold with ★, and accessible tables in green with ♿. Other special-purpose tables get a dashed purple outline and a tag above the table name (HEAD, COUPLE, FAMILY, KIDS, ELDERS, STAFF). Invalid tables are drawn in red |

### 4.3 Guest-to-chair assignment
| Requirement | Implementation |
|---|---|
| Guest names on chairs | Chairs show initials at zoom ≥ 0.45 and short names at zoom ≥ 0.95 |
| Drag guests between chairs and tables | Pointer-driven drag that hit-tests a chair, a table or the unassigned panel, then calls the new `PATCH /plans/{id}/seat` endpoint |
| Unassigned guests side panel | `UnassignedGuestsPanel.tsx`, headed "Unassigned Guests (N)". Dragging a seated guest onto it unseats them |
| Highlight family groups and conflicting guests | **Colour by Family** gives each group its own stable hue (`groupHue`). Guests involved in a conflict get a red ring |
| Manual vs optimizer assignments | Manual seats are drawn purple and optimizer seats blue (see the legend) |
| Lock indicators | Locked guests show 🔒. The server refuses to move a locked guest or to swap anyone into a locked guest's chair |

### 4.4 Optimizer integration
| Requirement | Implementation |
|---|---|
| Render the optimizer plan on the canvas | The tab reuses `OptimizerControlsPanel`, and a plan selector switches between the active plan and candidate plans |
| Highlight changes between plans | Uses the existing `GET /plans/{id}/compare`. Seats that changed get a gold ring |
| Manual refinement after optimization | Drag and drop on any plan. Exact chair choices are kept in `seat_index_overrides` and survive later edits |
| Backend validation of every change | All seat changes go through `assign_seat` in `optimization_service.py`, which checks capacity, wheelchair access, conflicts, locks and chair index |
| Recalculate metrics after changes | `_rebuild_and_save_plan` re-runs diagnostics and explanations after every change. `SeatingOverviewCards` shows the refreshed metrics |

### 4.5 Usability
| Requirement | Implementation |
|---|---|
| Undo/redo | `useUndoRedo.ts`: an async command stack holding up to 100 entries. It covers table moves and edits (local), adding and deleting tables (server), and seat changes (server: undoing a seat change sends the reverse move through backend validation) |
| Multi-select and move tables | Marquee drag on empty canvas, or Shift/Ctrl/⌘-click. Dragging any selected table moves the whole group |
| Search a guest and highlight their seat | The search box ("Search guests to highlight on the floor plan") centres the view on the guest's table and highlights their chair |
| Highlight a table's guests | Selecting a table lists "Guests at {table}" and highlights their chairs |
| Save and restore venue layouts | `LayoutSnapshotsPanel.tsx` plus the new snapshot endpoints (named snapshots, restore, delete) |
| Confirm before discarding unsaved changes | Unsaved changes are detected by comparing a geometry signature with the saved one, and an "Unsaved layout changes" badge appears. **Discard Changes** and **Restore** both ask `window.confirm` first. A `beforeunload` guard warns before the browser tab is closed |

### Acceptance criteria
| Criterion | Covered by |
|---|---|
| Open a wedding and see the venue from above | `FloorPlanTab.test.tsx`: "renders the venue from above with zones, fixtures, tables and seated guests" |
| Generate a plan and find where every guest sits | Optimizer panel on the tab, plus guest search and table guest lists |
| Rearrange guests by drag and drop | Tests "seats an unassigned guest by dragging them onto a specific chair" and "unseats a guest dragged from a chair onto the unassigned list, and undoes it" |
| Rearrange tables by drag and drop | Test "drags a table, blocks saving while it overlaps, and persists a legal move" |

---

## 3. Backend changes

### 3.1 Domain model (`backend/app/models/domain.py`)
- **Enums:** `TableShape` gains `SQUARE` and `OVAL`. New `TablePurpose` (8 values) and `FixtureKind` (14 values).
- **`VenueFixture`** (new): `fixture_id`, `kind`, `label`, `x`, `y`, `width`, `height`, `rotation_deg` in [0, 360), `is_blocking` (default `True`), `notes`.
- **`Event`** gains `fixtures`, `venue_width` (1200), `venue_height` (820) and `grid_size` (10). Fixture IDs must be unique.
- **`VenueTable`** gains `width`, `height`, `rotation_deg` and `purpose`. When width or height is left out, the `fill_default_footprint` validator fills it from `default_table_footprint(shape, capacity)`:
  - rectangular: `(70 + 13·capacity) × 90`
  - oval: `(70 + 10·capacity) × 100`
  - round and square: diameter `max(80, 56 + 6·capacity)`
- **`VenueLayoutSnapshot`** (new): a named copy of venue dimensions, grid, zones, fixtures and table geometry.
- **Limits:** `MAX_CANVAS_COORD = 5000`, `MIN_VENUE_DIMENSION = 200`. Optional coordinates must be finite numbers.

### 3.2 Geometry and layout validation (`backend/app/services/layout_geometry.py`, new)
- **Coordinate conventions:** a table's `x`/`y` is its **centre**. A zone's or fixture's `x`/`y` is its **top-left corner**. `rotation_deg` is clockwise about the shape's own centre.
- **Bounding boxes:** collision checks use rotation-aware axis-aligned bounding boxes, with an overlap tolerance of 0.5 so that tables which only touch are allowed. Rotation does not enlarge a round table's box.
- **Issue codes returned by `validate_layout`:**

| Code | Severity |
|---|---|
| `LAYOUT_TABLE_OUT_OF_BOUNDS` | error |
| `LAYOUT_FIXTURE_OUT_OF_BOUNDS` | error |
| `LAYOUT_ZONE_OUT_OF_BOUNDS` | error |
| `LAYOUT_TABLE_OVERLAP` | error |
| `LAYOUT_TABLE_BLOCKED_BY_FIXTURE` | error (blocking fixtures only) |
| `LAYOUT_DUPLICATE_FIXTURE_ID` | error |
| `LAYOUT_TABLE_OUTSIDE_ZONE` | warning |
| `LAYOUT_UNKNOWN_ZONE` | warning |

### 3.3 New and changed endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/events/{event_id}/layout` | Full floor plan: venue size, grid, zones, fixtures, table geometry and issues |
| `PUT` | `/api/v1/events/{event_id}/layout` | Saves geometry for tables, fixtures and venue settings in one call. Returns `422 "Layout has invalid table placement: …"` when there are errors, unless `enforce_validation=false` |
| `POST` | `/api/v1/events/{event_id}/layout/validate` | Dry-run validation of a proposed layout; nothing is saved |
| `GET` | `/api/v1/events/{event_id}/layout/snapshots` | Lists saved layouts, newest first |
| `POST` | `/api/v1/events/{event_id}/layout/snapshots` | Saves the current layout under a name and optional description (`201`) |
| `POST` | `/api/v1/events/{event_id}/layout/snapshots/{snapshot_id}/restore` | Restores a saved layout |
| `DELETE` | `/api/v1/events/{event_id}/layout/snapshots/{snapshot_id}` | Deletes a saved layout (`204`) |
| `DELETE` | `/api/v1/events/{event_id}/tables/{table_id}` | Removes a table. Returns `409` while any plan still seats guests there |
| `PATCH` | `/api/v1/events/{event_id}/plans/{plan_id}/seat` | Chair-level seat change used by drag and drop (see §3.4) |

Existing endpoints that gained fields:
- `POST/PATCH /events`: `fixtures`, `venue_width`, `venue_height`, `grid_size`.
- `PUT /tables` and `PATCH /tables/{id}`: `width`, `height`, `rotation_deg`, `purpose`.

### 3.4 Chair-level seat assignment (`optimization_service.assign_seat`)
Request body (`AssignSeatRequest`): `guest_id`, `target_table_id` (`null` unseats the guest), `target_seat_index` (0–23, optional), `on_occupied` (`"swap"` by default, or `"reject"`), `lock_after_move`.

Behaviour:
- **Empty chair:** the guest is placed there. If no chair is given, they get the lowest free chair.
- **Occupied chair, `swap` mode:** the occupant takes the mover's old chair. If the mover was unassigned, the occupant is unseated instead.
- **The server refuses these cases:**

| Status | Case | Message |
|---|---|---|
| 409 | Guest is locked | — |
| 409 | Occupant of the target chair is locked | "Unlock before swapping" |
| 409 | `on_occupied="reject"` and the chair is taken | "already taken" |
| 422 | Wheelchair user moved to an inaccessible table | — |
| 422 | Chair index ≥ table capacity | "does not exist" |
| 422 | Table is full | — |
| 422 | Move puts guests in conflict at the same table | "Conflict violation…" |
| 422 | Guest is not confirmed | — |

The shared tail of `move_guest` was pulled out into `_rebuild_and_save_plan(...)`, so table moves and chair moves now rebuild, validate, explain and save a plan through the same path.

### 3.5 Optimizer support changes
- `explain.py`: new `_resolve_seat_indices`. Valid, non-colliding chair overrides are honoured first. Remaining guests are packed into the lowest free chairs in a fixed order. Guests who have no table (unseated) are allowed.
- `diagnostics.validate_solution(..., require_full_assignment=True)`: the canvas can save partial plans while someone is mid-rearrangement. **Activating** a plan still requires every confirmed guest to be seated.

### 3.6 Event service (`event_service.py`)
- `create_event` and `update_event` handle fixtures and venue settings. `update_event` now re-validates through `Event.model_validate`, because `model_copy` skips validators. It also keeps zones and fixtures as model instances, which removed a Pydantic serializer warning.
- `put_tables` and `update_table` carry the new geometry fields. `update_table` re-validates the table.
- New methods: `delete_table`, `get_layout`, `validate_layout_request`, `put_layout`, `save_layout_snapshot`, `list_layout_snapshots`, `restore_layout_snapshot` and `delete_layout_snapshot`. `put_layout` also checks that no table refers to a zone that no longer exists.

### 3.7 Repository (`db/base.py`, `db/memory.py`)
- New abstract methods on `EventRepository`, with in-memory implementations: `delete_plan_assignments_for_table`, `save_layout_snapshot`, `get_layout_snapshot`, `list_layout_snapshots` and `delete_layout_snapshot`.
- A future `DynamoDBRepository` will need to implement these methods.

### 3.8 Demo venue (`demo_seed.py`)
The demo venue was rescaled to **2200 × 1500** so that all 44 tables (440 seats) sit at realistic spacing with **zero placement errors**. This is asserted by `test_seeded_demo_venue_has_no_placement_errors`.
- **Zones:** mandap front, royal aisle, grand courtyard, garden pavilion and terrace lounge.
- **Fixtures (`build_demo_fixtures()`):** four perimeter walls, mandap, DJ booth, gift table, dance floor, main buffet, mocktail bar, restrooms, main-aisle pathway, main entrance, garden exit and four pillars.
- **Table purposes:** VIP tables are tagged `vip`, aisle tables `elders` and garden tables `family`.
- Table IDs and counts are unchanged, so seeding stays deterministic and idempotent.

---

## 4. Frontend changes

### 4.1 New components (`frontend/src/components/canvas/`)
| File | Role |
|---|---|
| `FloorPlanTab.tsx` | The tab's controller. Loads the layout, plans and snapshots. Holds the draft layout and detects unsaved changes. Owns undo/redo, table and fixture editing, guest drag and drop, optimizer and plan selection, change highlighting, search and status messages |
| `VenueCanvas.tsx` | SVG renderer and pointer handling: grid, zones, fixtures, tables, chairs, guest labels, selection marquee, panning and zooming. Exposes `zoomIn`, `zoomOut`, `fitToScreen`, `centreOnTable`, `chairAt`, `tableAt` and `isInside` |
| `CanvasToolbar.tsx` | Mode buttons (Select & Move / + Add Table / + Draw Fixture), fixture type, zoom, Fit to Screen, snap and grid size, Colour by Family, Undo/Redo, Save Layout and Discard Changes, unsaved status and error list |
| `TableInspector.tsx` | Editor for the selected table. Removing a table is disabled while guests are seated at it |
| `UnassignedGuestsPanel.tsx` | Unassigned guests as draggable chips. It is also the drop target for unseating |
| `LayoutSnapshotsPanel.tsx` | Name a layout, save it, and restore or delete saved layouts |
| `geometry.ts` | Footprints, bounding boxes, snapping, clamping, chair positions, initials and group hues. Mirrors the backend rules |
| `validateLayout.ts` | Client-side copy of the server's layout rules, used for instant red highlighting |
| `useViewport.ts` | Zoom and pan state, screen↔canvas coordinate conversion, fit and centre |
| `useUndoRedo.ts` | Async command stack (up to 100 entries) |
| `fixtureStyles.ts` | Colours, default sizes and menu order for fixture kinds |

### 4.2 Modified files
- `App.tsx`: new **Floor Plan** tab after Seating Plan. It is keyed by `event_id`, so switching weddings resets it.
- `api/client.ts`: `deleteTable`, `getVenueLayout`, `putVenueLayout`, `validateVenueLayout`, `listLayoutSnapshots`, `createLayoutSnapshot`, `restoreLayoutSnapshot`, `deleteLayoutSnapshot` and `assignSeat`.
- `types/domain.ts`: TypeScript types for every new model and request listed above.
- `test/setup.ts`: a `PointerEvent` polyfill and pointer-capture stubs, because jsdom 25 has no `PointerEvent`.
- `SeatingPlanTab.test.tsx`: test fixtures updated with the new Event and Table fields. No test logic changed.

No new npm or Python dependencies were added.

---

## 5. Design decisions and known limitations

- **Removing a table that still has guests is refused** (409), rather than silently unseating them. The organizer moves or unseats the guests first, and the inspector explains this.
- **Restoring a saved layout** restores geometry only for tables that still exist. Tables created after the snapshot are left where they are, and tables deleted since are not recreated.
- **A partial plan can be saved but not activated.** Activation returns 422 until every confirmed guest is seated.
- **Collision checks are conservative:** they use bounding boxes, so a rotated rectangle can be flagged near a neighbour it does not actually touch. Round tables are not affected.
- **Undoing a seat change replays the reverse move through the server.** A plain move or a chair swap undoes exactly. One case does not: a previously unassigned guest dropped onto an occupied chair bumps the occupant to the unassigned list, and undoing that unseats the mover but leaves the bumped guest on the unassigned list.
- **Table geometry edits are local until saved.** Moves, rotations and resizes are batched into one `PUT /layout`. Adding and removing tables, and all seat changes, take effect on the server immediately.
- **There are no keyboard shortcuts** for undo/redo; use the toolbar buttons.
- **Storage is still in memory.** Snapshots and fixtures are lost on server restart, just like events in Phases 1–3B. The DynamoDB repository remains out of scope.

---

## 6. File inventory

Line counts were measured against the original `shaadisetu-main.zip`.

**Added**
```
backend/app/api/v1/layout.py                              +103
backend/app/services/layout_geometry.py                   +274
backend/tests/test_layout_api.py                          +344
backend/tests/test_seat_assignment_api.py                 +326
frontend/src/components/canvas/FloorPlanTab.tsx          +1207
frontend/src/components/canvas/VenueCanvas.tsx            +901
frontend/src/components/canvas/TableInspector.tsx         +316
frontend/src/components/canvas/geometry.ts                +248
frontend/src/components/canvas/CanvasToolbar.tsx          +230
frontend/src/components/canvas/validateLayout.ts          +139
frontend/src/components/canvas/useViewport.ts             +123
frontend/src/components/canvas/LayoutSnapshotsPanel.tsx   +103
frontend/src/components/canvas/UnassignedGuestsPanel.tsx  +102
frontend/src/components/canvas/useUndoRedo.ts              +71
frontend/src/components/canvas/fixtureStyles.ts            +61
frontend/src/FloorPlanTab.test.tsx                        +747
frontend/src/canvasGeometry.test.ts                       +187
PHASE4_CHANGES.md                                         (this file)
```

**Modified**
```
backend/app/services/event_service.py         +309  -0
backend/app/services/optimization_service.py  +293  -3
backend/app/services/demo_seed.py             +256  -48
backend/app/models/api.py                     +155  -5
backend/app/models/domain.py                  +124  -2
backend/app/optimizer/explain.py               +69  -7
backend/app/db/memory.py                       +60  -0
backend/app/db/base.py                         +25  -0
backend/app/api/v1/venue.py                    +16  -1
backend/app/api/v1/optimize.py                 +12  -0
backend/app/optimizer/diagnostics.py            +9  -2
backend/app/api/v1/router.py                    +2  -0
frontend/src/types/domain.ts                  +145  -1
frontend/src/api/client.ts                     +94  -0
frontend/src/test/setup.ts                     +28  -0
frontend/src/App.tsx                           +21  -1
frontend/src/SeatingPlanTab.test.tsx           +12  -0
DOCUMENTATION.md                               (pointer to this file added in §7)
```

No files were removed.

---

## 7. New tests

### Backend: `tests/test_layout_api.py` (8 tests)
1. `test_tables_receive_canvas_geometry_defaults`: round table, capacity 8 → 104 × 104; rectangular, capacity 10 → 200 × 90.
2. `test_get_layout_returns_full_floor_plan`
3. `test_seeded_demo_venue_has_no_placement_errors`: the demo venue has zero errors and includes walls, an entrance, an exit, the mandap, the dance floor, the buffet and a pathway.
4. `test_put_layout_persists_geometry_and_rejects_overlap`: saves a legal layout; rejects overlapping tables, out-of-bounds tables and tables on the stage; checks that `enforce_validation=false` overrides the rejection.
5. `test_validate_layout_is_a_dry_run`
6. `test_table_outside_its_zone_is_a_warning_not_an_error`
7. `test_layout_snapshots_save_and_restore`: save, restore and delete.
8. `test_delete_table_refuses_while_guests_are_seated`

### Backend: `tests/test_seat_assignment_api.py` (6 tests)
1. `test_unseat_then_reseat_a_guest_into_a_specific_chair`: also checks that activating a partial plan is refused with 422.
2. `test_dropping_a_guest_on_an_occupied_chair_swaps_them`
3. `test_chair_level_rules_are_enforced_server_side`: wheelchair access, a nonexistent chair, a locked mover, and swapping into a locked chair.
4. `test_conflicting_guests_cannot_be_dropped_at_the_same_table`
5. `test_table_capacity_is_enforced_for_chair_drops`
6. `test_explicit_chair_choices_survive_later_edits`

### Frontend: `src/canvasGeometry.test.ts` (12 tests)
- Default footprints match the backend.
- Every chair gets a unique index and sits outside the table.
- Rectangular tables are seated long sides first.
- Rotation enlarges a rectangle's bounding box but not a round table's.
- Tables that only touch are allowed; overlapping tables are not.
- Snapping applies only when it is on.
- A dragged table stays clamped inside the venue.
- Chair labels are formatted correctly.
- Layout validation: a well-spaced plan passes; errors are reported for overlap, out-of-bounds and blocked tables; a table outside its zone is a warning; non-blocking fixtures are ignored.

### Frontend: `src/FloorPlanTab.test.tsx` (10 tests)
1. Renders the venue from above with zones, fixtures, tables and seated guests.
2. Seats an unassigned guest by dragging them onto a specific chair.
3. Unseats a guest dragged from a chair onto the unassigned list, and undoes it.
4. Drags a table, blocks saving while it overlaps, and saves a legal move.
5. Rotates and reconfigures the selected table, shows the new purpose tag (KIDS) on the canvas, and marks the layout as having unsaved changes.
6. Adds a table from the canvas and refuses to delete one that still seats guests.
7. Finds a guest, highlights their seat and lists the whole table.
8. Saves and restores a named venue layout.
9. Asks before discarding unsaved floor-plan changes.
10. Shows a seat change rejected by the backend without losing the plan.

---

## 8. Results

### 8.1 Environment used for verification
- Windows 11 Enterprise, Node `v24.18.0`, npm `11.16.0`.
- Python `3.14.4` in a throwaway virtual environment with fastapi `0.168.3`, pydantic `2.14.4`, ortools `9.15.6755` and pytest `8.4.2`.
- The project specifies Python 3.11 and Node 22; these versions were not available on this machine.

### 8.2 Frontend
| Check | Result |
|---|---|
| `npm run build` (`tsc -b && vite build`) | **Passed** (exit 0): 52 modules; `index.html` 0.49 kB, CSS 21.81 kB (gzip 4.86 kB), JS 286.19 kB (gzip 80.15 kB) |
| `npx vitest run` | **4 files, 30 of 30 tests passed**: App 3, SeatingPlanTab 5, canvasGeometry 12, FloorPlanTab 10 |
| Change from Phase 3B | Tests 8 → 30. Bundle grew by 11 modules and +54.3 kB JS (231.94 → 286.19 kB) for the canvas editor |

### 8.3 Backend
| Check | Result |
|---|---|
| `pytest -q` (all tests) | **63 passed, 2 failed**, 65 collected (51 before Phase 4, plus 14 new) |
| New Phase 4 tests | **14 of 14 passed** |
| `test_seat_assignment_api.py` repeated | 6 consecutive runs, 6 of 6 passed each time |

The 2 failures are in tests that already existed and **are caused by the environment, not by Phase 4**:
1. **`test_health.py::test_health_endpoint_returns_ok`** asserts that `python_version` starts with `"3.11."`. This machine runs `3.14.4`, so the check fails here and will pass on the project's Python 3.11 toolchain.
2. **`test_optimize_api.py::test_400_guest_demo_optimization_and_independent_hard_constraint_audit`** gives the solver 5 seconds for 400 guests. On this machine CP-SAT returns `unknown` within 5 s, and with 20 s it returns `feasible`. The optimizer engine never reads table coordinates, so the rescaled demo venue does not affect it. This is a speed limit of this machine, and the test should pass on the faster reference machine described in DOCUMENTATION.md.

### 8.4 Issues found and fixed during verification
- **Flaky seat-assignment tests.** These failed in roughly half of runs, because the optimizer used 4 parallel search workers and so did not seat guests the same way every time. Sometimes the test picked the wheelchair guest (Farid) as the mover, so the wheelchair rule fired before the conflict or swap rule being tested. Fixed by using `num_search_workers: 1` in the test setup and by picking non-wheelchair guests explicitly. The tests then passed in 6 consecutive runs.
- **Rectangular tables left long sides under-used.** A 10-seat rectangle seated only 3 per long side. Chair placement now uses a pitch-based layout: 4 + 4 on the long sides and 1 + 1 at the ends.
- **Pydantic serializer warning** in `update_event`, from zones passed as dicts into `model_copy`. Fixed by keeping model instances.
- **jsdom has no `PointerEvent`.** Added a test polyfill in `src/test/setup.ts`.
- **TypeScript strictness error** in a test (`revision` possibly undefined). Fixed with `?? 1`.
- **Special-purpose tables were not visually distinct.** The final requirements check found that only VIP and accessible tables had their own look. Added the dashed purple outline, the purpose tag and a legend line, plus a test assertion for it.

---

## 9. How to run

```bash
# Backend (from backend/)
pip install fastapi uvicorn pydantic pydantic-settings httpx ortools pytest
pytest -q
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (from frontend/)
npm install
npm test            # vitest run
npm run build       # tsc -b && vite build
npm run dev         # Vite proxies /api/* to http://127.0.0.1:8000
```

Then open the app, click **Seed Demo Wedding** (or open an existing wedding), and go to the **Floor Plan** tab.
