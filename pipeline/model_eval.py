"""Validation-only evaluation of the saved Houston risk model."""
from __future__ import annotations

import argparse
import json

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from common.config import CONFIG, PROC, ROOT
from common.features import FEATURES, FEATURES_NO_WEATHER, attach_features
from common.inputs import load_inputs
from common.sampling import positives_in, weighted_eval_set
from common.scoring import load_artifacts, risk_percentile


def weighted_metrics(y, w, s):
    return {"pr_auc": float(average_precision_score(y, s, sample_weight=w)),
            "roc_auc": float(roc_auc_score(y, s, sample_weight=w))}


def paired_bootstrap(y, w, a, b, B=200, seed=0):
    rng = np.random.default_rng(seed)
    pi, ni = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    diffs = []
    for i in range(B):
        idx = np.concatenate([rng.choice(pi, len(pi)), rng.choice(ni, len(ni))])
        diffs.append(average_precision_score(y[idx], a[idx], sample_weight=w[idx]) -
                     average_precision_score(y[idx], b[idx], sample_weight=w[idx]))
        if (i + 1) % 25 == 0:
            print(f"bootstrap: {i + 1}/{B}", flush=True)
    return [float(np.mean(diffs)), float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))]


def capture_top_frac(cells, hourly, pos, scorers, fracs=(0.05, 0.10), chunk_hours=150):
    cell_ids = cells["cell"].to_numpy()
    n = len(cell_ids)
    hours = pd.DatetimeIndex(pos["hour_utc"].drop_duplicates().sort_values())
    hits = {k: {f: 0 for f in fracs} for k in scorers}
    for i in range(0, len(hours), chunk_hours):
        hh = hours[i:i + chunk_hours]
        frame = pd.DataFrame({"cell": np.tile(cell_ids, len(hh)), "hour_utc": hh.repeat(n)})
        X = attach_features(frame, cells, hourly)
        y = (X[["cell", "hour_utc"]].merge(pos.assign(y=1), how="left", on=["cell", "hour_utc"])["y"]
             .fillna(0).to_numpy())
        for name, fn in scorers.items():
            score = pd.Series(fn(X), index=X.index)
            rank = score.groupby(X["hour_utc"]).rank(ascending=False, method="average")
            for frac in fracs:
                hits[name][frac] += int(((rank <= frac * n) & (y == 1)).sum())
        print(f"per-hour capture: {min(i + chunk_hours, len(hours))}/{len(hours)} positive hours", flush=True)
    return {k: {str(f): v / len(pos) for f, v in values.items()} for k, values in hits.items()}


def threshold_table(risk, y, w, n_cells):
    base = (w * y).sum() / w.sum()
    result = []
    for threshold in (80, 90, 95, 97, 99):
        flag = risk >= threshold
        share = (w * flag).sum() / w.sum()
        precision = (w * flag * y).sum() / max((w * flag).sum(), 1e-12)
        result.append(dict(threshold=threshold, flagged_share=float(share), flagged_cells_per_hour=float(share * n_cells),
                           precision=float(precision), recall=float((w * flag * y).sum() / (w * y).sum()),
                           lift=float(precision / base)))
    return result


def evaluate_extra_or_test(stage):
    out = ROOT / "models" / "houston"
    threshold_path = out / "threshold.json"
    val_path = out / "metrics_val.json"
    test_path = out / "metrics_test.json"
    marker = out / ".test_evaluation_started"
    if not threshold_path.exists() or not val_path.exists():
        raise SystemExit("STOP: validation metrics and fixed threshold are required")
    threshold_data = json.loads(threshold_path.read_text())
    val_report = json.loads(val_path.read_text())
    if threshold_data["threshold"] != 95 or val_report["chosen_threshold"] != 95:
        raise SystemExit("STOP: fixed threshold is not 95")
    if stage == "test":
        if "bootstrap_model_minus_hist_count" not in val_report:
            raise SystemExit("STOP: validation historical-count comparison is missing")
        if test_path.exists() or marker.exists():
            raise SystemExit("STOP: test evaluation has already been started")
    elif "bootstrap_model_minus_hist_count" in val_report:
        raise SystemExit("STOP: validation historical-count comparison already exists")

    model, ref, schema, manifest = load_artifacts(out)
    if manifest["synthetic"] or schema["positives_source"] != "road_snapped":
        raise SystemExit("STOP: real road-snapped model required")
    no_weather = lgb.Booster(model_file=str(out / "model_noweather.txt"))
    inp = load_inputs()
    if inp["cells_source"] != "real" or inp["positives_source"] != "road_snapped":
        raise SystemExit("STOP: real road-snapped inputs required")
    train = pd.read_parquet(PROC / "training_table.parquet", columns=["cell", "y", "split"],
                            filters=[("split", "==", "train")])
    hist = train.loc[train.y == 1].groupby("cell").size()
    split = "test" if stage == "test" else "val"
    if stage == "test":
        with marker.open("x") as f:
            f.write("Test evaluation started. Do not rerun without explicit user authorization.\n")
        print("test evaluation marked as started; no automatic retries", flush=True)
    sample, total = weighted_eval_set(inp["cell_ids"], split, inp["crashes"], inp["bounds"], m=1_000_000, seed=44)
    X = attach_features(sample, inp["cells"], inp["hourly"])
    y, w = X.y.to_numpy(), X.w.to_numpy()
    scores = {"model": model.predict(X[FEATURES]), "hist_count": X.cell.map(hist).fillna(0).to_numpy()}
    if stage != "test":
        observed = weighted_metrics(y, w, scores["model"])["pr_auc"]
        expected = val_report["weighted_uniform"]["model"]["pr_auc"]
        if not np.isclose(observed, expected, rtol=0, atol=1e-12):
            raise SystemExit(f"STOP: validation reproduction differs: {observed} vs {expected}")
        interval = paired_bootstrap(y, w, scores["model"], scores["hist_count"])
        print("validation paired bootstrap model minus hist_count PR-AUC [mean, lower95, upper95]:", interval, flush=True)
        print("interval includes zero:", interval[1] <= 0 <= interval[2], flush=True)
        val_report["bootstrap_model_minus_hist_count"] = interval
        val_path.write_text(json.dumps(val_report, indent=2))
        print(f"updated {val_path}; threshold unchanged", flush=True)
        return

    scores["no_weather"] = no_weather.predict(X[FEATURES_NO_WEATHER])
    scores["road_km"] = X.road_km.to_numpy()
    metrics = {name: weighted_metrics(y, w, score) for name, score in scores.items()}
    pos = positives_in("test", inp["crashes"], inp["cell_ids"], inp["bounds"], log=lambda *_: None)
    print(f"test population_base_rate={len(pos)/total:.9f} positives={len(pos)} training_sampling_ratio=1:7", flush=True)
    print("test weighted-uniform metrics:", json.dumps(metrics, indent=2), flush=True)
    boot_road = paired_bootstrap(y, w, scores["model"], scores["road_km"])
    print("test paired bootstrap model minus road_km [mean, lower95, upper95]:", boot_road, flush=True)
    boot_hist = paired_bootstrap(y, w, scores["model"], scores["hist_count"])
    print("test paired bootstrap model minus hist_count [mean, lower95, upper95]:", boot_hist, flush=True)
    scorers = {"model": lambda frame: model.predict(frame[FEATURES]),
               "no_weather": lambda frame: no_weather.predict(frame[FEATURES_NO_WEATHER]),
               "road_km": lambda frame: frame.road_km,
               "hist_count": lambda frame: frame.cell.map(hist).fillna(0)}
    capture = capture_top_frac(inp["cells"], inp["hourly"], pos, scorers)
    print("test per-hour capture:", json.dumps(capture, indent=2), flush=True)
    risk = risk_percentile(ref, scores["model"])
    table = threshold_table(risk, y, w, len(inp["cells"]))
    fixed = next(row for row in table if row["threshold"] == threshold_data["threshold"])
    print("test fixed threshold:", json.dumps(fixed), flush=True)
    half = {}
    for label, months in (("jan_jun", (1, 6)), ("jul_dec", (7, 12))):
        positive_count = int(pos.hour_utc.dt.month.between(*months).sum())
        mask = X.hour_utc.dt.month.between(*months).to_numpy()
        half[label] = {"positives": positive_count, "pr_auc": float(average_precision_score(y[mask], scores["model"][mask], sample_weight=w[mask])) if positive_count >= 1000 else None}
    print("test half-year model PR-AUC:", json.dumps(half), flush=True)
    report = {"weighted_uniform": metrics, "population_base_rate": len(pos)/total, "positive_cell_hours": len(pos),
              "training_sampling_ratio": "1:7", "bootstrap_model_minus_road_km": boot_road,
              "bootstrap_model_minus_hist_count": boot_hist, "capture": capture,
              "fixed_threshold": fixed, "half_year_model_pr_auc": half, "retested": False}
    test_path.write_text(json.dumps(report, indent=2))
    print(f"wrote {test_path}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["val", "val-hist", "test"], required=True)
    args = parser.parse_args()
    if args.stage != "val":
        evaluate_extra_or_test(args.stage)
        return
    out = ROOT / "models" / "houston"
    if (out / "threshold.json").exists() or (out / "metrics_val.json").exists():
        raise SystemExit("STOP: validation output already exists")
    model, ref, schema, manifest = load_artifacts(out)
    if manifest["synthetic"] or schema["positives_source"] != "road_snapped":
        raise SystemExit("STOP: model is not a real road-snapped model")
    no_weather = lgb.Booster(model_file=str(out / "model_noweather.txt"))
    inp = load_inputs()
    if inp["cells_source"] != "real" or inp["positives_source"] != "road_snapped":
        raise SystemExit("STOP: real inputs required")
    cells, hourly, bounds = inp["cells"], inp["hourly"], inp["bounds"]
    train = pd.read_parquet(PROC / "training_table.parquet", columns=["cell", "y", "split"], filters=[("split", "==", "train")])
    hist = train.loc[train.y == 1].groupby("cell").size()
    val_sample = pd.read_parquet(PROC / "training_table.parquet", filters=[("split", "==", "val")])
    print("sampled validation PR-AUC (1:7; not comparable to headline):", flush=True)
    for name, booster, features in (("model", model, FEATURES), ("no_weather", no_weather, FEATURES_NO_WEATHER)):
        print(f"  {name}: {average_precision_score(val_sample.y, booster.predict(val_sample[features])):.9f}", flush=True)
    val, total = weighted_eval_set(inp["cell_ids"], "val", inp["crashes"], bounds, m=1_000_000, seed=44)
    X = attach_features(val, cells, hourly)
    y, w = X.y.to_numpy(), X.w.to_numpy()
    scores = {"model": model.predict(X[FEATURES]), "no_weather": no_weather.predict(X[FEATURES_NO_WEATHER]),
              "road_km": X.road_km.to_numpy(), "hist_count": X.cell.map(hist).fillna(0).to_numpy()}
    pos = positives_in("val", inp["crashes"], inp["cell_ids"], bounds, log=lambda *_: None)
    print(f"population_base_rate={len(pos)/total:.9f} positives={len(pos)} training_sampling_ratio=1:7", flush=True)
    metrics = {name: weighted_metrics(y, w, score) for name, score in scores.items()}
    print("weighted-uniform metrics:", json.dumps(metrics, indent=2), flush=True)
    boot = paired_bootstrap(y, w, scores["model"], scores["road_km"])
    print("paired bootstrap model minus road_km PR-AUC [mean, lower95, upper95]:", boot, flush=True)
    print("bootstrap interval includes zero:", boot[1] <= 0 <= boot[2], flush=True)
    scorers = {"model": lambda frame: model.predict(frame[FEATURES]),
               "no_weather": lambda frame: no_weather.predict(frame[FEATURES_NO_WEATHER]),
               "road_km": lambda frame: frame.road_km,
               "hist_count": lambda frame: frame.cell.map(hist).fillna(0)}
    capture = capture_top_frac(cells, hourly, pos, scorers)
    print("per-hour capture:", json.dumps(capture, indent=2), flush=True)
    risk = risk_percentile(ref, scores["model"])
    thresholds = threshold_table(risk, y, w, len(cells))
    print("threshold table:", json.dumps(thresholds, indent=2), flush=True)
    local_hours = pd.DatetimeIndex(X.hour_utc).tz_convert(inp["region"]["tz"]).hour.to_numpy()
    by_hour = {}
    for threshold in (90, 95):
        by_hour[str(threshold)] = {str(h): float(np.sum(w[local_hours == h] * (risk[local_hours == h] >= threshold)) /
                                                       np.sum(w[local_hours == h])) for h in range(24)}
    print("flagged share by local hour:", json.dumps(by_hour, indent=2), flush=True)
    cfg = json.loads(CONFIG.read_text())
    budget = cfg.get("alert_cells_per_hour_max", 50)
    eligible = [row["threshold"] for row in thresholds if row["threshold"] != 80 and row["flagged_cells_per_hour"] <= budget]
    chosen = min(eligible) if eligible else 99
    experimental = not (metrics["model"]["pr_auc"] > metrics["road_km"]["pr_auc"] and
                        capture["model"]["0.1"] > capture["road_km"]["0.1"])
    threshold_output = {"threshold": chosen, "alert_cells_per_hour_max": budget, "table": thresholds,
                        "rule": "smallest non-80 threshold with flagged_cells_per_hour <= budget; fallback 99"}
    (out / "threshold.json").write_text(json.dumps(threshold_output, indent=2))
    report = {"weighted_uniform": metrics, "population_base_rate": len(pos)/total, "positive_cell_hours": len(pos),
              "training_sampling_ratio": "1:7", "bootstrap_model_minus_road_km": boot,
              "capture": capture, "threshold_table": thresholds, "flagged_share_by_local_hour": by_hour,
              "chosen_threshold": chosen, "experimental": experimental}
    (out / "metrics_val.json").write_text(json.dumps(report, indent=2))
    print(f"chosen threshold: {chosen}; budget: {budget}; experimental: {experimental}", flush=True)
    print(f"wrote {out / 'threshold.json'} and {out / 'metrics_val.json'}", flush=True)


if __name__ == "__main__":
    main()
