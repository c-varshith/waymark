# Houston model card: data coverage notes

- Sample training negatives only from 2016-07-01 UTC onward, and keep all training, validation, and test sampling within the usable window ending 2022-12-31 UTC. January–May 2016 have no recorded Houston incidents; June has incomplete coverage. The configured `train_start_utc` must be enforced by the Phase 3 sampler.
- February and March 2023 are flagged as coverage gaps. These months are outside the training, validation, and test window. The sharp decline after January 2023 may indicate a change in the source feed.
- March–August 2020 shows reduced incident counts. This may reflect COVID-era traffic changes or changes in the source feed; keep these months and do not interpolate. A later sensitivity experiment can compare validation PR-AUC with and without these months.
- Positive cell-hours from the crash audit are a proxy before road snapping. Phase 2 must report the count after discarding crashes more than 100 m from a road.
- These are recorded incidents from MapQuest and Bing, not police crash data.
- Heights Hospital (`w568022245`), Sam Houston Memorial Hospital (`w568011302`), and the former Sunset/Southern Pacific Hospital (`w568032649`) are excluded as separate additions: current operations have not been established. The existing nearby `w568022244` row carries conflicting Heights and Saint Joseph names and its operation and emergency status require review; proximity alone does not verify its status.
- Texas Children's Hospital at the Texas Medical Center is a manually sourced addition. Its emergency center serves children; its representative coordinate is approximate. Sources are recorded in `data/raw/hospitals_manual.csv`.

## Phase 3: Houston relative risk index

### Purpose and scope

This Houston-only model ranks H3 resolution-9 road cell-hours by a **relative index**, from 0 to 100. It concerns recorded MapQuest and Bing incidents, not police crash data; a negative means no recorded incident. It is not a crash probability and has no calibration claim. It is intended for exploratory comparison and prioritization. It is not crash detection, not dispatch, and not triage; no hospital notifications or reduced-casualty claims are made. It has not been validated outside Houston.

### Inputs and design

Inputs are US Accidents incident records (CC BY-NC-SA 4.0; confirm dataset terms), Open-Meteo weather (CC BY 4.0), and OpenStreetMap roads (ODbL 1.0, snapshot 2026-12-04T21:21:30Z). The source and file hashes are in `data_manifest.json`. There are 27,738 Houston incident records, 27,587 crash-to-cell assignments, 846 road cells, and 61,368 weather hours. The 151 unassigned incidents are 0.544% of the records. The supplied Phase 2 summary attributes these to edge cells and reports that the 100 m road snap dropped none; its detailed snap log is not available in the saved artifacts, so those causes have not been independently verified here. A distance-based quality filter was not demonstrated.

Road features count service roads in `road_km`, but exclude them from `major_road_km` and junction counting. Road geometry from the 2026 snapshot is applied to 2016–2022 incident history. The March–August 2020 dip is retained; Houston incident coverage effectively ends in January 2023. Weather is one point for the entire city, so within-hour cell differences come from road features and interactions. Weather has no demonstrated benefit in these comparisons: the no-weather model is marginally higher on test, and no interval was computed for their difference. Feature gain is mainly road structure and time of day.

Training uses UTC hours from 2016-07-01 up to 2021-01-01; validation is 2021 and test is 2022. The July start avoids the leading coverage gap and June ramp. The sampled table has seven uniform negatives per positive, drawn within each split with seed 42. Its 12.5% positive share is not the population base rate. The raw model scores are on that sampled scale and are not probabilities.

The reference contains 200,000 uniformly sampled 2021 cell-hours, drawn without using labels. The index is the percentage of reference scores less than or equal to a raw score. It reflects 2021 Houston conditions and local-hour patterns; applying it in Bengaluru is unvalidated demonstration use.

### Validation and test results

Weighted-uniform evaluation estimates the cell-hour population; the test results below are the held-out performance evidence for this model, not a guarantee of future performance. Validation has 3,703 positive cell-hours and a 0.000499665 base rate; test has 3,969 and a 0.000535558 base rate.

| Scorer | Val PR-AUC | Test PR-AUC | Val ROC-AUC | Test ROC-AUC | Val top-5% capture | Test top-5% capture | Val top-10% capture | Test top-10% capture |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Full model | 0.002674 | 0.002272 | 0.778398 | 0.753343 | 0.265190 | 0.237843 | 0.411018 | 0.388259 |
| No weather | 0.002645 | 0.002312 | 0.778233 | 0.754173 | 0.263570 | 0.236835 | 0.404807 | 0.384732 |
| Road length | 0.001529 | 0.001607 | 0.718953 | 0.723873 | 0.210640 | 0.210632 | 0.355388 | 0.355757 |
| Historical count | 0.002029 | 0.002005 | 0.785641 | 0.774014 | 0.248717 | 0.238347 | 0.437753 | 0.417486 |

The model beats road length in PR-AUC and top-10% capture on both splits. Its PR-AUC is 1.32 times historical count on validation and 1.13 times on test; historical count has higher ROC-AUC and top-10% capture on both splits. On test it also has marginally higher top-5% capture. These comparisons do not establish the cause of the model's global ranking advantage.

Paired bootstrap mean model-minus-road-length PR-AUC differences and 95% intervals are 0.001155 [0.000989, 0.001317] for validation and 0.000673 [0.000545, 0.000819] for test. Model-minus-historical-count differences are 0.000657 [0.000512, 0.000835] and 0.000273 [0.000157, 0.000397]. The intervals exclude zero, but resampling individual cell-hours ignores within-hour and within-day correlation and may understate uncertainty. Validation and test samples are limited; the test model PR-AUC is 15.0% lower than validation. Test January–June PR-AUC is 0.002462 and July–December is 0.002107; half-year intervals were not measured, so these numbers do not establish a trend.

The runbook's two road-length comparisons give `experimental=false`; this flag does not mean the model beats historical count on every metric.

### Threshold and workload

The validation workload rule chose index threshold 95: it was the smallest permitted threshold with average flagged cells per hour within the budget of 50. The table's 95 threshold flagged 42.488 cells per hour on validation and 42.228 on test. At this fixed threshold:

| Measure | Validation | Test |
|---|---:|---:|
| Flagged share | 0.050222 | 0.049914 |
| Precision | 0.003119 | 0.003006 |
| Recall | 0.313530 | 0.280171 |
| Lift | 6.242919 | 5.613038 |

Almost all flagged cell-hours have no recorded incident. The workload budget is an average, not an hourly cap: on validation, about 16% of cells are flagged at 08:00 local and 0% from 23:00 through 03:00. Test flagged shares by local hour were not measured. The test sampled-set PR-AUC and full test threshold table were not measured. No test rerun was performed to fill these gaps.

### Training and provenance

The full model stopped at iteration 45 under the all-metric early-stopping callback when logloss stopped improving; logged sampled-validation average precision was still improving. The no-weather model stopped at iteration 42. The saved artifacts were built from the working tree on top of commit `e608145279bbfe921b69b11654959103306e0a39`; that prior commit alone does not identify all training code. Artifact hashes, library versions and feature schema are in `models/houston/`.
