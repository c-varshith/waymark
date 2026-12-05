"""Download weather, roads and hospitals. Run from the repo root:

    python download_data.py weather
    python download_data.py roads
    python download_data.py hospitals
"""
import json
import sys
from pathlib import Path

import requests
import osmnx as ox

ox.settings.overpass_url = "https://maps.mail.ru/osm/tools/overpass/api/interpreter"
ox.settings.requests_timeout = 180
ox.settings.use_cache = True
ox.settings.cache_folder = "data/cache"
RAW = Path("data/raw")
BOXES = {  # west, south, east, north
    "houston": (-95.4215, 29.7154, -95.3181, 29.8054),
    "bengaluru": (77.5485, 12.9266, 77.6407, 13.0166),
}


def weather(years=range(2016, 2023)):
    out = RAW / "weather"
    out.mkdir(parents=True, exist_ok=True)
    west, south, east, north = BOXES["houston"]
    for year in years:
        path = out / f"houston_{year}.json"
        if path.exists():
            print("skip", path)
            continue
        r = requests.get(
            "https://archive-api.open-meteo.com/v1/archive",
            params={
                "latitude": round((south + north) / 2, 4),
                "longitude": round((west + east) / 2, 4),
                "start_date": f"{year}-01-01",
                "end_date": f"{year}-12-31",
                "hourly": "temperature_2m,relative_humidity_2m,precipitation,"
                          "cloud_cover,wind_speed_10m,weather_code",
                "timezone": "GMT",
                "models": "era5",  # one model for all years
            },
            timeout=60,
        )
        r.raise_for_status()
        hourly = r.json()["hourly"]
        missing = {k: v.count(None) for k, v in hourly.items() if None in v}
        path.write_text(r.text, encoding="utf-8")
        print(year, "hours:", len(hourly["time"]), "missing:", missing or "none")


def roads():
    import osmnx as ox
    from shapely.geometry import box

    out = RAW / "osm"
    out.mkdir(parents=True, exist_ok=True)
    for city, bounds in BOXES.items():
        graph = ox.graph_from_polygon(box(*bounds), network_type="drive", retain_all=True)
        ox.save_graphml(graph, out / f"{city}_drive.graphml")
        print(city, "nodes:", len(graph.nodes), "edges:", len(graph.edges))


def hospitals():
    import geopandas as gpd
    import osmnx as ox
    from shapely.geometry import box

    out = RAW / "osm"
    out.mkdir(parents=True, exist_ok=True)
    area = gpd.GeoSeries([box(*BOXES["bengaluru"])], crs=4326)
    buffered = area.to_crs(area.estimate_utm_crs()).buffer(10_000).to_crs(4326).iloc[0]
    found = ox.features.features_from_polygon(
        buffered, tags={"amenity": "hospital", "healthcare": "hospital"}
    )
    points = found.geometry.representative_point()
    rows = []
    for (kind, osm_id), point in zip(found.index, points):
        tags = found.loc[(kind, osm_id)]
        name, emergency = tags.get("name"), tags.get("emergency")
        rows.append({
            "osm_id": f"{kind}/{osm_id}",
            "name": name if isinstance(name, str) else "Unnamed hospital",
            "emergency": emergency if isinstance(emergency, str) else "unknown",
            "lat": point.y,
            "lon": point.x,
        })
    (out / "bengaluru_hospitals.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print("hospitals:", len(rows))


if __name__ == "__main__":
    jobs = {"weather": weather, "roads": roads, "hospitals": hospitals}
    if len(sys.argv) != 2 or sys.argv[1] not in jobs:
        sys.exit(__doc__)
    jobs[sys.argv[1]]()
