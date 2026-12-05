# WAYMARK Houston cell report — scenario replay — 2026-12-04

- **Generated at:** 2026-12-05T22:13:44.813206+00:00
- **Cell:** 89446c06923ffff
## Centroid

- **Lat:** 29.771732083707768
- **Lon:** -95.3183047028336
## Snapshot

- **Mode:** scenario
- **Snapshot id:** unavailable
- **Hour utc:** 2026-12-04T06:00:00+00:00
- **Local label:** 2026-12-04 00:00 CST
### Weather

- **Source:** scenario_replay
- **Is live:** no
- **Stale:** no
- **Age seconds:** unavailable
- **Fetched at utc:** unavailable
#### Out of range


- **Replay date local:** 2026-12-04
## Risk

- **Index:** 1.8285
- **Flagged:** no
- **Threshold:** 95.0
- **Rank:** 800
- **Of:** 846
## Care

- **Hospital name:** Lyndon B. Johnson General Hospital
- **Hospital emergency:** yes
- **Hospital km:** 4.39972984211909
- **Care gap:** no
- **Priority:** 0.008044906016314756
- **D75 km:** 3.5633346906253607
## Drivers

### Top positive

- feature: dow; label: Day of week; value: 4.0; contribution: 0.06535206895415854; direction: raises
- feature: weekend; label: Weekend; value: 0.0; contribution: 0.009742287462404815; direction: raises
- feature: precip; label: Precipitation; value: 23.8; contribution: 0.0007270620082575229; direction: raises

### Top negative

- feature: hour_cos; label: Hour (cosine); value: 1.0; contribution: -0.5150605948015488; direction: lowers
- feature: major_road_km; label: Major road length; value: 0.0; contribution: -0.5130544121256507; direction: lowers
- feature: road_km; label: Road length; value: 0.7114284045892189; contribution: -0.2790611183907126; direction: lowers

## Prompts


## Limits

- Coverage is limited to Houston.
- The index is a relative ranking, not a probability.
- Replayed or scenario weather is labelled when used.
- Hospital distances are straight-line distances.
- D75 is the 75th percentile of cell-to-nearest-hospital straight-line distances.
- This is a planning view, not dispatch.
- Contributors are model signals, not proven causes.
