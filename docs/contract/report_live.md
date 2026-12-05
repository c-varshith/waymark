# WAYMARK Houston cell report — replay weather

- **Generated at:** 2026-12-05T22:13:44.663754+00:00
- **Cell:** 89446c06923ffff
## Centroid

- **Lat:** 29.771732083707768
- **Lon:** -95.3183047028336
## Snapshot

- **Mode:** live
- **Snapshot id:** 1
- **Hour utc:** 2026-12-05T22:00:00+00:00
- **Local label:** 2026-12-05 16:00 CST
### Weather

- **Stale:** no
- **Age seconds:** 4
- **Fetched at utc:** 2026-12-05T22:13:40.859840870+00:00
- **Source:** replay_shifted
- **Is live:** no
#### Out of range


- **Replay date local:** unavailable
## Risk

- **Index:** 19.2565
- **Flagged:** no
- **Threshold:** 95.0
- **Rank:** 780
- **Of:** 846
## Care

- **Hospital name:** Lyndon B. Johnson General Hospital
- **Hospital emergency:** yes
- **Hospital km:** 4.39972984211909
- **Care gap:** no
- **Priority:** 0.08472339770476625
- **D75 km:** 3.5633346906253607
## Drivers

### Top positive

- feature: hour_cos; label: Hour (cosine); value: -0.5000000000000004; contribution: 0.20101781529084242; direction: raises
- feature: sun_elev; label: Sun elevation; value: 14.431069445460011; contribution: 0.022577876596145675; direction: raises
- feature: hour_sin; label: Hour (sine); value: -0.8660254037844384; contribution: 0.005261882178344077; direction: raises

### Top negative

- feature: major_road_km; label: Major road length; value: 0.0; contribution: -0.6340531473762389; direction: lowers
- feature: dow; label: Day of week; value: 5.0; contribution: -0.32825305605553917; direction: lowers
- feature: road_km; label: Road length; value: 0.7114284045892189; contribution: -0.3053024072501782; direction: lowers

## Prompts


## Limits

- Coverage is limited to Houston.
- The index is a relative ranking, not a probability.
- Replayed or scenario weather is labelled when used.
- Hospital distances are straight-line distances.
- D75 is the 75th percentile of cell-to-nearest-hospital straight-line distances.
- This is a planning view, not dispatch.
- Contributors are model signals, not proven causes.
