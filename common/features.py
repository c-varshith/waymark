"""Shared feature builder: the ONLY place features are computed. Training and live scoring both call it."""
from __future__ import annotations
import numpy as np
import pandas as pd
from astral import Observer
from astral.sun import elevation

ROAD = ["road_km", "major_road_km", "junction_count"]
TIME = ["hour_sin", "hour_cos", "dow", "weekend", "sun_elev"]
WEATHER = ["temp", "humidity", "precip", "cloud", "wind"]
FEATURES = ROAD + TIME + WEATHER          # this order is the schema; it is saved with the model
FEATURES_NO_WEATHER = ROAD + TIME


def utc(s):
    """One dtype for every hour_utc so merges never silently miss."""
    return pd.to_datetime(s, utc=True).astype("datetime64[ns, UTC]")


def time_features(hours_utc, tz: str, lat: float, lon: float) -> pd.DataFrame:
    hours = pd.DatetimeIndex(utc(hours_utc))
    local = hours.tz_convert(tz)                          # handles DST and UTC+5:30
    h = np.asarray(local.hour) + np.asarray(local.minute) / 60
    obs = Observer(latitude=lat, longitude=lon)
    sun = [elevation(obs, t) for t in hours.to_pydatetime()]
    dow = np.asarray(local.day_of_week)
    return pd.DataFrame({
        "hour_utc": hours,
        "hour_sin": np.sin(2 * np.pi * h / 24),
        "hour_cos": np.cos(2 * np.pi * h / 24),
        "dow": dow,
        "weekend": (dow >= 5).astype(int),
        "sun_elev": sun,
    })


def hourly_table(weather: pd.DataFrame, tz: str, lat: float, lon: float) -> pd.DataFrame:
    """One row per UTC hour: time features plus weather. Compute once, merge by hour_utc."""
    w = weather.copy()
    w["hour_utc"] = utc(w["hour_utc"])
    assert w["hour_utc"].is_unique, "duplicate hour_utc in weather"
    t = time_features(pd.DatetimeIndex(w["hour_utc"]), tz, lat, lon)
    return t.merge(w[["hour_utc"] + WEATHER], on="hour_utc", how="left", validate="1:1")


def attach_features(df: pd.DataFrame, cells: pd.DataFrame, hourly: pd.DataFrame) -> pd.DataFrame:
    """df has columns cell, hour_utc. Returns df plus FEATURES. Fails loudly on any missing join."""
    df = df.copy()
    df["hour_utc"] = utc(df["hour_utc"])
    out = (df.merge(cells[["cell"] + ROAD], on="cell", how="left", validate="m:1")
             .merge(hourly, on="hour_utc", how="left", validate="m:1"))
    bad = int(out[FEATURES].isna().any(axis=1).sum())
    assert bad == 0, f"{bad} rows have missing features after join"
    return out
