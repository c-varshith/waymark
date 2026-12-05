import copy, json, unittest
from pathlib import Path
import pandas as pd
import requests
from api import weather as W

ROOT = Path(__file__).resolve().parents[1]
RAW = json.loads((ROOT / "summaries" / "open_meteo_raw_response.json").read_text())
REQ = json.loads((ROOT / "summaries" / "open_meteo_request.json").read_text())


class Resp:
    def __init__(self, obj): self.obj = obj
    def raise_for_status(self): pass
    def json(self): return self.obj


class Clock:
    def __init__(self): self.t = 1_000_000.0
    def __call__(self): return self.t


class T(unittest.TestCase):
    def test_request_matches_saved_request(self):
        self.assertEqual(W.request_params(), REQ["parameters"])

    def test_parse_saved_response(self):
        f = W.parse_payload(RAW)
        self.assertEqual(list(f.columns), ["hour_utc", "temp", "humidity", "precip", "cloud", "wind"])
        self.assertEqual(len(f), 72)
        self.assertEqual(str(f["hour_utc"].dt.tz), "UTC")

    def test_rejects_bad_units_nulls_offset(self):
        bad = copy.deepcopy(RAW); bad["hourly_units"]["wind_speed_10m"] = "m/s"
        with self.assertRaises(ValueError): W.parse_payload(bad)
        bad = copy.deepcopy(RAW); bad["hourly"]["temperature_2m"][3] = None
        with self.assertRaises(ValueError): W.parse_payload(bad)
        bad = copy.deepcopy(RAW); bad["utc_offset_seconds"] = 19800
        with self.assertRaises(ValueError): W.parse_payload(bad)
        bad = copy.deepcopy(RAW); bad["hourly"]["temperature_2m"][0] = 200.0
        with self.assertRaises(ValueError): W.parse_payload(bad)

    def test_retry_with_backoff_then_success(self):
        calls, sleeps = [], []
        def get(url, params, timeout):
            calls.append(1)
            if len(calls) < 3: raise requests.ConnectionError("down")
            return Resp(RAW)
        c = W.WeatherClient(get=get, sleep=sleeps.append, clock=Clock())
        self.assertTrue(c.refresh())
        self.assertEqual((len(calls), len(sleeps), c.attempts_last_refresh), (3, 2, 3))
        self.assertTrue(1.5 < sleeps[0] < 2.5 and 3.0 < sleeps[1] < 5.0)

    def test_total_failure_keeps_old_data_and_goes_stale(self):
        clock = Clock(); state = {"ok": True}
        def get(url, params, timeout):
            if state["ok"]: return Resp(RAW)
            raise requests.Timeout("slow")
        c = W.WeatherClient(get=get, sleep=lambda s: None, clock=clock)
        self.assertFalse(c.available()); self.assertTrue(c.is_stale())
        self.assertTrue(c.refresh()); self.assertFalse(c.is_stale())
        state["ok"] = False; clock.t += 1799
        self.assertFalse(c.refresh()); self.assertTrue(c.available()); self.assertFalse(c.is_stale())
        self.assertEqual(c.attempts_last_refresh, 5); self.assertIn("Timeout", c.last_error)
        clock.t += 2
        self.assertTrue(c.is_stale()); self.assertTrue(c.status()["stale"])

    def test_next_hours(self):
        f = W.parse_payload(RAW)
        out = W.next_hours(f, pd.Timestamp("2026-12-05 16:11:10", tz="UTC"), 3)
        self.assertEqual([t.hour for t in out["hour_utc"]], [17, 18, 19])
        with self.assertRaises(ValueError):
            W.next_hours(f, pd.Timestamp("2026-12-06 22:30", tz="UTC"), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
