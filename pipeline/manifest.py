"""Phase 1 — write data_manifest.json.

Run from the repo root (after the other steps):  python -m pipeline.manifest
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from common.config import PROCESSED, RAW, ROOT
from common.osm import osm_snapshot

MANIFEST = ROOT / "data_manifest.json"
PBF = RAW / "osm" / "texas-latest.osm.pbf"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def entry(path: Path) -> dict | None:
    if not path.exists():
        return None
    return {
        "path": str(path.relative_to(ROOT)),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
        "file_modified_utc": datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(timespec="seconds"),
    }


def audit(name: str) -> dict | None:
    p = PROCESSED / name
    return json.loads(p.read_text()) if p.exists() else None


def main() -> None:
    weather_raw = sorted(p for p in (RAW / "weather").rglob("*") if p.is_file())
    datasets = {
        "us_accidents": {
            "source_url": "https://www.kaggle.com/datasets/sobhanmoosavi/us-accidents",
            "license": "CC BY-NC-SA 4.0 (confirm on the dataset page; cite the authors as the page asks)",
            "description": "Recorded incidents from MapQuest and Bing feeds, Feb 2016 to Mar 2023; not police crash data",
            "raw_file": entry(RAW / "US_Accidents_March23.csv"),
            "processed_file": entry(PROCESSED / "crashes_houston.parquet"),
            "audit": audit("crashes_audit.json"),
        },
        "weather": {
            "source_url": "https://archive-api.open-meteo.com/v1/archive",
            "license": "CC BY 4.0, free API for non-commercial use; attribution: Weather data by Open-Meteo.com",
            "description": "Hourly UTC history, one point for Houston; degC, %, mm, %, km/h",
            "raw_files": [entry(p) for p in weather_raw],
            "processed_file": entry(PROCESSED / "weather_houston.parquet"),
            "audit": audit("weather_audit.json"),
        },
        "osm_roads": {
            "source_url": "https://download.geofabrik.de/north-america/us/texas-latest.osm.pbf",
            "license": "ODbL 1.0; attribution: OpenStreetMap contributors",
            "osm_snapshot_utc": osm_snapshot(PBF),
            "source_file": entry(PBF),
            "extract": entry(RAW / "osm" / "houston_roads.osm"),
            "processed_file": entry(PROCESSED / "houston_roads.graphml"),
            "audit": audit("roads_audit.json"),
        },
        "osm_hospitals": {
            "source_url": "https://download.geofabrik.de/north-america/us/texas-latest.osm.pbf",
            "license": "ODbL 1.0; attribution: OpenStreetMap contributors",
            "osm_snapshot_utc": osm_snapshot(PBF),
            "extract": entry(RAW / "osm" / "houston_hospitals.geojson"),
            "manual_additions": entry(RAW / "hospitals_manual.csv"),
            "processed_file": entry(PROCESSED / "hospitals_houston.parquet"),
            "audit": audit("hospitals_audit.json"),
        },
    }
    manifest = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "region": "houston",
        "note": "file_modified_utc is a proxy for retrieval time",
        "datasets": datasets,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2, default=str))
    missing = [k for k, v in datasets.items() if v.get("audit") is None or v.get("processed_file") is None]
    print(f"wrote {MANIFEST}")
    if missing:
        print("WARNING: incomplete entries (run the earlier steps first):", ", ".join(missing))


if __name__ == "__main__":
    main()
