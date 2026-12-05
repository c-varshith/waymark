# Phase 3 model-card notes (validation only)

- The saved full model stopped at iteration 45 when the all-metric early-stopping callback reached its logloss limit, while sampled validation average precision improved in the subsequent logged iterations. The model was retained without retraining.
- The raw model scores were trained on a 1:7 positive-to-negative sample and are not population crash probabilities. The served percentile is a relative index against the validation reference, not a calibrated probability.
- The artifacts were generated from the working tree on top of commit `e608145279bbfe921b69b11654959103306e0a39`; the manifest's commit alone does not identify all training code.
- Weather features have low gain relative to the leading road and time features. Sampled validation PR-AUC: full 0.382976436, no-weather 0.381443994. Weighted-uniform validation PR-AUC: full 0.0026743543965277714, no-weather 0.0026453048475976746. One weather observation is shared by all cells in an hour.
- Validation paired-bootstrap model-minus-road-length PR-AUC interval: [0.000988635612984611, 0.0013170304372588136]; it does not include zero. Validation metrics are not test results.
- Historical count has higher validation ROC-AUC and top-10% within-hour capture than the model; the model has higher validation PR-AUC and top-5% capture. The paired-bootstrap model-minus-historical-count validation PR-AUC interval is [0.0005121426227543345, 0.0008348584481196676].
- Weather showed no demonstrated benefit in the comparison: no interval was computed for the full model versus no-weather model.
- At threshold 95, validation precision is approximately 0.31%, with lift approximately 6.2. The threshold meets the workload budget on average; flagged shares vary by local hour, approximately 16% at 08:00 and 0% at 23:00 through 03:00. Do not infer a cause from this pattern.
- The reference reflects Houston's local-hour patterns. Applying it in Bengaluru is demonstration-only and does not establish performance there.
