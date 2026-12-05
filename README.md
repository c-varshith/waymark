# WAYMARK

WAYMARK is a Houston-only planning demo that shows relative road-cell indices, straight-line distances to listed hospitals, and a demo action ledger. The index is not a probability. The care view is not dispatch. The role switch is a demo control, not authentication.

## Setup

Use Python 3.12. The model artifacts, pinned replay fixture, Houston road-cell table, hospital table, manual hospital source CSV, and processed weather are tracked. The larger road graph, incident-derived files, and training table are not tracked.

From the repository root in fish:

```fish
python3.12 -m venv .venv
source .venv/bin/activate.fish
pip install -r requirements.txt
python -m pipeline.care_build
env WAYMARK_NO_WEATHER_REFRESH=1 WAYMARK_WEATHER_SOURCE=replay_shifted:summaries/open_meteo_raw_response.json python -m pytest -q -rs
env WAYMARK_WEATHER_SOURCE=replay_shifted:summaries/open_meteo_raw_response.json python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

`pipeline.care_build` creates ignored `data/processed/care_cells.parquet` and `data/processed/care_params.json` from the tracked cell and hospital tables and `config/hospital_exclusions.json`. Run it only when neither output exists; it refuses to overwrite them. The API verifies the hospital table hash against the generated care parameters.

On a fresh clone, tests marked `full_data` skip with the missing paths in their reason. To require every full-pipeline input and turn those skips into failures, run:

```fish
env WAYMARK_NO_WEATHER_REFRESH=1 WAYMARK_WEATHER_SOURCE=replay_shifted:summaries/open_meteo_raw_response.json WAYMARK_REQUIRE_FULL_DATA=1 python -m pytest -q -rs
```

`python -m scripts.save_contract` deliberately rewrites the tracked response contracts; run it only when updating them.

## Full pipeline data

Obtain `WAYMARK_Phase1_Runbook.md` separately and follow its Phase 1 download, extraction, build, and audit commands; the runbook itself is not included in this repository. The relevant repository commands from that sequence are:

```fish
python download_data.py roads
bash scripts/osm_extract.sh
python -m pipeline.roads
python pipeline/roads_cells.py houston data/processed/houston_roads.graphml
python -m pipeline.crashes
python pipeline/crash_cells.py data/processed/houston_roads.graphml
```

The crash command requires the raw US Accidents CSV placed at `data/raw/US_Accidents_March23.csv`. `download_data.py roads` obtains the Texas PBF; the extraction command creates the Houston driving-road extract. These rebuild steps can take substantial time and are not part of fresh-clone Setup. The full-data tests require `data/processed/crashes_houston.parquet`, `data/processed/houston_roads.graphml`, `data/processed/crash_cells.parquet`, and `data/processed/training_table.parquet`; these files are not in Git. Obtain or reproduce the training table using the Phase 3 runbook without retraining or rerunning model evaluation. See `data_manifest.json` for recorded source paths, hashes, and audits.

## Data sources and attribution

- Road and hospital map data: © OpenStreetMap contributors, ODbL 1.0. See [OpenStreetMap copyright](https://www.openstreetmap.org/copyright).
- Weather data by [Open-Meteo.com](https://open-meteo.com/), CC BY 4.0; the manifest notes non-commercial use for the free API.
- Recorded incident data: [US Accidents](https://www.kaggle.com/datasets/sobhanmoosavi/us-accidents), recorded in the manifest as CC BY-NC-SA 4.0. Confirm the dataset page's terms and requested author citation before redistribution.
- The manual Texas Children's entry and its emergency and coordinate source URLs are recorded in `data/raw/hospitals_manual.csv`. Its emergency value and approximate coordinate were manually set; the file does not state separate redistribution terms.

## Run and rehearsal

The server listens on `127.0.0.1:8000`. Open `/docs` for the API. If the frontend has been built into `web/dist`, the same process serves it; otherwise the root reports that it has not been built.

The setup command uses replayed, non-live weather. The scenario endpoints use the pinned fixture and identify their source as `scenario_replay`. For rehearsal only, add `WAYMARK_DEV=1` alongside the replay setting; `POST /api/dev/tick?hours=1` advances replay observations by one to 24 hours. The endpoint is disabled without the flag.

Actions and the public ledger persist in ignored `data/app/waymark.db`. The change feed is in memory and starts empty after a server restart. `X-Demo-Role: authority` is a demonstration switch and is not authentication.

## Limits

See [MODEL_CARD.md](MODEL_CARD.md) and `/api/model/card` for the model evidence and sources. The data concern recorded incidents; weather has no demonstrated benefit in the documented comparisons. Hospital coordinates and emergency tags are unverified, and distances are straight-line. Scenario weather and stale inputs are labelled; a stale flag is unavailable. Contributors are model signals, not proven causes.
