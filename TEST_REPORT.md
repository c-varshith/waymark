# Test report

Date: 2026-12-06 (Asia/Kolkata). The results below are from runs in this workspace unless otherwise stated.

## Full suite

`WAYMARK_REQUIRE_FULL_DATA=1 WAYMARK_WEATHER_SOURCE=replay_shifted:summaries/open_meteo_raw_response.json .venv/bin/python -m pytest -q -rs`: **145 passed, 0 skipped, 0 failed, 2 warnings in 31.55s**. The warnings are the OpenTelemetry `_logs` deprecation and Starlette TestClient's `httpx` deprecation. The full-data gate was enabled and all required pipeline inputs were present in this workspace. The suite includes contract coverage, stale-state handling, action persistence and restart, replay fixture integrity, and temporary frontend-hosting checks.

`python scripts/lint_wording.py`: **0 findings**. Its tests verify the exact four excluded paths, the allowed negated phrases, bare-word failures, and new-document coverage.

`bash scripts/check_protected.sh`: **OK**. The threshold hash is `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`.

## Replay-only load check

`OMP_NUM_THREADS=1 .venv/bin/python scripts/b8_load_check.py`: **300.0 seconds**, 20 WebSocket clients and 30 polls. Weather request count was 0 before and 0 after. Open sockets were 4 before and 3 after clients and the polling connection closed. Sampled process RSS ranged from 264,416 to 265,008 KiB; the first and last samples were 264,416 and 265,008 KiB. The server used replayed weather with refresh disabled.

## Fresh clone

On 2026-12-06 (Asia/Kolkata), cloned the final B8b tree to `/tmp/waymark-b8b-verified`, created a Python 3.12 virtual environment, and installed all pinned requirements successfully. `python -m pipeline.care_build` passed using only tracked setup data: **28 hospitals and 846 cells**.

From that clone, with replay weather and refresh disabled, `.venv/bin/python -m pytest -q -rs` reported **141 passed, 4 skipped, 0 failed, 2 warnings in 28.59s**. The four skips identify missing full-pipeline inputs: `crashes_houston.parquet`; `houston_roads.graphml`; `training_table.parquet` plus crashes and `crash_cells.parquet`; and `training_table.parquet` for worker parity. The tests use the shared `full_data` marker, and `WAYMARK_REQUIRE_FULL_DATA=1` converts missing-input skips to failures.

The fresh clone includes the model files, replay fixture, hospital exclusions, and the four small data inputs needed for setup. The larger road graph and crash-derived inputs remain untracked. See README for rebuild commands and the separate Phase 1 runbook reference.

## Endpoint and persistence checks

The contract checks call the API operations, scenario variants, WebSocket message types, framework documentation routes, and a missing-frontend root. No API operation lacks a saved contract. Static asset hosting is checked against a temporary stub; the real frontend build was not checked.

With stale weather, score and care rows, explanations, and reports carry null flags. The WebSocket emits degraded status without score rows; the change feed exposes historical events and adds no stale snapshot events. Restart checks preserve actions and the public ledger while the in-memory change feed begins empty.

The tracked-content assignment scan found no matching key, secret, or token string assignments. `.env`, `data/app/`, and ZIP paths are ignored. This scan is limited to the pattern and tracked content checked; it is not a comprehensive security audit.
