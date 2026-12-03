"""
Phase 4 (roadmap 9): supporting monthly data.

Usage, from the repo root:
    python -m src.fetch_supporting

Sources (raw files cached in data/raw/supporting/ with the download date, not committed):
  commodity prices   IMF Primary Commodity Price System, SDMX 3.0 dataflow IMF.RES/PCPS
  dollar index       FRED DTWEXBGS (nominal broad US dollar index, daily), averaged to months
  supply chains      New York Fed Global Supply Chain Pressure Index (gscpi_data.xlsx); history is re-estimated
                     with every release
  Lunar New Year     data/manual/lunar_new_year.csv (hand-entered, committed)
Output: data/interim/supporting_monthly.parquet, one row per month
"""

import io
import sys
from datetime import date

import pandas as pd
import requests

import config

PCPS = "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.RES/PCPS/+/{key}"
PCPS_STRUCTURE = "https://api.imf.org/external/sdmx/3.0/structure/dataflow/IMF.RES/PCPS/+?references=all&detail=full"
CSV = {"Accept": "application/vnd.sdmx.data+csv;version=2.0.0"}
COMMODITIES = {"oil": "POILAPSP", "gas": "PNGAS", "coal": "PCOAL", "ironore": "PIORECR", "copper": "PCOPP",
               "agri": "PAGRI", "nonfuel": "PNFUEL"}
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTWEXBGS"
GSCPI = "https://www.newyorkfed.org/medialibrary/research/interactives/gscpi/downloads/gscpi_data.xlsx"
LNY = {2018: "2018-02-16", 2019: "2019-02-05", 2020: "2020-01-25", 2021: "2021-02-12", 2022: "2022-02-01",
       2023: "2023-01-22", 2024: "2024-02-10", 2025: "2025-01-29", 2026: "2026-02-17"}
HEADERS = {"User-Agent": "Mozilla/5.0 (research project; ship-data-trade-forecast)"}


def month_index(s):
    return pd.to_datetime(s.astype(str).str.replace("-M", "-"), format="mixed").dt.to_period("M").dt.to_timestamp()


def commodity_prices(stamp):
    r = requests.get(PCPS.format(key="*"), params={"c[TIME_PERIOD]": "ge:2017-01-01"}, headers=CSV, timeout=180)
    if r.status_code != 200 or not r.text.strip():
        print(f"PCPS query for all series failed (HTTP {r.status_code}). Dataflow structure, to build the key:")
        s = requests.get(PCPS_STRUCTURE, timeout=120)
        print(s.text[:3000])
        raise SystemExit("Paste the structure above.")
    (config.RAW_SUPPORTING / f"pcps_{stamp}.csv").write_text(r.text)
    raw = pd.read_csv(io.StringIO(r.text))
    ind_col = next(c for c in raw.columns if "INDICATOR" in c.upper() or "COMMODITY" in c.upper())
    raw = raw[raw["FREQUENCY"] == "M"] if "FREQUENCY" in raw.columns else raw
    skip = {ind_col, "TIME_PERIOD", "OBS_VALUE", "STRUCTURE", "STRUCTURE_ID", "ACTION"}
    dims = [c for c in raw.columns if c not in skip and not pd.api.types.is_numeric_dtype(raw[c])
            and 1 < raw[c].nunique() < 30]
    print(f"PCPS: {raw[ind_col].nunique()} indicators; other dimensions: "
          + "; ".join(f"{d} = {sorted(raw[d].dropna().unique())[:8]}" for d in dims[:4]))
    out = {}
    for name, code in COMMODITIES.items():
        g = raw[raw[ind_col] == code]
        if g.empty:
            alts = sorted(c for c in raw[ind_col].unique() if c.startswith(code[:4]))
            print(f"  {code} ({name}) not found; similar codes: {alts[:10]}")
            continue
        for d in dims:   # keep one transformation: prefer an index, then US dollars
            vals = list(g[d].dropna().unique())
            pick = "INDEX" if "INDEX" in vals else ("USD" if "USD" in vals else (vals[0] if vals else None))
            if pick is not None and len(vals) > 1:
                g = g[g[d] == pick]
        g = g.assign(month=month_index(g["TIME_PERIOD"]))
        if g["month"].duplicated().any():
            raise SystemExit(f"{code}: several series remain after choosing a transformation; dimensions {dims}")
        s = g.set_index("month")["OBS_VALUE"]
        out[name] = s
        print(f"  {name:8s} {code:9s} {s.index.min():%Y-%m} to {s.index.max():%Y-%m}  ({len(s)} months)")
    return pd.DataFrame(out)


def dollar_index(stamp):
    r = requests.get(FRED, headers=HEADERS, timeout=120)
    r.raise_for_status()
    (config.RAW_SUPPORTING / f"fred_dtwexbgs_{stamp}.csv").write_text(r.text)
    d = pd.read_csv(io.StringIO(r.text))
    d.columns = ["date", "value"]
    d["value"] = pd.to_numeric(d["value"], errors="coerce")
    d["month"] = pd.to_datetime(d["date"]).dt.to_period("M").dt.to_timestamp()
    s = d.dropna().groupby("month")["value"].mean().rename("usd_broad")
    print(f"Dollar index (DTWEXBGS): {s.index.min():%Y-%m} to {s.index.max():%Y-%m}")
    return s


def supply_chain_index(stamp):
    r = requests.get(GSCPI, headers=HEADERS, timeout=120)
    r.raise_for_status()
    # The New York Fed serves either format under a .xlsx name: PK = .xlsx (zip), D0CF11E0 = old .xls
    old_format = r.content[:4] == bytes.fromhex("D0CF11E0")
    engine = "xlrd" if old_format else "openpyxl"
    path = config.RAW_SUPPORTING / f"gscpi_{stamp}.{'xls' if old_format else 'xlsx'}"
    path.write_bytes(r.content)
    sheets = pd.read_excel(path, sheet_name=None, header=None, engine=engine)
    for name, sh in sheets.items():
        for i in range(min(15, len(sh))):
            row = [str(x) for x in sh.iloc[i].tolist()]
            if any("GSCPI" in x.upper() for x in row) and any("DATE" in x.upper() for x in row):
                t = pd.read_excel(path, sheet_name=name, header=i, engine=engine)
                dcol = next(c for c in t.columns if "DATE" in str(c).upper())
                vcol = next(c for c in t.columns if "GSCPI" in str(c).upper())
                t = t[[dcol, vcol]].dropna()
                t["month"] = pd.to_datetime(t[dcol]).dt.to_period("M").dt.to_timestamp()
                s = t.groupby("month")[vcol].mean().rename("gscpi")
                print(f"GSCPI (sheet '{name}'): {s.index.min():%Y-%m} to {s.index.max():%Y-%m}")
                return s
    print("Could not find the GSCPI columns. Sheets and first rows:")
    for name, sh in sheets.items():
        print(f"--- {name}\n{sh.head(8).to_string()}")
    raise SystemExit("Paste the output above.")


def lunar_new_year():
    path = config.MANUAL / "lunar_new_year.csv"
    if not path.exists():
        pd.DataFrame({"year": list(LNY), "date": list(LNY.values())}).to_csv(path, index=False)
    d = pd.read_csv(path)
    d["month"] = pd.to_datetime(d["date"]).dt.to_period("M").dt.to_timestamp()
    return d


def main():
    config.RAW_SUPPORTING.mkdir(parents=True, exist_ok=True)
    config.MANUAL.mkdir(parents=True, exist_ok=True)
    stamp = date.today().isoformat()
    prices = commodity_prices(stamp)
    usd = dollar_index(stamp)
    gscpi = supply_chain_index(stamp)
    lny = lunar_new_year()

    months = pd.period_range("2017-01", pd.Timestamp.today(), freq="M").to_timestamp()
    out = pd.DataFrame(index=months).join(prices).join(usd).join(gscpi)
    out["lny_month"] = out.index.isin(lny["month"]).astype(int)
    out.index.name = "month"
    config.INTERIM.mkdir(parents=True, exist_ok=True)
    out.reset_index().to_parquet(config.INTERIM / "supporting_monthly.parquet", index=False)
    print(f"\nSaved data/interim/supporting_monthly.parquet: {len(out)} months, columns {list(out.columns)}")
    print("Latest month with data:", {c: (out[c].last_valid_index().strftime('%Y-%m')
                                       if out[c].notna().any() else None) for c in out.columns if c != "lny_month"})
    print("Lunar New Year months:", [m.strftime("%Y-%m") for m in out.index[out["lny_month"] == 1]])


if __name__ == "__main__":
    sys.exit(main())
