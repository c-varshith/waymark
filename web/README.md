# WAYMARK frontend

Vite, React, TypeScript (strict), MapLibre GL, plain CSS, Overpass bundled locally, Vitest. No router library, no Tailwind, no animation library.

```
npm install
npm run dev        # http://127.0.0.1:5173, proxies /api and /ws to 127.0.0.1:8000
npm run build      # tsc -b, then vite build into web/dist (served by the backend in B7)
npm run typecheck && npm test && npm run contrast
```

Routes use the URL hash. Open `#/map`, `#/care`, `#/actions`, `#/ledger`, `#/report/<cell>`, `#/about` or `#/styleguide`. Adding `?cell=<id>` to Map or Care selects a cell. `#/landing` is reserved.

The map reads `/api/cells`, `/api/hospitals`, `/api/scores`, `/api/care-gaps`, `/api/snapshot/meta` and `/api/changes`. It receives snapshots on `/ws/risk` and can poll the HTTP endpoints with ETags.
Row keys follow the saved contract files in `src/api/fixtures` (`scores[]`, `cells[]`, `risk_index`, `flagged`, `hospital_km`, `care_gap`). Optional fields (`threshold`, `d75_km`, `flagged_count`, `care_gap_count`, `next_score_utc`) are read when present and never required.

Written fresh: no code, image or text from the reference frontend. Only its look (palette, type, corners, state patterns) is followed.

## Presenting the frontend

Run the backend from the repository root using the [setup guide](../README.md). From `web/`, run `npm ci` and `npm run build`. Open `http://127.0.0.1:8000/` to use the built site and its WebSocket through one origin.

Start with **Map**, open **Replay an hour of the day**, and select **Peak flagged hour**. Follow a cell into **Care** and **Open report**. The report URL preserves the selected hour, and Print uses A4. **About** displays the model card, limits and sources.

Switch to **Authority** to create an action from a selected cell. Move it through the stages and enter the required notes. Switch to **Public** and open **Ledger** to see the area, stage and progress. The role switch is for rehearsal only.

### Screenshots

[Desktop map](docs/screenshots/map.png) · [Phone care view](docs/screenshots/care-phone.png) · [Cell report](docs/screenshots/report.png) · [Greyscale legend](docs/screenshots/legend-grey.png)

Run `npm run typecheck`, `npm test`, `npm run contrast` and `npm run build` from `web/`. See [the phase reports](REPORTS.md) for browser checks and outstanding release gates.
