# Frontend phase reports

## F2 — Data layer

**Existing work found:** the uncommitted F2 implementation was already in `web/src/api/{client.ts,contracts.ts,contracts.test.ts}`, `web/src/lib/{format.ts,hash.ts}`, `web/src/state/{instance.ts,live.ts,live.test.ts}`. I built on these files; I did not redo the scaffold or design-system work from F0/F1.

- **Checks:** `npm run typecheck` passed; `npm test -- --reporter=dot` passed (5 files, 46 tests); `npm run build` passed. Vite emitted a large-chunk advisory (1,349.68 kB JS, 381.85 kB gzip).
- **Browser/API:** installed Chrome loaded the production app from the single local API origin using replay weather. Headless DOM showed `REPLAY WEATHER`, live link state, snapshot id, and `846 cells`; `/api/health` returned `ok`, source `replay_shifted`, `is_live: false`. Store tests cover WebSocket snapshot/status/heartbeat parsing, last-good retention, polling fallback, ETag/304, replay isolation, and reconnect timing.
- **Pass gate:** unit checks for saved data contracts, null formatting, reconnect schedule, and 304 passed. Polling fallback is covered by unit tests. A browser-driven forced snapshot change within one second and a browser-driven socket cut/recovery were **NOT RUN**; Playwright is not installed, and the headless Chrome smoke check only verified the rendered initial snapshot. The live store was receiving the backend snapshot when inspected.
- **Protected files:** `bash scripts/check_protected.sh` printed `OK`; threshold SHA256 remained `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`. No protected path was edited.
- **Flagged:** `docs/STATUS.md` is absent. The Vite build reports the current JS bundle exceeds its 500 kB advisory threshold; the plan's F11 gzip limit remains to be checked.
- **Commit:** `637a867` (`F2: add live API data layer`).
