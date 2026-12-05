"""Pure straight-line hospital distance and care-gap calculations."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1, lon1, lat2, lon2):
    a, b, c, d = (np.radians(x) for x in (lat1, lon1, lat2, lon2))
    x = np.sin((c - a) / 2) ** 2 + np.cos(a) * np.cos(c) * np.sin((d - b) / 2) ** 2
    return EARTH_RADIUS_KM * 2 * np.arcsin(np.sqrt(np.clip(x, 0, 1)))


def nearest_hospital(cells, hospitals):
    if hospitals is None or hospitals.empty:
        return pd.DataFrame({"hospital_km": [None] * len(cells), "hospital_id": [None] * len(cells),
                             "hospital_name": [None] * len(cells), "status": ["unavailable"] * len(cells)})
    coordinates = np.radians(hospitals[["lat", "lon"]].to_numpy(dtype=float))
    distances, indices = BallTree(coordinates, metric="haversine").query(
        np.radians(cells[["lat", "lon"]].to_numpy(dtype=float)), k=1)
    nearest = hospitals.iloc[indices[:, 0]]
    return pd.DataFrame({"hospital_km": distances[:, 0] * EARTH_RADIUS_KM,
                         "hospital_id": nearest.osm_id.to_numpy(), "hospital_name": nearest.name.to_numpy(),
                         "status": "available"})


def d75(hospital_km):
    values = pd.Series(hospital_km).dropna().to_numpy(dtype=float)
    return None if len(values) == 0 else float(np.percentile(values, 75, method="linear"))


def care_gap(risk, threshold, hospital_km, distance_threshold):
    if any(x is None or pd.isna(x) for x in (risk, threshold, hospital_km, distance_threshold)):
        return None
    return bool(risk >= threshold and hospital_km >= distance_threshold)


def priority(risk, hospital_km):
    if any(x is None or pd.isna(x) for x in (risk, hospital_km)):
        return None
    return float(risk / 100 * min(hospital_km / 10, 1))
