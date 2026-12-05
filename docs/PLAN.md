# WAYMARK Phase Plan: Backend and Frontend

Dec 6, 2026 · @Varshith

This plan lists every remaining WAYMARK phase for the backend and the frontend, separately, with what to build, the data it uses and the check that closes it.

## Ground rules

The site is a live, always-updating Houston road-risk and care-access planning view; nothing on it is a preset comparison.

**Decisions for this plan**

- The What-if scenario cards are dropped. They compared fixed presets and would be the only static part of an always-updating site.
- Live mode is the default and updates itself. The one optional time control is the replay hour clock (B2, F8), labelled SCENARIO, which runs the real model on saved replay weather.
- The backend is ahead, so backend phases are short checks and additions; most remaining time goes to the frontend.
- The reference frontend supplies design only: palette, type, corner style, state patterns. Every file is written fresh, no code, image, video or text is copied, which keeps decision D2 intact.

**Kept from the reference design (re-typed, not copied)**

| Keep | How it is used |
| --- | --- |
| Asphalt, concrete, guide-sign green, lane yellow palette | Page, panels, status bar, the one primary action in yellow |
| Overpass variable font, 17 px base on desktop, 16 px on phones | Single type family, heavier weight for headings |
| 4 to 6 px sign-like corners, pills only for status chips | Panels, buttons, inputs |
| Double-line sign header | App header |
| Green focus ring, yellow on dark surfaces; skip link | Keyboard access |
| Status chips with an icon and a word | LIVE, REPLAY, SCENARIO, STALE, PASS-style states |
| Skeleton, empty, error banner patterns | Every data panel |
| Reduced-motion rule | Global |
| Detail panel with contribution bars | Cell inspector |
| Footer limits statement | About and status bar |

**Left out of the reference:** the landing page (supplied later and integrated as its own route), sign-in and accounts, the reference's traffic layer code, What-if cards, mocks, Leaflet, Tailwind, and the motion libraries (GSAP, Lenis, Framer Motion). Region reports, driver GPS and the assistant are kept and rebuilt fresh; see Added scope.

**Hard-rules block** (paste at the top of every agent prompt, then add the phase text):

```
You are working in /home/varshith/Downloads/waymark (Python 3.12, one FastAPI process on 127.0.0.1:8000; frontend in web/). You cannot see earlier chat. If anything here conflicts with the repo, stop and report instead of guessing.
HARD RULES
- No retraining. Do not edit models/houston/*, the test split, threshold.json (sha256 53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73), data/processed/cells_train.parquet, data/processed/hospitals_houston.parquet, config/regions.json.
- Houston only. Bind 127.0.0.1. One process.
- Missing data is null, never zero. Never show a fixture as live. Always carry weather.source and weather.is_live.
- Risk index is a relative index, not a probability. Never write probability, likelihood or blackspot %.
- No dispatch, hospital notification, routing, triage or crash-detection wording. Care view is a planning view. Distances are straight-line.
- Do not change scoring or care formulas. Do not copy code, assets or text from any pre-existing frontend.
- Frontend agents: do not open the old frontend folder, its zip or waymark_claude_handoff.zip.
- Do not commit secrets, .env, data/app/, or any zip.
End with: STOP, paste REPORT <phase>. The report must include tests actually run (with counts), git diff --stat, proof that protected files are unchanged, and anything flagged but not fixed.
```

## Phases at a glance

Twenty-one phases in two lanes; both agents run side by side, T+0:00 is your start, and a frontend phase never starts before the backend phase it depends on has passed.

| Phase | Lane | Window (T+) | Needs | Gate to close it |
| --- | --- | --- | --- | --- |
| B0 Contract freeze | Backend | 0:00 to 0:20 | none | Nine contract files saved, tests green |
| B1 Live feed and change feed | Backend | 0:20 to 1:10 | B0 | /api/changes and WS change summary return real diffs |
| B2 Replay hour clock | Backend | 1:10 to 2:10 | B1 | 24-hour profile and six presets match the scores endpoint |
| B3 Explain endpoint | Backend | 2:10 to 3:00 | B0 | Contributions add up to the raw score |
| B4 Cell report | Backend | 3:00 to 3:30 | B3 | JSON and Markdown agree |
| B5 Actions and public ledger | Backend | 3:30 to 4:30 | B0 | One action goes Open to Verified, public view redacted |
| B6 Incident report (stretch) | Backend | 4:30 to 5:00 | B5 | Double submit makes one incident |
| B7 Model card and hosting | Backend | 4:30 to 5:20 | B3 | App served from the one process at / |
| B8 QA and docs | Backend | 5:20 to 6:30 | all B | README, MODEL\_CARD, TEST\_REPORT written from runs |
| F0 Scaffold | Frontend | 0:00 to 0:20 | none | Page shows /api/health through the proxy |
| F1 Design system | Frontend | 0:20 to 1:00 | F0 | Style page shows every component and state |
| F2 Data layer | Frontend | 0:20 to 1:10 | B0, F0 | Live updates arrive by WS, then by polling when WS is cut |
| F3 Live map | Frontend | 1:10 to 2:10 | F1, F2 | 846 cells coloured from the API, recolour on a new snapshot |
| F4 App shell and status bar | Frontend | 1:10 to 1:50 | F1, F2 | Mode, weather and freshness always visible |
| F5 Cell inspector | Frontend | 2:10 to 3:00 | B3, F3 | Click a cell and see contributors |
| F6 Live change feed | Frontend | 2:10 to 3:00 | B1, F3 | New flags appear in the feed within one snapshot |
| F7 Care planner | Frontend | 3:00 to 4:00 | F3 | Ranked list works, including the zero-gap hour |
| F8 Replay hour clock | Frontend | 3:30 to 4:20 | B2, F3 | Scrub the hour and the map follows |
| F9 Actions and public ledger | Frontend | 4:20 to 5:20 | B5, F5 | One action Open to Verified in the UI |
| F10 Report and limits | Frontend | 5:20 to 5:50 | B4, B7 | Report downloads, limits page reads from the model card |
| F11 Polish and freeze | Frontend | 5:50 to 6:30 | all F | Phone and desktop checks pass, demo data seeded |

**Checkpoints:** at T+2:30 the map and inspector show real data; at T+4:20 the care planner works. If either is 30 minutes late, start the cut order in the last section without discussion. T+6:30 to 7:00 is buffer and three rehearsals.

## Backend phases B0 to B2

Each phase is pasted after the hard-rules block. Where a key name differs from a shape below, the saved contract file wins.

### B0 Contract freeze (T+0:00 to 0:20)

**Goal:** the frontend builds against saved real responses, not guesses.

- Run git status, git log and pytest; stop if the tree is dirty or tests fail.
- Write scripts/save\_contract.py that saves one real response per existing endpoint into docs/contract/: health, cells (first 3 features plus a feature count), scores and care\_gaps (first 5 rows plus a row count), hospitals, snapshot\_meta, and one WS message each of type snapshot, status, heartbeat.
- Add tests/test\_contract.py that regenerates each response and compares its key set with the saved file, plus a check of the error shape (status plus detail).
- Confirm the WS origin allow-list includes http://127.0.0.1:5173, http://localhost:5173, http://127.0.0.1:8000 and http://localhost:8000. Never use a wildcard.
- Put the fresh-checkout commands in README Setup, including python -m pipeline.care\_build, because the care output files are gitignored.
- Add scripts/check\_protected.sh: prints the threshold hash and fails on any diff in protected paths.

**Pass when:** pytest passes with the old 63 tests plus the new ones, docs/contract holds nine files, check\_protected.sh prints OK, and one commit is made.

### B1 Live feed and change feed (T+0:20 to 1:10)

**Goal:** the site can show what is changing, not only what the state is.

- Diff each new snapshot against the previous one inside the scoring worker. Never diff when weather is stale or either side is null.
- Keep the last 200 events in memory (an empty list after a restart is expected and documented). Event shape:

```
{"id": 41, "snapshot_id": 17, "hour_utc": "...Z",
 "kind": "newly_flagged | cleared | care_gap_opened | care_gap_closed | riser",
 "cell": "89446c...", "risk_before": 91.2, "risk_after": 96.4, "delta": 5.2,
 "hospital_name": "...", "hospital_km": 4.4}
```

- Add GET /api/changes?limit=50&since\_id=N, newest first. A riser is a cell whose index rose by 3 points or more, at most 5 per snapshot.
- Add a small changes\_summary to every WS snapshot message: flagged\_count, flagged\_delta, care\_gap\_count, care\_gap\_delta, newly\_flagged, cleared and event\_ids. The full-rows message stays as it is.
- Return an ETag equal to the snapshot id on /api/scores and /api/care-gaps and answer If-None-Match with 304, so polling is cheap.
- Add next\_score\_utc to /api/snapshot/meta so the page can show a countdown to the next update.
- Optional, off by default: POST /api/dev/tick, enabled only when WAYMARK\_DEV=1, moves the replay forward one hour so the demo can be rehearsed. Its output is labelled replay everywhere.

**Pass when:** tests cover a diff with two crafted snapshots, a stale snapshot producing no events, since\_id paging, 304 handling and the WS summary; after 3 minutes of running, /api/changes is valid JSON and the weather request count has not risen.

### B2 Replay hour clock (T+1:10 to 2:10)

**Goal:** one honest time control: run the real model on saved replay weather for a chosen hour.

- GET /api/scenario/profile returns 24 rows, one per hour: hour\_utc, hour\_local (0 to 23, America/Chicago), local\_label, flagged\_count, care\_gap\_count, max\_risk. Flagged counts are expected to span 2 to 189.
- GET /api/scenario/presets returns six presets with ids quietest, morning\_rush (08:00), midday (12:00), evening\_rush (17:00), late\_night (23:00) and peak\_flagged. The two data-driven ones come from the profile; ties go to the higher care\_gap\_count.
- GET /api/scores?at=ISO and GET /api/care-gaps?at=ISO return the live shapes with mode scenario, snapshot\_id null, scenario\_hour\_utc set and weather {source scenario\_replay, is\_live false, stale false, age\_seconds null}. The time is floored to the hour; an hour outside the 24 returns 422 hour\_not\_available, a bad timestamp 422 bad\_timestamp.
- Reuse the live feature builder, model and reference unchanged; only the weather row differs. Compute lazily, cache the 24 hours in memory, and never touch live snapshot state, the worker or the weather request counter. Scenario results are never sent over WS.
- Report the hour with the most care gaps; the current live hour has 0, so the demo needs an hour that shows them.

**Pass when:** one hour computed through the scenario function and through the live function with the same weather row gives identical scores; the profile minimum and maximum reproduce; request count stays equal; the report lists the six presets with their flagged and care-gap counts.

## Backend phases B3 to B5

### B3 Explain endpoint (T+2:10 to 3:00)

**Goal:** for any cell, show which model inputs push the index up or down, in model units and never as causes.

- GET /api/explain/{cell}?at=ISO uses booster.predict(X, pred\_contrib=True); the last column is the baseline. Without at it explains the current live snapshot.
- Response:

```
{"cell": "...", "mode": "live|scenario", "model_version": "8-char hash", "weather": {...},
 "risk_index": 96.4, "flagged": true,
 "baseline": -2.31, "raw_score": 0.84, "unit": "model units (log-odds)",
 "contributions": [ {"feature": "junction_count", "label": "Junctions", "value": 12,
                     "contribution": 0.41, "direction": "raises|lowers"} ],   // all 13, sorted by absolute size
 "top_positive": [3 items], "top_negative": [3 items],
 "prompts": [ {"feature": "junction_count", "text": "Check sight lines and signal timing at junctions."} ],
 "caveat": "Contributions describe the model, not proven causes."}
```

- Inspection prompts come from a fixed rule table in api/prompts.py, one sentence per feature group, used only for positive contributions among the top three. Wording is a suggestion to inspect, never a cause.
- Never return a probability. Cache by cell, model hash and hour.
- Errors: unknown cell is 404 cell\_not\_found; stale weather still explains but sets flagged null.

**Pass when:** baseline plus the sum of contributions equals raw\_score within 1e-6 for 20 random cells; the index recomputed from raw\_score against the stored reference equals risk\_index; a repeat call is served from cache; no prompt contains the words cause or because.

### B4 Cell report (T+3:00 to 3:30)

**Goal:** one printable record per cell for an inspection visit.

- GET /api/report/{cell}?at=ISO&format=json|md. Add download=1 to send Content-Disposition.
- JSON holds: title, generated\_at, cell, centroid {lat, lon}, snapshot {mode, snapshot\_id, hour\_utc, local\_label, weather}, risk {index, flagged, threshold 95, rank, of 846}, care {hospital\_name, hospital\_emergency, hospital\_km, d75\_km, care\_gap, priority}, drivers {top\_positive, top\_negative}, prompts, limits.
- Markdown is rendered from the same dict, never composed separately. The limits list lives in api/limits.py and is reused by B7 and the About page.
- Rank 1 is the highest index. When weather is stale, flagged is null and the report says unavailable.

**Pass when:** the JSON and Markdown for three cells carry identical numbers; the report states replay or scenario in its header when it applies; a null stays null and never prints as 0.

### B5 Actions and public ledger (T+3:30 to 4:30)

**Goal:** an accountable loop from a flagged cell to a verified fix, with a redacted public view.

- SQLite at data/app/waymark.db, foreign keys on, WAL on; each change and its audit row are written in one transaction. Tables: actions, action\_updates, audit.
- Action fields: id, cell, area\_label, category (signage, lighting, road\_surface, junction\_review, drainage, speed\_management, other), title (80 characters at most), description (500 at most), owner, priority (low, medium, high), due\_date, status, progress 0 to 100, completion\_note, exception\_reason, reviewer\_note, risk\_index\_at\_creation, snapshot\_hour\_utc, is\_demo, created\_at, updated\_at.
- Endpoints: POST and GET /api/actions, GET and PATCH /api/actions/{id}, GET /api/public/actions. Everything except the public ledger needs the header X-Demo-Role: authority; the UI states this is a demo switch, not authentication.
- Status moves open, in\_progress, completed, verified. Completing needs a completion\_note or an exception\_reason; verifying needs a reviewer\_note; reopening goes back to in\_progress and needs a reason. Progress is typed by a person, never inferred.
- Errors: 403 authority\_role\_required, 409 illegal\_transition, 422 note\_required, 404 action\_not\_found.
- Public ledger rows hold only id as WM-0007, area\_label, category, stage label, progress, last update as a date and is\_demo. They never include cell, description, notes, owner or coordinates.
- A completed action never changes a score; add a test that scores are identical before and after.
- scripts/seed\_demo.py --reset creates five labelled demo actions across all four stages and is safe to run twice.

**Pass when:** one action walks open to verified through the API with audit rows; the public response contains no 15-character cell id (regex) and none of the forbidden keys; illegal moves return their codes; the database survives a restart.

## Backend phases B6 to B8

### B6 Incident report, stretch (T+4:30 to 5:00)

**Goal:** a manual report that survives a restart; cut it first if behind.

- POST /api/incidents takes lat, lon (or a cell), a description of 280 characters or less, and an Idempotency-Key header. The server sets the timestamp and the status unverified.
- A point outside the 846 cells returns 422 out\_of\_coverage. Nothing is stored about the person; the description is stored as plain text and escaped on output.
- The response lists the 3 nearest mapped hospitals with the note emergency capability unverified, using straight-line km.
- GET /api/incidents needs the authority header.

**Pass when:** two submissions with one key create one incident; a restart keeps it; no dispatch or notification wording appears anywhere in the response.

### B7 Model card and hosting (T+4:30 to 5:20)

**Goal:** one process serves both the API and the built site, and the About page has one source of facts.

- GET /api/model/card returns: model type and version hash, the 13 features with a label and group each, cell count 846, threshold 95, the index definition in one sentence, the measured test results exactly as stored in the existing model card (read, not recomputed), data sources with their licences as recorded in data\_manifest.json, care facts (28 hospitals, OSM snapshot time, D75 3.563 km, maximum distance 5.3 km, the two close hospital pairs at 87.5 m and 86.6 m), the limits list from api/limits.py, and the demo-role notice.
- If the test results exist only in a markdown file, write docs/model\_facts.json by hand from it and cite the source line; do not edit anything under models/houston.
- Serve web/dist with StaticFiles after all routes are registered, with index.html as the fallback for client paths, and never shadow /api or /ws. If web/dist is missing, / returns a short JSON saying the frontend is not built.
- One uvicorn process on 127.0.0.1:8000 serves everything; the Vite dev server is used only while building.

**Pass when:** a production build opens at http://127.0.0.1:8000/ and the WS connects through the same origin; the card matches the repo files; protected hashes are unchanged.

### B8 QA and documents (T+5:20 to 6:30)

**Goal:** every claim in the docs is backed by a run.

- Contract: every endpoint is called once and compared with its saved file; new endpoints are saved too.
- Wording lint (scripts/lint\_wording.py) scans api/, web/src, README and docs for probability, likelihood, blackspot, crash detection, triage, and for dispatch or notify unless inside a negation such as not dispatch.
- Null handling: with weather stale, flagged is null on every surface; no endpoint turns a missing value into 0.
- Load: 20 WS clients and one polling client for 5 minutes; no growth in open sockets after they leave; memory steady.
- Restart: the actions database and ledger persist; the change feed starts empty, as documented.
- Secrets: git grep for key, secret and token assignments returns nothing; .env, data/app and any zip are ignored.
- Write README (setup, run, demo, limits), the model card text, and TEST\_REPORT.md listing only tests actually run, with counts and the date.

**Pass when:** the whole suite passes, the lint is clean, the protected-file check prints OK, and TEST\_REPORT.md numbers match a fresh run.

## Frontend phases F0 to F3

Stack: Vite, React and TypeScript in strict mode, MapLibre GL, plain CSS with custom properties, the Overpass variable font bundled locally, Vitest. No router library (hash routes), no Tailwind, no animation library. The app is one page with five views: Map, Care planner, Actions, Public ledger, About. Added scope adds a Region report view, a Driver mode and an Assistant panel, and reserves a Landing route for the page you will supply.

### F0 Scaffold (T+0:00 to 0:20)

**Goal:** an empty app that already talks to the live API.

- Create web/ from the Vite react-ts template only. Install maplibre-gl, @fontsource-variable/overpass, vitest.
- vite.config.ts: host 127.0.0.1, port 5173, strictPort, proxy /api to http://127.0.0.1:8000 and /ws to ws://127.0.0.1:8000 with ws true; build to web/dist.
- Scripts: dev, build, typecheck, test. TypeScript strict, no implicit any.
- Folders: src/api, src/state, src/map, src/panels, src/views, src/ui, src/styles, src/lib.
- Copy docs/contract/\*.json into src/api/fixtures for tests.
- Smoke page prints /api/health and the first WS message type.

**Pass when:** npm run dev shows health ok through the proxy, the WS connects through the proxy without an origin error, and npm run build succeeds.

### F1 Design system (T+0:20 to 1:00)

**Goal:** one small set of tokens and components, re-typed from the reference look, that every view reuses.

| Token | Value | Use |
| --- | --- | --- |
| asphalt | #1E2327 | Text, status bar, side rail |
| ink | #333B42 | Secondary text |
| concrete | #F4F5F3 | Page |
| paper | #FFFFFF | Panels |
| line | #D5D8D2 | Borders |
| lane yellow | #F5B700 | The one primary action, REPLAY chip |
| sign green | #0B6B50 | LIVE chip, focus ring, links |
| steel | #2F5583 | SCENARIO chip |
| brick | #B3412F | Errors, destructive actions |
| grey | #5A6470 | STALE chip, no-data text |

- Risk ramp, five classes at 0 to 20, 20 to 40, 40 to 60, 60 to 80, 80 to 100: #E3EBCB, #F4DB8A, #F1A54B, #D4532E, #7E1B38. Lightness falls steadily, so it reads in greyscale. Flagged (index 95 or more) is an asphalt outline, never colour alone. No data is a grey hatch, #C9CCC6.
- Type: Overpass, 17 px base (16 px under 640 px), headings 700 to 800, numbers in tabular figures. Spacing on a 4 px scale. Corners 4 px on controls and 6 px on panels; pills only for chips.
- Components: Button (primary, secondary, quiet, danger), Chip with icon and word, Panel, Stat, Banner (info, warning, error), Skeleton, EmptyState, ErrorState with Retry, Tabs, Switch, Range slider, Table, Drawer, Dialog with focus trap and Escape, Toast in an aria-live region.
- Focus ring: 3 px sign green, yellow on dark surfaces. Skip link to the main content and to the cell list. Global reduced-motion rule.
- A hidden #/styleguide page shows every component in every state.
- scripts/contrast.mjs reads the tokens and fails below 4.5 to 1 for text and 3 to 1 for UI edges.

**Pass when:** the style page shows all states, the contrast script passes, and tabbing through the page shows a visible ring on every control.

### F2 Data layer (T+0:20 to 1:10)

**Goal:** the page updates itself, and says plainly when it cannot.

- Types come from the saved contract files. The row parser accepts the saved key names and fails loudly in tests if they change.
- Client: one fetch wrapper that turns both error shapes (plain string and code plus message) into one error object with a plain sentence.
- Live store: scores and care-gap rows joined by cell, snapshot meta, weather, link state, and the change feed. Last good data is kept and marked stale rather than cleared.
- Link state machine: connecting, live (WS), polling, offline. WS reconnect waits 1, 2, 4, 8 up to 30 seconds. If no heartbeat arrives for 40 seconds, fall back to polling every 15 seconds with If-None-Match, and try the WS again in the background. Polling pauses while the tab is hidden.
- On a WS snapshot the store applies the rows from the message; on a WS status message it updates mode and weather only.
- Replay hour data lives in a separate slot, so a replay view never overwrites live data (used by F8).
- Formatters: null shows as a dash, never 0; Houston local time through Intl.DateTimeFormat with America/Chicago, UTC shown beside it; km with one decimal; risk index with one decimal.
- Selected cell and active view live in the URL hash so a link restores the screen.

**Pass when:** unit tests cover the parser against every contract file, null formatting, reconnect timing and the 304 path; with the server running, a new snapshot changes the store within one second; killing the WS connection flips the link to polling and back without a reload.

### F3 Live map (T+1:10 to 2:10)

**Goal:** the 846 cells coloured from the API, recolouring itself on every new snapshot.

- One MapLibre instance for the whole app, kept alive across views. Cells come from /api/cells; each feature gets a copy of its cell id as the feature id.
- Colour comes from feature-state, set only for cells whose value changed since the last snapshot. A fill transition of 400 ms, switched off under reduced motion.
- Layers: cell fill by risk class; flagged outline (asphalt, 2.5 px); selected outline (yellow); care-gap outline (dashed green, used by F7); hospital circles, filled for emergency yes and hollow for no or unknown.
- Basemap: OpenStreetMap raster with the attribution visible; after three tile errors or a Plain toggle, fall back to a blank concrete background with the cell outlines. The map credits OpenStreetMap and the weather credits Open-Meteo.
- Hover shows the cell id, index and hospital distance; click selects. Legend lists the five classes, the flagged outline and no data.
- Accessibility: the canvas has a text label and a live region that says, for example, 846 cells, 12 flagged; the selectable list of top cells (F6 and F7) is the keyboard route to a cell.
- Applying a snapshot takes under 50 ms, measured in the console.

**Pass when:** at T+2:30 all 846 cells are coloured from the API, null scores show as no data, a new snapshot recolours without flicker, and the Plain fallback works with the network blocked.

## Frontend phases F4 to F7

### F4 App shell and status bar (T+1:10 to 1:50)

**Goal:** wherever the person is, they can see what the data is and how fresh it is.

- Layout at 1024 px and wider: a header with a double-line sign border, a left rail with the five views, the main area, and a 380 px right panel. Under 1024 px the rail becomes a bottom tab bar with 44 px targets and the right panel stacks under the map.
- A new WAYMARK wordmark and mark drawn fresh in SVG (a hexagon with a route line); the reference logo is not reused.
- Status bar, always visible, shows: mode chip, weather source and age, valid hour in Houston time with UTC beside it, snapshot id, a countdown to the next update from next\_score\_utc, a link dot (live, polling, offline) with its word, flagged count and care-gap count.
- Chip rules: mode live with weather.is\_live true is LIVE; mode live with is\_live false is REPLAY WEATHER (yellow, clock icon, calm tone); mode scenario is SCENARIO with the hour; mode fixture is FIXTURE; stale weather adds STALE and shows flagged as a dash.
- A demo role switch (Public or Authority) in the header with the text: this is a demo switch, not authentication. It sets the X-Demo-Role header and shows or hides the authority screens.
- Banners for degraded health, offline link and stale data, each with the next step in one sentence.
- A footer line on every view: relative index 0 to 100, not a probability; planning view, not dispatch.

**Pass when:** the chip, source and age match the API on a live run and on a replay hour; killing the API shows the offline banner within 45 seconds and recovery clears it; the layout holds at 390 and 1440 px wide.

### F5 Cell inspector (T+2:10 to 3:00)

**Goal:** click a cell and see why the model scores it as it does.

- Header: cell id in a monospace font with a copy button, and the nearest hospital as a plain-language place label.
- Index block: the relative index with one decimal, the words relative index 0 to 100, its class name, the flagged badge when 95 or more, and the rank out of 846. A thin bar marks the 95 threshold.
- Contributors from /api/explain: a diverging bar chart in model units, the top six raising and the top three lowering, with a Show all 13 toggle. Bars carry text values, so colour is never the only signal. The caveat sentence sits under the chart.
- Inspection prompts as a short list titled things to check on site.
- Care block: nearest hospital, emergency tag, straight-line km against D75 as a small bar with the D75 mark, and the care-gap badge.
- Actions: Open report, Download report as Markdown, and Create action (yellow, shown only in the Authority role; it opens the F9 form with the cell, a suggested area label and the current index filled in).
- Live behaviour: when the snapshot id changes, explain is fetched again after a 300 ms debounce, the old content stays visible, and a small updated-at stamp changes; changed numbers get a brief highlight (none under reduced motion).
- States: skeleton on first load, plain error with Retry, 404 cell\_not\_found handled, no selection shows the top-cells list. Escape clears the selection.

**Pass when:** at T+2:30 clicking any of five cells shows real contributors that match the endpoint; a new snapshot updates the panel without a flash of empty content; the panel works by keyboard alone.

### F6 Live change feed (T+2:10 to 3:00)

**Goal:** make the always-updating nature visible, so the page shows what changed and not just the state.

- Summary strip: flagged now with its change since the last snapshot, care gaps now with their change, and the time of the last change.
- Feed titled Changing now, newest first, fed by /api/changes on load and by the WS summary afterwards. Each row has an icon and a word (newly flagged, cleared, care gap opened, care gap closed, riser), the short cell id, the index before and after, the hospital distance when relevant, and a relative time that refreshes every 10 seconds. Clicking a row selects the cell and moves the map to it.
- Filter chips: All, Flags, Care gaps. New rows are highlighted for about 1.5 seconds; a polite live region announces a count such as two new changes, throttled to one message every 15 seconds.
- Empty state: no changes since you opened this page; the model refreshes every minute. A stale snapshot adds no rows and says why.
- Below the feed, a Top cells now list of the ten highest indices, reordered at most once per snapshot. This is also the keyboard route to a cell.

**Pass when:** with the dev tick (or a real hour change), new rows appear within one snapshot, the counts in the strip equal the status bar, and nothing is announced more than once per 15 seconds.

### F7 Care planner (T+3:00 to 4:00)

**Goal:** a ranked planning view of which cells sit farther than most from a listed hospital.

- Label at the top: Planning view, not dispatch. Distances are straight-line. Wording elsewhere says farther than most cells from a listed hospital, never far from care.
- Stat strip: care-gap cells now, D75 3.563 km, flag threshold 95, hospitals 28.
- Left list, right map. The map keeps the same cells, adds dashed green outlines for care gaps and enlarges the hospital circles. A selected cell gets a thin dashed line to its nearest hospital labelled straight-line distance, never a route.
- Ranked list by priority score, highest first, top 50 with a Show all toggle. Row: rank, cell, risk index, hospital name, emergency chip, km against the D75 mark, care-gap badge with icon and word, priority to two decimals.
- Filters: care gaps only, emergency-tagged only, minimum index. Sorting keeps a stable order within one snapshot.
- Zero-gap state: the current live hour has no care gaps. Show the explanation (no cell is both flagged and farther than D75 at this hour), keep the list sorted by priority, and offer a button that jumps to the peak replay hour once F8 exists.
- Selecting a row opens the same inspector care block, with the maximum distance of 5.3 km and the two close hospital pairs noted in a collapsible detail.

**Pass when:** at T+4:20 the ranked list works on live data including the zero-gap hour, the filters change the list and the map together, and no text uses dispatch, routing or triage wording.

## Frontend phases F8 to F11

### F8 Replay hour clock (T+3:30 to 4:20)

**Goal:** the one optional time control, clearly separate from the live view.

- Collapsed by default as a button under the map: Replay an hour of the day. Live stays the default and keeps updating in the background.
- Open state: a 0 to 23 slider in Houston time, 24 small bars of flagged counts from the profile with a mark where care gaps exist, and the six preset chips. The slider has an aria-valuetext such as 17:00 Houston time, 142 flagged.
- While active: the map gets a steel-blue frame, the mode chip reads SCENARIO with the hour, and a banner says: the real model run on saved replay weather for 17:00 Houston time; not a forecast. A Back to live button is always visible.
- Requests use the at parameter with a 150 ms debounce and an abort of the previous request; a failure keeps the last replay and shows a retry. Replay data lives in its own slot, so live data and the change feed are never overwritten.
- The inspector, report and care planner all pass the same hour, and the hour is stored in the URL hash so a link reproduces the view.
- The care planner button for the peak replay hour sets this clock to the peak\_flagged preset.

**Pass when:** scrubbing the slider recolours the map within 300 ms per step, flagged counts equal the profile, and Back to live restores the live snapshot without a reload.

### F9 Actions and public ledger (T+4:20 to 5:20)

**Goal:** from a flagged cell to a verified fix, in the interface, with a public view that shows no private detail.

- Actions (Authority role): a table with filters for status, priority and category and a search box; the list refreshes every 30 seconds and when the tab regains focus.
- Create form in a dialog, opened from the inspector with the cell, the suggested area label and the current index filled in. Fields: title, category, priority, owner, due date, area label, description, each with its character limit.
- Detail drawer: fields, a four-step status line (Open, In progress, Completed, Verified), a progress slider that a person sets, required note fields exactly as the backend demands (completion note or exception reason, reviewer note, reopen reason), and the update timeline.
- Errors from the codes: authority\_role\_required says to switch the demo role; illegal\_transition and note\_required show a sentence beside the field. Nothing is optimistic; the screen changes after the server answers.
- Public ledger (no role needed): one row per action with id, area label, category, stage, progress and last update, a Demo data badge on seeded rows, and a short statement of what is hidden and why. Empty state when there are none.
- A repair never changes a score, and the page says so beside the ledger.

**Pass when:** at T+5:20 one action goes Open to Verified in the browser, the public ledger shows it without a cell id or description, and a refresh keeps it.

### F10 Report and limits (T+5:20 to 5:50)

**Goal:** a printable cell report and an honest About page from one source of facts.

- Report view at #/report/{cell}: built from the JSON as normal elements, never injected HTML. Sections: header with mode, hour and weather chip, risk, care, drivers, things to check, limits. Buttons for Markdown and JSON download; a print stylesheet fits one A4 page.
- About page reads /api/model/card: what WAYMARK is and is not; how the index is built in one paragraph with the 13 features grouped; the measured results exactly as the card states them; data sources with licences and attribution (OpenStreetMap, Open-Meteo, the recorded-incidents dataset as named in the manifest); care facts; the limits list; the demo-role notice.
- Limits are shown near the top, not at the bottom: Houston only, relative index and not a probability, replay weather labelled when used, straight-line distances, the D75 definition, planning view and not dispatch, contributors are model signals and not proven causes.
- If the card cannot load, show a static copy of the limits; a test compares that copy with the saved model card so they cannot drift.

**Pass when:** a report prints on one page, the About figures match the card endpoint character for character, and the limits are visible without scrolling on a laptop.

### F11 Polish and freeze (T+5:50 to 6:30)

**Goal:** a demo that survives a bad network, a small phone and a nervous presenter.

- Sizes: no overlap or clipped text at 390 by 844, 768 by 1024 and 1440 by 900; every touch target 44 px or more.
- Keyboard: every flow works without a mouse; focus order follows the visual order; Escape closes drawers and dialogs and returns focus.
- Screen reader: names on every control, the live region on the map, tables with headers.
- Colour: the contrast script passes; a greyscale screenshot of the ramp stays ordered; no meaning rests on colour alone.
- State audit: a table of every panel against loading, empty, error and stale, each seen once on screen.
- Performance: first map paint under 3 seconds locally; JavaScript under 600 KB gzipped; snapshot apply under 50 ms.
- Offline: block the tile host and the weather host; the plain map, the replay label and the stale banner all appear.
- Wording lint passes on web/src; README gets a frontend section with a screenshot set.
- Seed demo data (B5 script), run the demo three times, record a backup video, then freeze and tag at T+6:30. The last half hour is buffer and rehearsal only.

**Pass when:** the audit table is complete, Lighthouse accessibility scores 95 or more on the Map and Care views, and three rehearsals run start to finish without editing code or data by hand.

## Added scope: region reports, driver GPS, assistant

These three were kept after the first plan. They add roughly 3.75 hours to a 7-hour plan, so they start only after the checkpoint at T+4:20 passes, in the priority order below, and the cut order removes them from the bottom. Live traffic is out of scope: the risk index cannot use it without changing the scoring, so it is not built, shown or credited anywhere.

| Priority | Phase | Lane | Estimate | What it delivers |
| --- | --- | --- | --- | --- |
| 1 | B10 and F13 Region report | Both | 60 min | One printable report for a drawn or chosen area |
| 2 | F14 Driver mode | Frontend | 75 min | Calm caution before entering a higher-index cell, on GPS or a labelled replay |
| 3 | B11 and F15 Assistant | Both | 90 min | Questions answered only from WAYMARK data, with cell ids cited |

### B10 and F13 Region report (60 min)

- Backend GET /api/region/report?bbox=w,s,e,n or a named preset area returns: cell count, flagged count, care-gap count, the 10 highest cells, the most common top contributors across the flagged cells (counted by feature, in model units), the nearest-hospital distance spread, open and verified actions in the area, the snapshot, weather and the limits list. Markdown comes from the same data.
- Frontend: a Region report view where a person drags a box on the map or picks a preset, previews the report, and prints it to PDF with a one-page A4 print stylesheet. No server-side PDF library is added.
- Pass when: the numbers equal a manual count of the same cells from /api/scores, and the report names replay or scenario when it applies.

### F14 Driver mode (75 min)

- A Start and Stop safety mode button. Position stays on the device, and the watch is cleared when the mode stops or the view closes. Mapping a position to a cell uses h3-js in the browser; no position is sent to the server.
- Warning logic is one pure, tested function shared by GPS and replay. Defaults, tunable and not validated: fix age under 15 s, accuracy 40 m or better, speed over 2 m/s, a heading from the device or two fixes 15 m apart, look-ahead 300 m sampled every 50 m skipping the current cell, confirmation on 2 consecutive fixes, a 120 s cooldown, re-arm after 400 m, and no warning when data is stale or outside coverage.
- The message is a calm caution (higher-index area ahead, with the index as a relative number). It never says crash detection, never says danger is predicted, and shows no dispatch or notification wording.
- A replay path along real roads, labelled REPLAY, with a controlled clock, is the demo route, because phone GPS needs HTTPS and the dev server runs on http.
- Tests: approaching, leaving, stationary, poor accuracy, stale, repeated fix, re-entry, outside the area.
- Pass when: replay gives exactly one caution per approach and none while stale.

### B11 and F15 Assistant (90 min)

- Backend POST /api/assistant with a model key kept in the server .env. The assistant can call only read-only WAYMARK tools (scores, explain, care gaps, changes, report, model card) and answers only from what they return, naming the cell ids it used. It refuses medical, dispatch, routing and legal questions with one plain sentence, never states a probability, and is rate-limited per client. No key means the endpoint is disabled and the panel says so.
- Log nothing personal; do not store prompts beyond the request, and say so in the panel.
- Frontend: a side panel with 4 suggested questions, a text box, the cited cell ids as links that select the cell, and a visible line that answers come from WAYMARK data and the model's limits apply.
- Pass when: five prepared questions return answers whose numbers match the endpoints, three out-of-scope questions are refused, and removing the key disables the panel cleanly.

**Landing page.** You will supply it later. Reserve the route #/landing and keep it out of the app shell; it is integrated after F11 and is judged against the same no-copied-code and wording rules.

## Cut order and fallbacks

**Cut in this order if behind:** the whole Added scope section (last to first: assistant, driver GPS, region report), B6 incident report, replay hour bars chart, F9 detail timeline polish, B4 report print stylesheet, F8 replay clock, mobile layout polish. **Never cut:** the status bar labels, the live map with auto-update, the cell inspector, the care planner, one action reaching Verified, and the limits on the About page.

| If this fails | Fall back to |
| --- | --- |
| WebSocket drops or the proxy blocks it | Polling every 15 seconds with ETag; the link dot says polling |
| Open-Meteo is unavailable | Replay weather, labelled REPLAY WEATHER, and the same labels in the report |
| Map tiles fail | Plain background with cell outlines and hospital circles |
| No flagged cell or care gap at demo time | The peak replay hour, labelled SCENARIO, or the dev tick on a rehearsal machine |
| Change feed is empty after a restart | Say so on screen; it fills at the next hour change or tick |
| Projector or phone is small | The 768 px layout with the right panel under the map |

**Settle in writing with the organisers before submitting:**

- The build-start time. The repository records its first commit at 2026-12-05 18:18 +0530, and that alone does not show eligibility.
- That the pre-built model, data pipeline and backend are allowed, and that none of the reference frontend's code, images, video or text is used.
- That the other three team members attend every round, since a missed round disqualifies.
