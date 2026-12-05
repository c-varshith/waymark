# Houston model card: data coverage notes

- Sample training negatives only from 2016-07-01 UTC onward, and keep all training, validation, and test sampling within the usable window ending 2022-12-31 UTC. January–May 2016 have no recorded Houston incidents; June has incomplete coverage. The configured `train_start_utc` must be enforced by the Phase 3 sampler.
- February and March 2023 are flagged as coverage gaps. These months are outside the training, validation, and test window. The sharp decline after January 2023 may indicate a change in the source feed.
- March–August 2020 shows reduced incident counts. This may reflect COVID-era traffic changes or changes in the source feed; keep these months and do not interpolate. A later sensitivity experiment can compare validation PR-AUC with and without these months.
- Positive cell-hours from the crash audit are a proxy before road snapping. Phase 2 must report the count after discarding crashes more than 100 m from a road.
- These are recorded incidents from MapQuest and Bing, not police crash data.
- Heights Hospital (`w568022245`), Sam Houston Memorial Hospital (`w568011302`), and the former Sunset/Southern Pacific Hospital (`w568032649`) are excluded as separate additions: current operations have not been established. The existing nearby `w568022244` row carries conflicting Heights and Saint Joseph names and its operation and emergency status require review; proximity alone does not verify its status.
- Texas Children's Hospital at the Texas Medical Center is a manually sourced addition. Its emergency center serves children; its representative coordinate is approximate. Sources are recorded in `data/raw/hospitals_manual.csv`.
