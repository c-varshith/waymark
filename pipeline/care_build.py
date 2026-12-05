"""Build fixed Houston care distances without reading model scores."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pandas as pd

from common.care import d75, nearest_hospital
from common.config import PROC, ROOT
from common.scoring import sha256


def main():
    output, params_path = PROC / "care_cells.parquet", PROC / "care_params.json"
    if output.exists() or params_path.exists():
        raise SystemExit("STOP: care outputs already exist")
    hospital_path = PROC / "hospitals_houston.parquet"
    hospitals = pd.read_parquet(hospital_path)
    exclusions = json.loads((ROOT / "config/hospital_exclusions.json").read_text())
    ids = [row["osm_id"] for row in exclusions]
    if len(ids) != len(set(ids)) or not set(ids).issubset(set(hospitals.osm_id)):
        raise SystemExit("STOP: invalid hospital exclusions")
    used = hospitals[~hospitals.osm_id.isin(ids)].reset_index(drop=True)
    cells = pd.read_parquet(PROC / "cells_train.parquet")
    if len(used) != 28 or not cells.cell.is_unique:
        raise SystemExit("STOP: unexpected hospital count or duplicate cells")
    nearest = nearest_hospital(cells, used)
    threshold = d75(nearest.hospital_km)
    sensitivity = nearest_hospital(cells, used[used.emergency != "no"].reset_index(drop=True))
    result = pd.concat([cells[["cell"]].reset_index(drop=True),
                        nearest[["hospital_id", "hospital_name", "hospital_km"]]], axis=1)
    result["hospital_km_emergency_yes_or_unknown"] = sensitivity.hospital_km
    print("hospitals used:", len(used), "cells:", len(cells))
    print("hospital_km percentiles:", nearest.hospital_km.quantile([0, .25, .5, .75, .95, 1]).to_dict())
    print("distance bins:", {"0-1": int((nearest.hospital_km < 1).sum()),
          "1-2": int(nearest.hospital_km.between(1, 2, inclusive="left").sum()),
          "2-5": int(nearest.hospital_km.between(2, 5, inclusive="left").sum()),
          ">=5": int((nearest.hospital_km >= 5).sum())})
    far = cells[["cell", "lat", "lon"]].join(nearest[["hospital_name", "hospital_km"]])
    print("farthest cells:\n", far.nlargest(10, "hospital_km").to_string(index=False))
    print("sensitivity nearest hospital changed:", int((nearest.hospital_id != sensitivity.hospital_id).sum()))
    print("sensitivity crosses fixed D75:", int(((nearest.hospital_km >= threshold) != (sensitivity.hospital_km >= threshold)).sum()))
    snapshot = hospitals.osm_snapshot_utc.dropna().unique()
    if len(snapshot) != 1:
        raise SystemExit("STOP: inconsistent hospital snapshot timestamps")
    params = {"d75_km": threshold, "method": "numpy.percentile 75, method=linear", "n_hospitals_used": len(used),
              "exclusions": exclusions, "hospitals_sha256": sha256(hospital_path),
              "osm_snapshot_utc": str(snapshot[0]), "built_utc": datetime.now(timezone.utc).isoformat()}
    result.to_parquet(output, index=False)
    params_path.write_text(json.dumps(params, indent=2))
    print("wrote", output, "and", params_path)


if __name__ == "__main__":
    main()
