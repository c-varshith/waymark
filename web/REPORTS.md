# Frontend phase reports

## F2 — Data layer

**Existing work found:** the uncommitted F2 implementation was already in `web/src/api/{client.ts,contracts.ts,contracts.test.ts}`, `web/src/lib/{format.ts,hash.ts}`, `web/src/state/{instance.ts,live.ts,live.test.ts}`. I built on these files; I did not redo the scaffold or design-system work from F0/F1.

- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (5 files, 46 tests); `npm run build` passed. Vite emitted a large-chunk advisory (1,349.68 kB JS, 381.85 kB gzip).
- **Browser/API:** installed Chrome loaded the production app from the single local API origin using replay weather. Headless DOM showed `REPLAY WEATHER`, live link state, snapshot id, and `846 cells`; `/api/health` returned `ok`, source `replay_shifted`, `is_live: false`. A rehearsal tick changed the rendered snapshot id from 1 to 2 in 160 ms. Store tests cover WebSocket snapshot/status/heartbeat parsing, last-good retention, polling fallback, ETag/304, replay isolation, and reconnect timing.
- **Pass gate:** unit checks for saved data contracts, null formatting, reconnect schedule, and 304 passed. The live snapshot update and polling fallback behavior passed. A browser-driven socket cut/recovery was **NOT RUN**; Playwright is not installed, and no socket-only fault injection was performed.
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; threshold SHA256 remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`. No protected path was edited.
- **Flagged:** `docs/STATUS.md` is absent. The Vite build reports the current JS bundle exceeds its 500 kB advisory threshold; the plan's F11 gzip limit remains to be checked.
- **Commit:** `0fbfc87` (`F2: add live API data layer`).

## F3 — Live map

- **Implementation:** one MapLibre map instance reads `/api/cells`, joins score and care rows by `cell`, paints risk/flag/care-gap states through feature-state, retains selection by URL hash, includes emergency-marked hospital circles, attribution, legend, selectable top cells, and a plain-background fallback. Compact cell ids now keep enough leading characters to distinguish adjacent Houston cells.
- **Work carried forward:** the map needs its existing status bar and app shell to run through the production server. Those shell primitives are included as early integration; the F4 role-switch, responsive-layout, and offline/recovery gates remain for F4.
- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (5 files, 46 tests); `npm run build` passed. `npm run contrast` passed all 23 checks. Vite still reports the JS chunk advisory (1,349.68 kB minified, 381.85 kB gzip).
- **Pass gate:** Chrome showed the 846-cell map and live snapshot. A rehearsal snapshot changed the browser snapshot id and 503 of 846 cells were repainted in 1.0 ms (below 50 ms). A top-cell selection updated the hash and selected-cell panel. Blocking `tile.openstreetmap.org` triggered the plain map fallback and its explanatory notice; the 846-cell live-region label remained. Null class is covered by unit tests.
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; the threshold hash remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`. No protected path was edited.
- **Flagged:** MapLibre requested `/assets/maplibre-gl-worker.mjs?v=6.21.0`, which returned 404 in the backend log even though the map rendered in Chrome. Investigate before freeze if it affects other browsers. Keyboard-only selection was not manually exercised.
- **Commit:** `18b700a` (`F3: render live Houston risk map`).

## F4 — App shell and status bar

- **Implementation:** Added the Public/Authority demo switch, with the API client attaching `X-Demo-Role: authority` only in Authority mode. Public mode hides Actions; the header states this is a demo switch, not authentication. The existing shell keeps the status, weather source and age, Houston/UTC hour, snapshot, update countdown, flagged and care-gap counts, degraded/stale/offline notices, and limits footer visible.
- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (5 files, 47 tests); `npm run build` passed; `npm run lint` completed with 3 existing Oxlint warnings (state update in an effect, and two fast-refresh export warnings); `python scripts/lint_wording.py` reported 0 findings. The build reports a 1,350.49 kB JS chunk (382.11 kB gzip) advisory.
- **Browser gate:** At 1440 px, the left rail remained vertical, the details panel measured 380 px, and document width matched viewport. At 390 px, the rail became a bottom row and there was no horizontal overflow. Public hid Actions; Authority showed it. In replay-shifted mode the UI showed `REPLAY WEATHER`, source `replay_shifted`, weather age, valid Houston/UTC hour, and snapshot information consistent with `/api/health` and `/api/snapshot/meta`. With the API stopped, the offline banner appeared after 42.5 seconds; after restart it cleared within 9 seconds and the live snapshot resumed.
- **Pass gate:** Layout and outage/recovery checks passed. The true-live-weather variant was **NOT RUN** because Open-Meteo was already daily-rate-limited; the replay-shifted live snapshot was verified. Scenario-hour chip verification is deferred until F8 provides the frontend scenario clock; the current API run remained labelled replay weather.
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; threshold SHA256 remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`; `git diff --stat -- models/ data/` was empty.
- **Flagged:** MapLibre's worker module still returned 404 in the backend log although the map rendered. Oxlint emitted the three warnings named above. The true-live weather and scenario-hour UI checks remain outstanding as noted under the gate.
- **Commit:** `e9a27a4` (`F4: add status shell and demo role switch`).

## F7 — Care planner

- **Implementation:** Added the ranked care view with D75 and threshold summary, 28 listed hospitals, priority-ranked rows (top 50/show all), care-gap/emergency/minimum-index filters, and selected-cell hospital details. The same MapLibre instance shows dashed care-gap outlines, larger hospital markers, a dashed straight-line connector for the selected cell, and dims cells outside the active filters. D75 is displayed as 3.563 km. Missing care data stays unavailable rather than displaying zero.
- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (7 files, 50 tests); `npm run build` passed; `npm run lint` completed with 3 existing warnings in `state/instance.ts` and `ui/components.tsx`; `npm run contrast` passed all 23 checks; `python scripts/lint_wording.py` reported 0 findings. The build emits `maplibre-gl-worker-BIfDCW5g.mjs` (524.31 kB) and the app JS is 1,359.52 kB (384.57 kB gzip), with Vite's large-chunk advisory.
- **Browser gate:** On the live API snapshot with replay-shifted weather, the page displayed 846 ranked cells, 50 rows by default and 846 with Show all, D75 3.563 km, threshold 95, 28 hospitals, and the zero-gap explanation. Selecting a cell showed its nearest listed hospital, emergency tag, and straight-line distance. The care-gap filter produced the expected empty state for this hour. At 1440 px, the view had no horizontal overflow and the map was 734 px high; at 390 px, list and map stacked at 390 px with no overflow. The bundled worker endpoint returned HTTP 200 and the browser had no console errors.
- **Pass-when gate:** The ranked live list and zero-gap state render; filters update the displayed list and corresponding map emphasis; wording lint passes. **Passed.** The peak-replay button is present but inactive until F8 adds the replay clock.
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; threshold SHA256 remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`; `git diff --stat -- models/ data/` was empty.
- **Flagged:** Three pre-existing Oxlint warnings remain. Peak-replay navigation depends on F8. The worker 404 noted under F3 is resolved by bundling MapLibre's worker URL.
- **Commit:** pending.
