"""
Q3 country flags (roadmap Appendix C, D12): the data-driven part. Defined before any test-period evaluation.

Usage, from the repo root:
    python -m src.build_flags

Computed flags (2019 data; nearest year 2017-2021 if 2019 is missing, recorded):
  commodity_exporter    fuel + ores and metals + food >= 50% of merchandise exports (WDI)
  airfreight_hightech   high-tech exports >= 30% of manufactured exports (WDI); documented pharmaceutical or gold
                        exporters are added by hand in data/manual/country_flags_manual.csv
  pipeline_candidate    fuel >= 25% of merchandise exports (WDI); the pipeline flag also needs documented pipeline
                        exports, decided by hand in country_flags_manual.csv
  land_border_trader    >= 40% of 2019 trade (exports + imports, IMTS) with countries sharing a land border (GeoNames);
                        denominator: trade with the World (G001)
Outputs: data/manual/country_flags_computed.csv (one row per sample country, with the values behind each flag)
Raw downloads cached in data/raw/supporting/.
"""

import io
import json
import time
from datetime import date

import numpy as np
import pandas as pd
import requests

import config

WDI = "https://api.worldbank.org/v2/country/all/indicator/{code}?date=2017:2021&format=json&per_page=20000"
WDI_CODES = {"fuel": "TX.VAL.FUEL.ZS.UN", "ores_metals": "TX.VAL.MMTL.ZS.UN", "food": "TX.VAL.FOOD.ZS.UN",
             "hightech": "TX.VAL.TECH.MF.ZS"}
GEONAMES = "https://download.geonames.org/export/dump/countryInfo.txt"
IMTS = "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/IMTS/1.0.0/{key}"
CSV = {"Accept": "application/vnd.sdmx.data+csv;version=2.0.0"}
BATCH = 10


def cached(name, fetch):
    path = config.RAW_SUPPORTING / name
    if not path.exists():
        path.write_text(fetch())
    return path.read_text()


def wdi(stamp):
    out = {}
    for key, code in WDI_CODES.items():
        text = cached(f"wdi_{code}_{stamp}.json", lambda: requests.get(WDI.format(code=code), timeout=120).text)
        rows = [{"ISO3": r["countryiso3code"], "year": int(r["date"]), "value": r["value"]}
                for r in json.loads(text)[1] if r["value"] is not None and r["countryiso3code"]]
        d = pd.DataFrame(rows)
        d["dist"] = (d["year"] - 2019).abs()
        best = d.sort_values(["ISO3", "dist", "year"]).groupby("ISO3").first()
        out[key] = best["value"]
        out[f"{key}_year"] = best["year"]
    return pd.DataFrame(out)


def neighbours(stamp):
    text = cached(f"geonames_countryInfo_{stamp}.txt", lambda: requests.get(GEONAMES, timeout=60).text)
    lines = [l for l in text.splitlines() if l and not l.startswith("#")]
    t = pd.read_csv(io.StringIO("\n".join(lines)), sep="\t", header=None, keep_default_na=False)
    iso2_to_3 = dict(zip(t[0], t[1]))
    nb = {row[1]: [iso2_to_3[c] for c in str(row[17]).split(",") if c in iso2_to_3] for row in t.itertuples(index=False)}
    return nb


def bilateral_2019(countries, partners, stamp):
    path = config.RAW_SUPPORTING / f"imts_bilateral_2019_{stamp}.csv"
    if path.exists():
        return pd.read_csv(path)
    parts = []
    for i in range(0, len(countries), BATCH):
        batch = countries[i:i + BATCH]
        key = f"{'+'.join(batch)}.XG_FOB_USD+MG_CIF_USD.{'+'.join(partners)}.M"
        r = requests.get(IMTS.format(key=key), params={"c[TIME_PERIOD]": "ge:2019-01-01+le:2019-12-31"},
                         headers=CSV, timeout=300)
        if r.status_code == 200 and r.text.strip():
            d = pd.read_csv(io.StringIO(r.text))
            d = (d.dropna(subset=["OBS_VALUE"])
                 .groupby(["COUNTRY", "INDICATOR", "COUNTERPART_COUNTRY"], as_index=False)["OBS_VALUE"].sum())
            parts.append(d)
            missing = sorted(set(batch) - set(d["COUNTRY"]))
            if missing:
                print(f"  batch {batch[0]}..{batch[-1]}: no 2019 data returned for {missing}")
        else:
            print(f"  batch {batch[0]}..{batch[-1]}: HTTP {r.status_code}")
        print(f"  bilateral trade: {min(i + BATCH, len(countries))}/{len(countries)} countries")
        time.sleep(1)
    d = pd.concat(parts, ignore_index=True)
    d.to_csv(path, index=False)
    return d


def main():
    stamp = date.today().isoformat()
    config.RAW_SUPPORTING.mkdir(parents=True, exist_ok=True)
    sample = pd.read_csv(config.TABLES / "country_sample.csv")
    countries = sorted(sample.loc[sample["included"], "ISO3"])

    w = wdi(stamp).reindex(countries)
    f = pd.DataFrame(index=pd.Index(countries, name="ISO3"))
    f["fuel_pct"], f["ores_metals_pct"], f["food_pct"], f["hightech_pct"] = (
        w["fuel"], w["ores_metals"], w["food"], w["hightech"])
    f["wdi_year_fuel"], f["wdi_year_hightech"] = w["fuel_year"], w["hightech_year"]
    f["commodity_pct"] = f[["fuel_pct", "ores_metals_pct", "food_pct"]].sum(axis=1, min_count=3)
    f["commodity_exporter"] = (f["commodity_pct"] >= 50).where(f["commodity_pct"].notna())
    f["airfreight_hightech"] = (f["hightech_pct"] >= 30).where(f["hightech_pct"].notna())
    f["pipeline_candidate"] = (f["fuel_pct"] >= 25).where(f["fuel_pct"].notna())

    nb = neighbours(stamp)
    partners = sorted({p for v in nb.values() for p in v} | set(countries)) + ["G001"]   # G001 = World total
    bil = bilateral_2019(countries, partners, stamp)
    tot = bil[bil["COUNTERPART_COUNTRY"] == "G001"].groupby("COUNTRY")["OBS_VALUE"].sum()   # all partners
    land = bil[[p in set(nb.get(c, [])) for c, p in zip(bil["COUNTRY"], bil["COUNTERPART_COUNTRY"])]]
    f["land_border_share"] = (land.groupby("COUNTRY")["OBS_VALUE"].sum() / tot).reindex(countries).fillna(0)
    f.loc[~f.index.isin(tot.index), "land_border_share"] = np.nan
    f["land_border_trader"] = (f["land_border_share"] >= 0.40).where(f["land_border_share"].notna())
    f["neighbours"] = [",".join(nb.get(c, [])) for c in countries]

    f.reset_index().round(4).to_csv(config.MANUAL / "country_flags_computed.csv", index=False)
    print(f"\nSaved data/manual/country_flags_computed.csv ({len(f)} countries)")
    for col in ("commodity_exporter", "airfreight_hightech", "pipeline_candidate", "land_border_trader"):
        yes = sorted(f.index[f[col] == True])
        print(f"{col}: {len(yes)} yes, {int(f[col].isna().sum())} missing\n  {yes}")
    print("\nWDI values not from 2019 (fuel / high-tech):",
          {c: (int(a), int(b)) for c, a, b in zip(f.index, f["wdi_year_fuel"].fillna(0), f["wdi_year_hightech"].fillna(0))
           if (a and a != 2019) or (b and b != 2019)})


if __name__ == "__main__":
    main()
