"""Next-3-hours feature table for 3 sample cells + unit/range check against training.

    python -m scripts.weather_table [--response summaries/open_meteo_raw_response.json] [--now ISO]

Without --response it fetches live from Open-Meteo. Uses common.features when astral is installed;
otherwise falls back to a local re-implementation (sun_elev then uses the NOAA formula and is approximate).
"""
from __future__ import annotations

import argparse, json
from pathlib import Path

import numpy as np
import pandas as pd

from api.weather import EXPECTED_UNITS, WeatherClient, next_hours, parse_payload, range_report
from common.config import PROCESSED, ROOT, load_region

ROAD = ["road_km", "major_road_km", "junction_count"]
WEATHER = ["temp", "humidity", "precip", "cloud", "wind"]
FEATURES = ROAD + ["hour_sin", "hour_cos", "dow", "weekend", "sun_elev"] + WEATHER


def _noaa_sun_elev(ts: pd.Timestamp, lat: float, lon: float) -> float:
    jc = (ts.to_julian_date() - 2451545.0) / 36525.0
    r = np.radians
    gml = (280.46646 + jc * (36000.76983 + jc * 0.0003032)) % 360
    gma = 357.52911 + jc * (35999.05029 - 0.0001537 * jc)
    ecc = 0.016708634 - jc * (0.000042037 + 0.0000001267 * jc)
    ctr = (np.sin(r(gma)) * (1.914602 - jc * (0.004817 + 0.000014 * jc))
           + np.sin(r(2 * gma)) * (0.019993 - 0.000101 * jc) + np.sin(r(3 * gma)) * 0.000289)
    app = gml + ctr - 0.00569 - 0.00478 * np.sin(r(125.04 - 1934.136 * jc))
    ob = 23 + (26 + (21.448 - jc * (46.815 + jc * (0.00059 - jc * 0.001813))) / 60) / 60
    ob += 0.00256 * np.cos(r(125.04 - 1934.136 * jc))
    dec = np.arcsin(np.sin(r(ob)) * np.sin(r(app)))
    y = np.tan(r(ob) / 2) ** 2
    eqt = 4 * np.degrees(y * np.sin(2 * r(gml)) - 2 * ecc * np.sin(r(gma))
                         + 4 * ecc * y * np.sin(r(gma)) * np.cos(2 * r(gml))
                         - 0.5 * y * y * np.sin(4 * r(gml)) - 1.25 * ecc ** 2 * np.sin(2 * r(gma)))
    mins = ts.hour * 60 + ts.minute + ts.second / 60
    ha = ((mins + eqt + 4 * lon) % 1440) / 4 - 180
    cz = np.sin(r(lat)) * np.sin(dec) + np.cos(r(lat)) * np.cos(dec) * np.cos(r(ha))
    return float(90 - np.degrees(np.arccos(cz)))


def build_features(cells, weather, tz, lat, lon):
    try:
        from common.features import attach_features, hourly_table
        exact = True
    except ImportError:
        exact = False
    if exact:
        hourly = hourly_table(weather, tz, lat, lon)
        df = cells[["cell"]].merge(pd.DataFrame({"hour_utc": weather["hour_utc"]}), how="cross")
        return attach_features(df, cells, hourly), "common.features (exact, astral)"
    h = pd.DatetimeIndex(weather["hour_utc"])
    local = h.tz_convert(tz)
    hh = np.asarray(local.hour) + np.asarray(local.minute) / 60
    dow = np.asarray(local.day_of_week)
    t = pd.DataFrame({"hour_utc": h, "hour_sin": np.sin(2 * np.pi * hh / 24), "hour_cos": np.cos(2 * np.pi * hh / 24),
                      "dow": dow, "weekend": (dow >= 5).astype(int),
                      "sun_elev": [_noaa_sun_elev(x, lat, lon) for x in h]})
    hourly = t.merge(weather[["hour_utc"] + WEATHER], on="hour_utc", validate="1:1")
    df = cells[["cell"]].merge(pd.DataFrame({"hour_utc": weather["hour_utc"]}), how="cross")
    out = df.merge(cells[["cell"] + ROAD], on="cell").merge(hourly, on="hour_utc")
    return out, "local fallback (astral not installed; sun_elev from NOAA formula, approximate)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--response"); ap.add_argument("--now"); ap.add_argument("--cells")
    a = ap.parse_args()
    r = load_region("houston")
    if a.response:
        raw = json.loads(Path(a.response).read_text())
        weather, units = parse_payload(raw), raw["hourly_units"]
        src = f"saved response {a.response}"
    else:
        c = WeatherClient()
        assert c.refresh(), c.last_error
        weather, src = c.frame, "live Open-Meteo fetch"
        units = c.units
    now = pd.Timestamp(a.now, tz="UTC") if a.now else pd.Timestamp.now(tz="UTC")
    win = next_hours(weather, now, 3)
    cp = Path(a.cells) if a.cells else PROCESSED / "cells_train.parquet"
    cells = pd.read_parquet(cp) if cp.exists() else pd.read_csv(ROOT / "summaries" / "cells_head3.csv")
    cells = cells.sort_values("cell").head(3).reset_index(drop=True)
    feats, how = build_features(cells, win, r["tz"], r["lat"], r["lon"])
    feats = feats.sort_values(["cell", "hour_utc"])
    pd.set_option("display.width", 250, "display.max_columns", 30)
    print(f"weather source: {src}\nfeature builder: {how}\nnow (UTC): {now}\n")
    show = feats[["cell", "hour_utc"] + FEATURES].copy()
    show["hour_utc"] = show["hour_utc"].dt.strftime("%m-%d %H:%M")
    print(show.round(3).to_string(index=False))
    schema = json.loads((ROOT / "models" / "houston" / "feature_schema.json").read_text())
    if units:
        print("\nunits returned vs expected:")
        for v, want in EXPECTED_UNITS.items():
            print(f"  {v:22s} {units[v]:6s} expected {want:6s} {'OK' if units[v] == want else 'MISMATCH'}")
    print("\nrange check, next 3 hours (all 13 features) vs training feature_ranges:")
    print(range_report(feats, schema["feature_ranges"], FEATURES).round(2).to_string(index=False))
    print("\nrange check, full fetched window of", len(weather), "hours (weather only):")
    rep = range_report(weather, schema["feature_ranges"], WEATHER)
    print(rep.round(2).to_string(index=False))
    for c in WEATHER:
        over = weather[(weather[c] > schema["feature_ranges"][c]["max"]) | (weather[c] < schema["feature_ranges"][c]["min"])]
        for _, row in over.iterrows():
            print(f"  OUT OF TRAINING MIN/MAX: {c}={row[c]} at {row['hour_utc']}")
    stats = json.loads((ROOT / "summaries" / "training_weather_stats.json").read_text())["statistics"]
    print("\nlive window mean vs training mean (z = diff / training std):")
    for c in WEATHER:
        print(f"  {c:9s} live {weather[c].mean():7.2f}  train {stats[c]['mean']:7.2f}  z={(weather[c].mean()-stats[c]['mean'])/stats[c]['std']:+.2f}")

    from common.features import attach_features, hourly_table
    keys = cells[["cell"]].merge(pd.DataFrame({"hour_utc": win["hour_utc"]}), how="cross")
    independent = attach_features(keys, cells, hourly_table(win, r["tz"], r["lat"], r["lon"]))
    actual = feats.sort_values(["cell", "hour_utc"]).reset_index(drop=True)
    independent = independent.sort_values(["cell", "hour_utc"]).reset_index(drop=True)
    ordered = schema["features"]
    expected = {x["name"]: x["dtype"] for x in json.loads(
        (ROOT / "summaries" / "training_feature_dtypes.json").read_text())["features_in_order"]}
    print("\nfeature parity: column order matches schema:", FEATURES == ordered)
    pd.testing.assert_frame_equal(actual[["cell", "hour_utc"] + ordered],
                                  independent[["cell", "hour_utc"] + ordered])
    print("feature parity: common.features values and dtypes match: PASS")
    print("feature dtypes (actual / training):")
    mismatches = []
    for name in ordered:
        dtype = str(independent[name].dtype)
        match = dtype == expected[name]
        if not match:
            mismatches.append(name)
        print(f"  {name}: {dtype} / {expected[name]} {'OK' if match else 'DIFF'}")
    print("dtype mismatches:", mismatches or "none")


if __name__ == "__main__":
    main()
