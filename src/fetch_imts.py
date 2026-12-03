"""
Phase 3 (roadmap 8.1-8.3): official monthly goods exports and imports (partner: World, US dollars) from the IMF's
IMTS dataset, through the IMF SDMX 3.0 API, for every country in the PortWatch country-month table.

Usage, from the repo root (after src.build_country_month):
    python -m src.fetch_imts

Query: IMTS/1.0.0/{countries}.XG_FOB_USD+MG_CIF_USD.G001.M, countries joined with "+", in batches. A batch that
fails is split in half and retried, down to single countries, so codes the IMF does not know are isolated.
Outputs: data/raw/imts/imts_<date>_<n>.csv (as downloaded, not committed)
         data/interim/imts_monthly.parquet: ISO3, flow (exports / imports), month, value_usd
         output/tables/imts_coverage.csv: per country and flow, first and last month and months 2019-2024
"""

import time
from datetime import date

import io
import pandas as pd
import requests

import config

URL = "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/IMTS/1.0.0/{key}"
HEADERS = {"Accept": "application/vnd.sdmx.data+csv;version=2.0.0"}
FLOWS = {"XG_FOB_USD": "exports", "MG_CIF_USD": "imports"}
BATCH = 30
DELAY = 1.0


def fetch(countries, stamp, n):
    key = f"{'+'.join(countries)}.{'+'.join(FLOWS)}.G001.M"
    params = {"c[TIME_PERIOD]": "ge:2018-01-01+le:2026-12-31", "attributes": "all"}
    for attempt in range(3):
        try:
            r = requests.get(URL.format(key=key), params=params, headers=HEADERS, timeout=180)
        except requests.RequestException as e:
            print(f"    network error ({e.__class__.__name__}); retrying")
            time.sleep(10 * (attempt + 1))
            continue
        if r.status_code == 200 and r.text.strip():
            (config.RAW_IMTS / f"imts_{stamp}_{n:03d}.csv").write_text(r.text)
            return pd.read_csv(io.StringIO(r.text)), []
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(10 * (attempt + 1))
            continue
        break   # 404 or another client error: split the batch
    if len(countries) == 1:
        return pd.DataFrame(), countries
    half = len(countries) // 2
    a, fa = fetch(countries[:half], stamp, n * 10 + 1)
    b, fb = fetch(countries[half:], stamp, n * 10 + 2)
    return pd.concat([a, b], ignore_index=True), fa + fb


def main():
    cm = pd.read_parquet(config.INTERIM / "country_month_portwatch.parquet")
    countries = sorted(cm["ISO3"].unique())
    config.RAW_IMTS.mkdir(parents=True, exist_ok=True)
    stamp = date.today().isoformat()
    parts, missing = [], []
    batches = [countries[i:i + BATCH] for i in range(0, len(countries), BATCH)]
    for n, batch in enumerate(batches, 1):
        print(f"Batch {n}/{len(batches)}: {batch[0]}..{batch[-1]} ({len(batch)} countries)")
        df, miss = fetch(batch, stamp, n)
        parts.append(df)
        missing += miss
        time.sleep(DELAY)

    raw = pd.concat(parts, ignore_index=True)
    tidy = pd.DataFrame({
        "ISO3": raw["COUNTRY"],
        "flow": raw["INDICATOR"].map(FLOWS),
        "month": pd.to_datetime(raw["TIME_PERIOD"].str.replace("-M", "-"), format="%Y-%m"),
        "value_usd": pd.to_numeric(raw["OBS_VALUE"], errors="coerce"),
    }).dropna(subset=["value_usd"]).drop_duplicates(["ISO3", "flow", "month"]).sort_values(["ISO3", "flow", "month"])
    config.INTERIM.mkdir(parents=True, exist_ok=True)
    tidy.to_parquet(config.INTERIM / "imts_monthly.parquet", index=False)

    window = tidy[(tidy["month"] >= "2019-01-01") & (tidy["month"] <= "2024-12-01")]
    cov = (tidy.groupby(["ISO3", "flow"])["month"].agg(first="min", last="max")
           .join(window.groupby(["ISO3", "flow"]).size().rename("months_2019_2024")).reset_index())
    cov["share_2019_2024"] = cov["months_2019_2024"] / 72
    config.TABLES.mkdir(parents=True, exist_ok=True)
    cov.to_csv(config.TABLES / "imts_coverage.csv", index=False)

    no_data = sorted(set(countries) - set(tidy["ISO3"]))
    print(f"\nSaved data/interim/imts_monthly.parquet: {len(tidy):,} rows, {tidy['ISO3'].nunique()} countries")
    print(f"Countries with no IMTS data ({len(no_data)}): {no_data}")
    print(f"  of which the API rejected the code: {sorted(missing)}")
    for flow in FLOWS.values():
        c = cov[cov["flow"] == flow]
        print(f"{flow}: {len(c)} countries; with at least 90% of months 2019-2024: {(c['share_2019_2024'] >= 0.9).sum()}")
    print("Latest month (number of country-flow series):", cov.groupby("last").size().sort_index(ascending=False).head(6)
          .rename(lambda d: d.strftime("%Y-%m")).to_dict())


if __name__ == "__main__":
    main()
