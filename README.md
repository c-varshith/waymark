# Setup

Use Python 3.12 from the repository root. The source files under `data/` are not committed: obtain the Houston cells, hospitals, crash assignments, and weather data separately before running the pipeline. The committed model artifacts are in `models/houston/`.

```fish
python3.12 -m venv .venv
source .venv/bin/activate.fish
pip install -r requirements.txt
python -m pipeline.care_build
python -m scripts.save_contract
python -m pytest -q
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

`pipeline.care_build` creates the ignored care output files and refuses to overwrite existing ones. To use the saved weather response without a network request, run the server with `env WAYMARK_WEATHER_SOURCE=replay_shifted:summaries/open_meteo_raw_response.json python -m uvicorn api.main:app --host 127.0.0.1 --port 8000`. The API labels replay weather as non-live.

The change feed is stored in memory and starts empty after each server restart.
