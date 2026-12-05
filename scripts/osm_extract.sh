#!/usr/bin/env bash
# Phase 1 — cut Houston roads and hospitals out of the Geofabrik Texas extract.
set -euo pipefail
cd "$(dirname "$0")/.."

OSM=data/raw/osm
SRC="$OSM/texas-latest.osm.pbf"
URL="https://download.geofabrik.de/north-america/us/texas-latest.osm.pbf"

command -v osmium >/dev/null || { echo "osmium not found: sudo dnf install osmium-tool"; exit 1; }
mkdir -p "$OSM"

if [[ ! -s "$SRC" ]]; then
  echo "Downloading Texas extract (about 700 MB)..."
  curl -L -C - --fail -o "$SRC" "$URL"
fi

size=$(stat -c %s "$SRC")
if (( size < 400000000 )); then
  echo "ERROR: $SRC is only $size bytes; the download looks truncated. Rerun this script to resume it."
  exit 1
fi

# Optional integrity check. A mismatch can also mean Geofabrik published a newer extract since you downloaded.
if curl -sf "$URL.md5" -o "$OSM/texas-latest.osm.pbf.md5"; then
  (cd "$OSM" && md5sum -c texas-latest.osm.pbf.md5) || echo "WARNING: md5 mismatch (truncated file or newer upstream extract)"
fi

bbox() {
  python - "$1" <<'PY'
import json, sys
r = json.load(open("config/regions.json"))["houston"]
print(",".join(str(x) for x in r[sys.argv[1]]))
PY
}
ROADS_BBOX=$(bbox bbox)
HOSP_BBOX=$(bbox hospital_bbox)
echo "road box:     $ROADS_BBOX"
echo "hospital box: $HOSP_BBOX"
echo "snapshot:     $(osmium fileinfo -g header.option.osmosis_replication_timestamp "$SRC" || true)"

echo "== roads"
osmium extract -b "$ROADS_BBOX" --strategy complete_ways --overwrite \
  -o "$OSM/houston_box.osm.pbf" "$SRC"
osmium tags-filter --overwrite -o "$OSM/houston_roads.osm" "$OSM/houston_box.osm.pbf" \
  w/highway=motorway,motorway_link,trunk,trunk_link,primary,primary_link,secondary,secondary_link,tertiary,tertiary_link,unclassified,residential,living_street,service

echo "== hospitals"
osmium extract -b "$HOSP_BBOX" --strategy smart --overwrite \
  -o "$OSM/houston_hospital_box.osm.pbf" "$SRC"
osmium tags-filter --overwrite -o "$OSM/houston_hospitals.osm.pbf" "$OSM/houston_hospital_box.osm.pbf" \
  nwr/amenity=hospital nwr/healthcare=hospital
osmium export --overwrite -f geojson --attributes=type,id \
  -o "$OSM/houston_hospitals.geojson" "$OSM/houston_hospitals.osm.pbf"

ls -lh "$OSM"/houston_*
echo "done"
