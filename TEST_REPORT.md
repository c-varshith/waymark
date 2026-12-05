# Test report

Date: 2026-12-06 (Asia/Kolkata). The results below are from runs in this workspace unless otherwise stated.

## Full suite

`OMP_NUM_THREADS=1 .venv/bin/python -m pytest -q`: **145 passed, 2 warnings**. The warnings are the existing OpenTelemetry and Starlette TestClient deprecations. The suite includes contract coverage, stale-state handling, action persistence and restart, replay fixture integrity, and temporary frontend-hosting checks.

`python scripts/lint_wording.py`: **0 findings**. Its tests verify the exact four excluded paths, the allowed negated phrases, bare-word failures, and new-document coverage.

`bash scripts/check_protected.sh`: **OK**. The threshold hash is `53cbc189a1c6864f066fab31cb42cd2d3b3551cc02ba0c764fa1a50da1d95c73`.

## Replay-only load check

`OMP_NUM_THREADS=1 .venv/bin/python scripts/b8_load_check.py`: **300.0 seconds**, 20 WebSocket clients and 30 polls. Weather request count was 0 before and 0 after. Open sockets were 4 before and 3 after clients and the polling connection closed. Sampled process RSS ranged from 264,416 to 265,008 KiB; the first and last samples were 264,416 and 265,008 KiB. The server used replayed weather with refresh disabled.

## Fresh clone

A clone into `/tmp/waymark-b8-fresh`, Python 3.12 virtual environment creation, and dependency installation succeeded. The staged B8 candidate was then applied for the data-dependent checks. The first dependency attempt failed because name resolution was unavailable in the restricted network; the network-enabled retry succeeded.

The data-dependent setup did not pass in the fresh clone: `pipeline.care_build` could not find `data/processed/hospitals_houston.parquet`; contract capture and server startup could not find `data/processed/cells_train.parquet`. With replay weather and refresh disabled, the fresh-clone full test run reported **40 passed, 59 failed, 1 skipped, 45 errors, 2 warnings**. These are fresh-clone results, not the full-data workspace result above.

Some bytecode files are already tracked despite the ignore rule; running Python modified tracked bytecode in the fresh clone. The model files, replay fixture, and hospital exclusions configuration are tracked. The processed cells and hospital tables and `data/raw/hospitals_manual.csv` are not tracked. The care build needs the processed cells and hospitals plus the tracked exclusions configuration; rebuilding the hospital table also needs the manual CSV and OSM inputs. See README for the required inputs.

## Endpoint and persistence checks

The contract checks call the API operations, scenario variants, WebSocket message types, framework documentation routes, and a missing-frontend root. No API operation lacks a saved contract. Static asset hosting is checked against a temporary stub; the real frontend build was not checked.

With stale weather, score and care rows, explanations, and reports carry null flags. The WebSocket emits degraded status without score rows; the change feed exposes historical events and adds no stale snapshot events. Restart checks preserve actions and the public ledger while the in-memory change feed begins empty.

The tracked-content assignment scan found no matching key, secret, or token string assignments. `.env`, `data/app/`, and ZIP paths are ignored. This scan is limited to the pattern and tracked content checked; it is not a comprehensive security audit.
