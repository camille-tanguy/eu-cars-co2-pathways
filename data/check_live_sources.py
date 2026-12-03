"""Read-only live availability and schema probe for EEA and IEA.

Never downloads entire annual datasets and never writes to the repository.
Usage: python data/check_live_sources.py --timeout 20
Exit code != 0 means at least one source could not be verified now; the
offline, tracked-data pipeline remains reproducible separately.
"""
import argparse
import sys
import requests

EEA_URL = "https://discodata.eea.europa.eu/sql"
IEA_URL = "https://api.iea.org/electric-vehicles"


def check(timeout=20, session=None):
    http = session if session is not None else requests
    outcomes = {}
    try:
        # Probe a small, single-year table; no full-data refresh.
        query = "SELECT TOP 1 [Year] AS year FROM [CO2Emission].[latest].[co2cars_2025Pv31]"
        r = http.post(EEA_URL, data={"query": query, "p": 1, "nrOfHits": 1}, timeout=timeout)
        r.raise_for_status()
        payload = r.json()
        results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(results, list) or not results:
            raise ValueError(f"EEA returned no valid result rows: {str(payload)[:120]}")
        outcomes["EEA"] = f"OK: {len(results)} row(s) returned by DISCODATA"
    except (requests.RequestException, ValueError, TypeError) as error:
        outcomes["EEA"] = f"UNVERIFIED: {error}"

    try:
        r = http.get(IEA_URL, params={"region": "Europe", "mode": "Cars",
                                      "category": "Historical"}, timeout=timeout)
        r.raise_for_status()
        payload = r.json()
        if not isinstance(payload, list) or not payload:
            raise ValueError("IEA response is empty or not a list")
        required = {"region", "category", "parameter", "powertrain", "year", "value"}
        if not required.issubset(payload[0]):
            raise ValueError(f"IEA response lacks fields {required - set(payload[0])}")
        outcomes["IEA"] = f"OK: {len(payload)} records and expected schema"
    except (requests.RequestException, ValueError, TypeError) as error:
        outcomes["IEA"] = f"UNVERIFIED: {error}"

    for source, status in outcomes.items():
        print(f"{source}: {status}")
    return all(msg.startswith("OK") for msg in outcomes.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=int, default=20)
    options = parser.parse_args()
    sys.exit(0 if check(options.timeout) else 1)
