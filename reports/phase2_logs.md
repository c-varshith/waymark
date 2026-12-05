# Phase 2: recovered summaries

The original console logs were not found in the workspace. The following summaries were reconstructed read-only from the saved Phase 2 tables; they are not verbatim original logs.

`cells_train.parquet` summary:

```text
{'cells': 846, 'road_km_sum': 2068.6, 'major_km_sum': 570.6, 'junctions': 8378}
```

Crash-assignment summary, comparing `crash_cells.parquet` with `crashes_houston.parquet`:

```text
kept: 27587 unassigned: 151 retention_pct: 99.5 kept_assigned_different_h3: 130
```

The saved assignment file does not retain discard reasons or distances. The supplied Phase 2 summary reported that zero were dropped for being more than 100 m from a road and that 151 were dropped because their assigned cells were not in the table; those reasons cannot be independently recovered from the saved files.

The `phase3-model-v1` tag points to commit `24b5e2c680747112aa0b47fab3f914006ef72628`, which records the Phase 3 artifacts and their training code. The artifacts were built from the working tree on top of the earlier commit recorded in their manifest.
