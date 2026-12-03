"""
Phase 2 (roadmap 7.1): download PortWatch daily port activity for every port. Resumable.

Usage, from the repo root:
    python -m src.fetch_portwatch --countries JPN BRA     # test on a few countries first
    python -m src.fetch_portwatch                         # all ports (about 2,000 requests)
    python -m src.fetch_portwatch --refresh               # re-download ports already cached

Outputs (data/raw/portwatch/, not committed):
  ports_database_<date>.csv      port metadata as downloaded
  daily/<portid>.parquet         one file per port, all days, as downloaded
  manifest.csv                   per port: rows, first and last date, download time
Ports already in daily/ are skipped unless --refresh is given, so an interrupted run can simply be restarted.
"""

import argparse
import time
from datetime import date, datetime, timezone

import pandas as pd
import requests

import config

BASE = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services"
PORTS_DB = BASE + "/PortWatch_ports_database/FeatureServer/0/query"
DAILY = BASE + "/Daily_Ports_Data/FeatureServer/0/query"
PAGE = 5000
DELAY = 0.3
RETRIES = 5
DAILY_DIR = config.RAW_PORTWATCH / "daily"
MANIFEST = config.RAW_PORTWATCH / "manifest.csv"


def get_json(url, params):
    """GET with retries and increasing waits; raises after RETRIES failures."""
    for attempt in range(RETRIES):
        try:
            resp = requests.get(url, params=params, timeout=120)
            if resp.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {resp.status_code}")
            resp.raise_for_status()
            js = resp.json()
            if "error" in js:
                raise requests.HTTPError(f"API error: {js['error']}")
            return js
        except (requests.RequestException, ValueError) as e:
            wait = 2 ** attempt * 5
            print(f"    {e}; retrying in {wait}s ({attempt + 1}/{RETRIES})")
            time.sleep(wait)
    raise SystemExit(f"Giving up after {RETRIES} attempts: {url}")


def query_all(url, where, order=None):
    rows, offset = [], 0
    while True:
        params = {"where": where, "outFields": "*", "f": "json", "returnGeometry": "false",
                  "resultOffset": offset, "resultRecordCount": PAGE, "maxRecordCountFactor": 5}
        if order:
            params["orderByFields"] = order
        js = get_json(url, params)
        feats = js.get("features", [])
        rows += [f["attributes"] for f in feats]
        if not feats or not js.get("exceededTransferLimit", False):
            break
        offset += len(feats)
        time.sleep(DELAY)
    return rows


def ports_database():
    stamp = date.today().isoformat()
    path = config.RAW_PORTWATCH / f"ports_database_{stamp}.csv"
    if path.exists():
        return pd.read_csv(path)
    ports = pd.DataFrame(query_all(PORTS_DB, "1=1"))
    config.RAW_PORTWATCH.mkdir(parents=True, exist_ok=True)
    ports.to_csv(path, index=False)
    print(f"Port database: {len(ports)} ports -> {path.name}")
    return ports


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--countries", nargs="*", help="ISO3 codes to download (default: all)")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()

    ports = ports_database()
    if args.countries:
        ports = ports[ports["ISO3"].isin(args.countries)]
    DAILY_DIR.mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(MANIFEST) if MANIFEST.exists() else pd.DataFrame(
        columns=["portid", "ISO3", "rows", "first_date", "last_date", "downloaded_at"])

    # fill in manifest entries for ports saved after the last manifest write (e.g. an interrupted run)
    known = set(manifest["portid"])
    for p in ports.itertuples():
        f = DAILY_DIR / f"{p.portid}.parquet"
        if f.exists() and p.portid not in known:
            df = pd.read_parquet(f)
            manifest = pd.concat([manifest, pd.DataFrame([{
                "portid": p.portid, "ISO3": p.ISO3, "rows": len(df),
                "first_date": df["date"].min() if len(df) else None,
                "last_date": df["date"].max() if len(df) else None,
                "downloaded_at": datetime.fromtimestamp(f.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")}])],
                ignore_index=True)
    manifest.to_csv(MANIFEST, index=False)
    todo = [p for p in ports.itertuples() if args.refresh or not (DAILY_DIR / f"{p.portid}.parquet").exists()]
    print(f"{len(ports)} ports selected; {len(ports) - len(todo)} already cached; {len(todo)} to download")
    start = time.time()
    for k, p in enumerate(todo, 1):
        rows = query_all(DAILY, f"portid = '{p.portid}'", order="date")
        df = pd.DataFrame(rows)
        df.to_parquet(DAILY_DIR / f"{p.portid}.parquet", index=False)
        entry = {"portid": p.portid, "ISO3": p.ISO3, "rows": len(df),
                 "first_date": df["date"].min() if len(df) else None,
                 "last_date": df["date"].max() if len(df) else None,
                 "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        manifest = pd.concat([manifest[manifest["portid"] != p.portid], pd.DataFrame([entry])], ignore_index=True)
        if k % 25 == 0 or k == len(todo):
            manifest.to_csv(MANIFEST, index=False)
            rate = (time.time() - start) / k
            print(f"  {k}/{len(todo)} ports, about {rate * (len(todo) - k) / 60:.0f} min left")
        time.sleep(DELAY)
    manifest.to_csv(MANIFEST, index=False)

    m = manifest[manifest["portid"].isin(ports["portid"])]
    print(f"\nDone. {len(m)} ports cached, {int(m['rows'].sum()):,} rows")
    print(f"Ports with no rows: {int((m['rows'] == 0).sum())}")
    print(f"Date range: {m['first_date'].min()} to {m['last_date'].max()}")
    print(f"Ports whose data ends more than 30 days before the latest: "
          f"{int((pd.to_datetime(m['last_date']) < pd.to_datetime(m['last_date']).max() - pd.Timedelta(days=30)).sum())}")


if __name__ == "__main__":
    main()
