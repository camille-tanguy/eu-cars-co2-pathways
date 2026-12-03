"""Download the IEA Global EV Outlook 2026 car data (Global EV Data Explorer) to data/iea/iea_ev_cars.csv.

Uses the public API behind https://www.iea.org/data-and-statistics/data-tools/global-ev-data-explorer
(licence: CC BY 4.0). Projections (Projection-CPS, Projection-STEPS) exist for Europe, not for the EU;
the EU only has historical data.

Run once:  python data/iea/fetch_iea.py
"""
from pathlib import Path

import pandas as pd
import requests

API = "https://api.iea.org/electric-vehicles"
OUT = Path(__file__).parent / "iea_ev_cars.csv"

REQUIRED = {"region", "category", "parameter", "mode", "powertrain", "year", "unit", "value"}


def fetch(session=None):
    """Fetch and validate IEA records without altering committed inputs."""
    http = session if session is not None else requests
    frames = []
    for region in ("Europe", "European Union"):
        for category in ("Historical", "Projection-CPS", "Projection-STEPS"):
            response = http.get(API, params={"region": region, "mode": "Cars",
                                              "category": category}, timeout=60)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, list):
                raise ValueError(f"IEA {region} {category}: expected a JSON list")
            df = pd.DataFrame(payload)
            if df.empty:
                # The EU projection endpoint has no EU rows; this is expected.
                if region == "European Union" and category != "Historical":
                    continue
                raise ValueError(f"IEA {region} {category}: unexpected empty data")
            missing = REQUIRED - set(df.columns)
            if missing:
                raise ValueError(f"IEA {region} {category}: missing columns {sorted(missing)}")
            if not (df["region"].eq(region) & df["category"].eq(category)).all():
                raise ValueError(f"IEA {region} {category}: response metadata mismatch")
            df["year"] = pd.to_numeric(df["year"], errors="raise")
            df["value"] = pd.to_numeric(df["value"], errors="raise")
            if df[["year", "value"]].isna().any().any():
                raise ValueError(f"IEA {region} {category}: null year/value")
            print(f"{region:15} {category:17} {len(df):>4} rows")
            frames.append(df)
    if not frames:
        raise RuntimeError("No IEA data returned")
    return pd.concat(frames, ignore_index=True)


if __name__ == "__main__":
    import os
    import tempfile
    out = fetch()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix=".iea-refresh-", suffix=".csv", dir=OUT.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            out.to_csv(handle, index=False)
        os.replace(temp_path, OUT)
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
    print("saved", OUT, out.shape)
    raise SystemExit(0)
