"""Small OSM helpers."""
from __future__ import annotations

import subprocess
from pathlib import Path


def osm_snapshot(pbf: Path) -> str | None:
    """Data timestamp stored in a Geofabrik PBF header, or None if osmium can't read it."""
    for key in ("header.option.osmosis_replication_timestamp", "header.option.timestamp"):
        try:
            out = subprocess.run(
                ["osmium", "fileinfo", "-g", key, str(pbf)],
                capture_output=True, text=True, check=True,
            ).stdout.strip()
        except (subprocess.CalledProcessError, FileNotFoundError):
            continue
        if out:
            return out
    return None
