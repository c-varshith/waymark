"""Phase 1 — hospitals: turn the osmium GeoJSON export into one clean table.

Run from the repo root:  python -m pipeline.hospitals
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd
from shapely.geometry import shape

from common.config import PROCESSED, RAW, load_region
from common.osm import osm_snapshot

GEOJSON = RAW / "osm" / "houston_hospitals.geojson"
MANUAL = RAW / "hospitals_manual.csv"
PBF = RAW / "osm" / "texas-latest.osm.pbf"
OUT = PROCESSED / "hospitals_houston.parquet"
REVIEW = PROCESSED / "hospitals_review_pairs.csv"
AUDIT = PROCESSED / "hospitals_audit.json"
CLOSE_M = 150


def osm_id(props: dict, feat: dict) -> str | None:
    t, i = props.get("@type"), props.get("@id")
    if t and i is not None:
        return f"{str(t)[0]}{i}"
    return str(feat["id"]) if feat.get("id") else None


def haversine_m(lat1, lon1, lat2, lon2):
    r = 6_371_000.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


def main() -> int:
    west, south, east, north = load_region("houston")["hospital_bbox"]
    if not GEOJSON.exists():
        sys.exit(f"{GEOJSON} not found: run  bash scripts/osm_extract.sh")

    features = json.loads(GEOJSON.read_text())["features"]
    rows, no_geometry = [], 0
    for k, feat in enumerate(features):
        geom = feat.get("geometry")
        if not geom:
            no_geometry += 1
            continue
        props = feat.get("properties") or {}
        g = shape(geom)
        if not g.is_valid:
            g = g.buffer(0)
        pt = g.representative_point()
        rows.append({
            "osm_id": osm_id(props, feat) or f"unknown{k}",
            "geom_type": geom["type"],
            "name": props.get("name") or props.get("name:en") or "unnamed",
            "emergency": props.get("emergency") or "unknown",
            "lat": pt.y,
            "lon": pt.x,
        })
    df = pd.DataFrame(rows)
    n_features = len(df)
    df = df.drop_duplicates("osm_id")
    df = df.loc[~df.assign(_k=list(zip(df["name"].str.lower(), df["lat"].round(5), df["lon"].round(5))))
                .duplicated("_k")].reset_index(drop=True)
    n_dedup = len(df)
    df = df[df["lon"].between(west, east) & df["lat"].between(south, north)].reset_index(drop=True)
    n_clipped = len(df)
    manual_count = 0
    if MANUAL.exists():
        manual = pd.read_csv(MANUAL, dtype={"osm_id": str, "emergency": str})
        required = {"osm_id", "name", "emergency", "lat", "lon", "source_url", "coordinate_source_url"}
        if not required.issubset(manual.columns) or manual[list(required)].isna().any().any():
            sys.exit("FAIL: manual hospital entries lack required fields")
        if manual["osm_id"].duplicated().any() or manual["osm_id"].isin(df["osm_id"]).any():
            sys.exit("FAIL: duplicate manual hospital identifiers")
        if not (manual["lon"].between(west, east) & manual["lat"].between(south, north)).all():
            sys.exit("FAIL: manual hospital outside hospital box")
        manual_count = len(manual)
        manual["geom_type"] = "manual_point"
        df = pd.concat([df, manual[df.columns]], ignore_index=True)
    if n_clipped == 0:
        print("FAIL: zero hospitals; do not continue (missing data must not become a zero distance)")
        return 1

    df["osm_snapshot_utc"] = osm_snapshot(PBF) or "unknown"
    lat, lon = df["lat"].to_numpy(), df["lon"].to_numpy()
    d = haversine_m(lat[:, None], lon[:, None], lat[None, :], lon[None, :])
    i, j = np.where(np.triu(d < CLOSE_M, k=1))
    pairs = pd.DataFrame({
        "a_id": df["osm_id"].to_numpy()[i], "a_name": df["name"].to_numpy()[i],
        "b_id": df["osm_id"].to_numpy()[j], "b_name": df["name"].to_numpy()[j],
        "distance_m": d[i, j].round(0),
    })

    PROCESSED.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    pairs.to_csv(REVIEW, index=False)
    audit = {
        "features_with_geometry": n_features, "features_without_geometry": no_geometry,
        "after_exact_dedup": n_dedup, "after_clip_to_hospital_box": n_clipped,
        "manual_entries_added": manual_count,
        "manual_source_file": str(MANUAL.relative_to(RAW.parent.parent)) if MANUAL.exists() else None,
        "hospital_box": [west, south, east, north],
        "by_geometry": df["geom_type"].value_counts().to_dict(),
        "emergency_tag": df["emergency"].value_counts().to_dict(),
        "unnamed": int((df["name"] == "unnamed").sum()),
        "close_pairs_for_hand_review": int(len(pairs)),
        "osm_snapshot_utc": df["osm_snapshot_utc"].iloc[0],
    }
    AUDIT.write_text(json.dumps(audit, indent=2))
    print(json.dumps(audit, indent=2))
    print(f"wrote {OUT} and {REVIEW.name} ({len(pairs)} pairs within {CLOSE_M} m to check by hand)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
