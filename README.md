# WAYMARK

WAYMARK is a Houston-only planning demo that shows relative road-cell indices, straight-line distances to listed hospitals, and a demo action ledger. The index is not a probability. The care view is not dispatch. The role switch is a demo control, not authentication.

## Setup

Use Python 3.12. The model artifacts, pinned replay fixture, code, and `config/hospital_exclusions.json` are tracked. The `data/` directory is ignored and must be obtained separately. In particular, the API and care build need:

- `data/processed/cells_train.parquet`
- `data/processed/hospitals_houston.parquet`
- Generated `data/processed/care_cells.parquet` and `data/processed/care_params.json`

`python -m pipeline.care_build` builds the last two files from the first two and `config/hospital_exclusions.json`. It refuses to overwrite existing outputs. The hospital table must match the source hash expected by the care parameters.

To rebuild the hospital table from raw inputs, obtain `data/raw/hospitals_manual.csv` and the Houston OSM hospital extract separately; neither is tracked. The manual CSV contains the Texas Children's entry and its source references. Rebuilding the complete data pipeline also requires the raw incident, road, and weather inputs described in `data_manifest.json`. The full test suite additionally needs processed weather, crash assignments, and the training table. A Git clone alone is therefore insufficient for the data-dependent commands below.

From the repository root in fish:

```fish
python3.12 -m venv .venv
source .venv/bin/activate.fish
pip install -r requirements.txt
python -m pipeline.care_build
python -m scripts.save_contract
python -m pytest -q
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Run the care build only when its outputs do not already exist. `scripts.save_contract` captures sample responses and writes tracked contract files; run it deliberately when updating those contracts.

## Run and rehearsal

The server listens on `127.0.0.1:8000`. Open `/docs` for the API. If the frontend has been built into `web/dist`, the same process serves it; otherwise the root reports that it has not been built.

For an offline-weather rehearsal, run:

```fish
env WAYMARK_WEATHER_SOURCE=replay_shifted:summaries/open_meteo_raw_response.json .venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

This mode labels weather as replayed and non-live. The separate scenario endpoints use the pinned fixture and identify their source as `scenario_replay`. For rehearsal only, set `WAYMARK_DEV=1` alongside the replay setting; `POST /api/dev/tick?hours=1` advances replay observations by one to 24 hours. The endpoint is disabled without the flag.

Actions and the public ledger persist in ignored `data/app/waymark.db`. The change feed is in memory and starts empty after a server restart. `X-Demo-Role: authority` is a demonstration switch and is not authentication.

## Limits

See [MODEL_CARD.md](MODEL_CARD.md) and `/api/model/card` for the model evidence and sources. The data concern recorded incidents; weather has no demonstrated benefit in the documented comparisons. Hospital coordinates and emergency tags are unverified, and distances are straight-line. Scenario weather and stale inputs are labelled; a stale flag is unavailable. Contributors are model signals, not proven causes.
