import numpy as np, pandas as pd, pytest, lightgbm as lgb
from pathlib import Path
from common.features import FEATURES, time_features
from common.sampling import split_bounds, hour_grid, training_table, uniform_cell_hours
from common.scoring import risk_percentile

ART = Path("models/houston")
B = split_bounds("2016-07-01")
exp = lambda h: np.sin(2 * np.pi * h / 24)


def test_dst_and_half_hour_offsets():
    t = time_features(pd.DatetimeIndex(["2021-03-14T07:00Z", "2021-03-14T08:00Z"]), "America/Chicago", 29.76, -95.37)
    assert np.allclose(t.hour_sin, [exp(1), exp(3)])           # 02:00 is skipped on the DST day
    k = time_features(pd.DatetimeIndex(["2021-01-01T00:00Z"]), "Asia/Kolkata", 12.97, 77.59)
    assert np.isclose(k.hour_sin[0], exp(5.5))                 # UTC+5:30 handled by hour + minute/60


def test_sun_elevation_sign():
    t = time_features(pd.DatetimeIndex(["2021-06-21T18:00Z", "2021-06-21T06:00Z"]), "America/Chicago", 29.76, -95.37)
    assert t.sun_elev[0] > 70 and t.sun_elev[1] < 0


def _toy():
    cells = np.array([f"c{i}" for i in range(200)])
    rng = np.random.default_rng(0)
    hrs = pd.date_range("2016-01-01", "2022-12-31 23:00", freq="h", tz="UTC")
    crashes = pd.DataFrame({"cell": rng.choice(cells, 4000), "hour_utc": hrs[rng.integers(0, len(hrs), 4000)]})
    return cells, crashes


def test_training_table_rules():
    cells, crashes = _toy()
    tt = training_table(cells, crashes, B, ratio=7, seed=42, log=lambda *_: None)
    assert not tt.duplicated(["cell", "hour_utc"]).any()                    # no negative equals a positive
    assert tt.hour_utc.min() >= pd.Timestamp("2016-07-01", tz="UTC")        # nothing before train_start_utc
    assert tt.hour_utc.max() < pd.Timestamp("2023-01-01", tz="UTC")
    for sp, g in tt.groupby("split"):
        a, b = B[sp]
        assert g.hour_utc.between(a, b, inclusive="left").all()             # each row inside its own split window
        assert (g.y == 0).sum() == 7 * (g.y == 1).sum()
    again = training_table(cells, crashes, B, ratio=7, seed=42, log=lambda *_: None)
    pd.testing.assert_frame_equal(tt, again)                                # seed 42 reproducible


def test_splits_do_not_overlap():
    g = {s: set(hour_grid(B, s)) for s in B}
    assert not (g["train"] & g["val"]) and not (g["val"] & g["test"]) and not (g["train"] & g["test"])


def test_uniform_sample_has_no_label_dependence():
    cells, _ = _toy()
    u = uniform_cell_hours(cells, hour_grid(B, "val"), 5000, seed=43)
    assert len(u) == 5000 and not u.duplicated().any() and set(u.columns) == {"cell", "hour_utc"}


def test_risk_percentile_monotone_and_bounded():
    ref = np.sort(np.random.default_rng(0).random(10_000))
    r = risk_percentile(ref, np.linspace(0, 1, 101))
    assert np.all(np.diff(r) >= 0) and r.min() >= 0 and r.max() <= 100


@pytest.mark.skipif(not (ART / "model.txt").exists(), reason="model artifacts not built yet")
def test_artifacts_consistent():
    from common.scoring import load_artifacts
    booster, ref, schema, man = load_artifacts(ART)       # verifies hashes, schema, feature names, sorted reference
    assert booster.num_feature() == len(FEATURES) and len(ref) >= 100_000 and not np.isnan(ref).any()
    X = pd.DataFrame(np.random.default_rng(0).random((50, len(FEATURES))), columns=FEATURES)
    c = booster.predict(X, pred_contrib=True)             # Phase 7 explanations depend on this
    assert c.shape[1] == len(FEATURES) + 1
    assert np.allclose(c.sum(axis=1), booster.predict(X, raw_score=True), atol=1e-6)


@pytest.mark.full_data('data/processed/training_table.parquet', 'data/processed/crashes_houston.parquet', 'data/processed/crash_cells.parquet')
def test_train_serve_feature_parity():
    from common.features import hourly_table, attach_features
    from common.inputs import load_inputs
    inp = load_inputs(log=lambda *_: None)
    tt = pd.read_parquet("data/processed/training_table.parquet").sample(50, random_state=1)
    w = pd.read_parquet("data/processed/weather_houston.parquet")
    r = inp["region"]
    for _, row in tt.iterrows():
        one = w[pd.to_datetime(w.hour_utc, utc=True) == row.hour_utc]       # live-style: one hour at a time
        h1 = hourly_table(one, r["tz"], r["lat"], r["lon"])
        f = attach_features(pd.DataFrame({"cell": [row.cell], "hour_utc": [row.hour_utc]}), inp["cells"], h1)
        np.testing.assert_allclose(f[FEATURES].iloc[0].to_numpy(float), row[FEATURES].to_numpy(float))
