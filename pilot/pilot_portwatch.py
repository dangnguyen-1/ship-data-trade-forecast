"""
Phase 1 pilot, step 1 (roadmap 6.1): PortWatch.

Usage, from the repo root:
    python pilot/pilot_portwatch.py

Downloads the PortWatch port database and the full daily history of five pilot ports through PortWatch's
ArcGIS API, caches everything in data/raw/portwatch/pilot/ with the download date, and prints what the pilot
needs to check: field names, date range, ship-type splits and country codes.
"""

import json
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd
import requests

BASE = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services"
PORTS_DB = BASE + "/PortWatch_ports_database/FeatureServer/0/query"
SERVICES = BASE + "?f=json"
PILOT_PORTS = [("Shanghai", "CHN"), ("Rotterdam", "NLD"), ("Santos", "BRA"), ("Yokohama", "JPN"),
               ("Los Angeles", "USA")]
OUT = Path(__file__).resolve().parent.parent / "data" / "raw" / "portwatch" / "pilot"
PAGE = 1000
DELAY = 0.5


def query(url, where, order=None):
    """All records matching `where`, paging through the ArcGIS result limit."""
    rows, offset = [], 0
    while True:
        params = {"where": where, "outFields": "*", "f": "json", "resultOffset": offset,
                  "resultRecordCount": PAGE, "returnGeometry": "false"}
        if order:
            params["orderByFields"] = order
        resp = requests.get(url, params=params, timeout=60)
        resp.raise_for_status()
        js = resp.json()
        if "error" in js:
            raise SystemExit(f"API error from {url}: {js['error']}")
        feats = js.get("features", [])
        rows += [f["attributes"] for f in feats]
        if not feats or not js.get("exceededTransferLimit", len(feats) == PAGE):
            break
        offset += len(feats)
        time.sleep(DELAY)
    return rows


def find_daily_service():
    """Ask the server for its services and pick the daily port activity one (not chokepoints)."""
    resp = requests.get(SERVICES, timeout=60)
    resp.raise_for_status()
    names = [x["name"] for x in resp.json().get("services", [])]
    print(f"  services on the server: {names}")
    daily = [n for n in names if "daily" in n.lower() and "chokepoint" not in n.lower()
             and any(k in n.lower() for k in ("port", "trade"))]
    if not daily:
        raise SystemExit("No daily port service found in the list above; paste the list.")
    print(f"  using: {daily[0]}")
    return f"{BASE}/{daily[0]}/FeatureServer/0/query"


def to_date(v):
    """ArcGIS dates arrive as epoch milliseconds; strings are left to pandas."""
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000, tz=timezone.utc).date()
    return pd.to_datetime(v).date()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = date.today().isoformat()

    print("Port database...")
    ports = pd.DataFrame(query(PORTS_DB, "1=1"))
    ports.to_csv(OUT / f"ports_database_{stamp}.csv", index=False)
    print(f"  {len(ports)} ports; fields: {list(ports.columns)}")
    name_col = next((c for c in ports.columns if c.lower() in ("portname", "port_name", "name")), None)
    id_col = next((c for c in ports.columns if c.lower() in ("portid", "port_id")), None)
    if not (name_col and id_col):
        raise SystemExit("Could not find port name / id columns; check the field list above.")

    iso_col = next((c for c in ports.columns if c.upper() == "ISO3"), None)
    picks = []
    for name, iso in PILOT_PORTS:
        hit = ports[ports[name_col].str.contains(name, case=False, na=False)
                    & ((ports[iso_col] == iso) if iso_col else True)]
        if hit.empty:
            print(f"  WARNING: no port matching '{name}'")
            continue
        picks.append(hit.iloc[0])
        print(f"  {name}: {hit.iloc[0][id_col]} ({len(hit)} match(es)); "
              + ", ".join(f"{c}={hit.iloc[0][c]}" for c in hit.columns if c.lower() in ("country", "iso3", "iso", "fullname")))

    print("\nFinding the daily port data service...")
    daily_url = find_daily_service()
    summary = []
    for p in picks:
        pid = p[id_col]
        print(f"\nDaily data for {p[name_col]} ({pid})...")
        rows = query(daily_url, f"{id_col} = '{pid}'", order="date")
        df = pd.DataFrame(rows)
        df.to_csv(OUT / f"daily_{pid}_{stamp}.csv", index=False)
        if df.empty:
            print("  no rows returned")
            continue
        dcol = next((c for c in df.columns if c.lower() == "date"), None)
        dates = df[dcol].map(to_date) if dcol else pd.Series(dtype=object)
        summary.append({"port": p[name_col], "portid": pid, "rows": len(df),
                        "first_date": dates.min(), "last_date": dates.max(),
                        "days_expected": (dates.max() - dates.min()).days + 1 if len(dates) else None})
        if len(summary) == 1:
            print(f"  fields ({len(df.columns)}): {list(df.columns)}")
            print("  ship-type fields:", [c for c in df.columns if any(k in c.lower() for k in
                  ("container", "dry", "bulk", "general", "roro", "tanker", "cargo"))])
            print("  sample row:", json.dumps({k: df.iloc[len(df) // 2][k] for k in df.columns[:12]}, default=str))

    s = pd.DataFrame(summary)
    s.to_csv(OUT / f"pilot_summary_{stamp}.csv", index=False)
    print("\nPILOT SUMMARY")
    print(s.to_string(index=False))
    print(f"\nSaved raw files to {OUT}")


if __name__ == "__main__":
    sys.exit(main())
