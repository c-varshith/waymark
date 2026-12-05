"""Train Houston models and a label-independent validation reference."""
from __future__ import annotations

import json
import platform
import subprocess
from datetime import datetime, timezone
from importlib.metadata import version

import lightgbm as lgb
import numpy as np
import pandas as pd

from common.config import PROC, ROOT, load_region
from common.features import FEATURES, FEATURES_NO_WEATHER, ROAD, TIME, WEATHER, attach_features, hourly_table
from common.sampling import hour_grid, split_bounds, uniform_cell_hours
from common.scoring import sha256

PARAMS = dict(objective="binary", metric=["average_precision", "binary_logloss"], first_metric_only=True,
              learning_rate=0.05, num_leaves=31, min_data_in_leaf=100, feature_fraction=0.8,
              bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0, seed=42, deterministic=True,
              force_row_wise=True, verbosity=-1)


def fit(train, val, features):
    dtrain = lgb.Dataset(train[features], train["y"], feature_name=features)
    dval = lgb.Dataset(val[features], val["y"], reference=dtrain)
    return lgb.train(PARAMS, dtrain, num_boost_round=3000, valid_sets=[dval], valid_names=["val"],
                     callbacks=[lgb.early_stopping(100), lgb.log_evaluation(50)])


def main():
    out = ROOT / "models" / "houston"
    artifacts = ["model.txt", "model_noweather.txt", "reference.npy", "feature_schema.json", "artifact_manifest.json"]
    if any((out / f).exists() for f in artifacts):
        raise SystemExit("STOP: model artifact already exists")
    table_path = PROC / "training_table.parquet"
    train = pd.read_parquet(table_path, filters=[("split", "==", "train")])
    val = pd.read_parquet(table_path, filters=[("split", "==", "val")])
    print("parameters:", json.dumps(PARAMS), flush=True)
    print("training full model", flush=True)
    model = fit(train, val, FEATURES)
    print("full model best_iteration:", model.best_iteration, flush=True)
    print("training no-weather model", flush=True)
    no_weather = fit(train, val, FEATURES_NO_WEATHER)
    print("no-weather model best_iteration:", no_weather.best_iteration, flush=True)
    gains = model.feature_importance(importance_type="gain")
    print("feature importance (gain):", flush=True)
    for name, gain in zip(FEATURES, gains):
        print(f"  {name}: {gain:.6f}", flush=True)
    if gains.sum() <= 0 or gains.max() >= gains.sum():
        raise SystemExit("STOP: feature gain is entirely concentrated on one feature")

    # Reference inputs are read independently of crashes and table labels.
    region = load_region("houston")
    cells = pd.read_parquet(PROC / "cells_train.parquet")
    weather = pd.read_parquet(PROC / "weather_houston.parquet")
    hourly = hourly_table(weather, region["tz"], region["lat"], region["lon"])
    bounds = split_bounds(region["train_start_utc"])
    ref_keys = uniform_cell_hours(cells["cell"].to_numpy(), hour_grid(bounds, "val"), n=200_000, seed=43)
    ref_features = attach_features(ref_keys, cells, hourly)
    ref = np.sort(model.predict(ref_features[FEATURES], num_iteration=model.best_iteration))
    quantiles = np.quantile(ref, [0, .5, .9, .95, .99, 1])
    print("reference size:", len(ref), "nan:", int(np.isnan(ref).sum()), flush=True)
    print("reference quantiles:", dict(zip(["min", "median", "p90", "p95", "p99", "max"], quantiles.tolist())), flush=True)
    if len(ref) < 100_000 or not np.isfinite(ref).all() or not ((ref > 0) & (ref < 1)).all():
        raise SystemExit("STOP: reference fails size, finite or score range checks")

    out.mkdir(parents=True, exist_ok=True)
    model.save_model(str(out / "model.txt"), num_iteration=model.best_iteration)
    no_weather.save_model(str(out / "model_noweather.txt"), num_iteration=no_weather.best_iteration)
    np.save(out / "reference.npy", ref)
    ranges = {f: {"min": float(train[f].min()), "p1": float(train[f].quantile(.01)),
                  "p99": float(train[f].quantile(.99)), "max": float(train[f].max())} for f in FEATURES}
    schema = {"features": FEATURES, "road": ROAD, "time": TIME, "weather": WEATHER,
              "weather_units": {"temp": "degC", "humidity": "%", "precip": "mm", "cloud": "%", "wind": "km/h"},
              "time_rules": "local hour + minute/60; Monday=0; sun elevation at hour start at road-box centroid",
              "region": region["name"], "tz": region["tz"], "centroid": [region["lat"], region["lon"]],
              "h3_res": region["h3_res"], "train_window": [str(x) for x in bounds["train"]],
              "split_rule": "UTC year; half-open windows", "negative_ratio": 7,
              "seeds": {"sampling": 42, "reference": 43}, "positives_source": "road_snapped",
              "cells_source": "real", "params": PARAMS, "best_iteration": model.best_iteration,
              "no_weather_best_iteration": no_weather.best_iteration, "feature_ranges": ranges}
    (out / "feature_schema.json").write_text(json.dumps(schema, indent=2))
    manifest = {"sha256": {f: sha256(out / f) for f in ("model.txt", "reference.npy", "feature_schema.json")},
                "versions": {"python": platform.python_version(), **{p: version(p) for p in
                    ("lightgbm", "numpy", "pandas", "astral", "h3", "scikit-learn")}},
                "git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                "created_utc": datetime.now(timezone.utc).isoformat(), "synthetic": False}
    (out / "artifact_manifest.json").write_text(json.dumps(manifest, indent=2))
    print("artifact manifest:", json.dumps(manifest, indent=2), flush=True)
    sample = val[FEATURES].iloc[:1000]
    original = model.predict(sample, num_iteration=model.best_iteration)
    loaded = lgb.Booster(model_file=str(out / "model.txt")).predict(sample)
    diff = float(np.max(np.abs(original - loaded)))
    print(f"reload parity: rows={len(sample)} max_abs_difference={diff:.12g} tolerance=1e-9", flush=True)
    if len(sample) != 1000 or diff > 1e-9:
        raise SystemExit("STOP: model reload predictions differ")
    print("reload parity: PASS", flush=True)


if __name__ == "__main__":
    main()
