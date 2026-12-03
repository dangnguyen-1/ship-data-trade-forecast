"""
Phase 2 (roadmap 7.2-7.4): aggregate PortWatch daily port data to country-month, and validate it.

Usage, from the repo root (after src.fetch_portwatch):
    python -m src.build_country_month

Input:   data/raw/portwatch/daily/<portid>.parquet; data/raw/imf_nowcast/monthly_tradenow_pilot.csv (check)
Output:  data/interim/country_month_portwatch.parquet, one row per ISO3 and month:
           import_<type>, export_<type>, portcalls_<type> for container, dry_bulk, general_cargo, roro, tanker,
           totals import, export, portcalls; active_ports (ports with any call that month); days_observed;
           the same tons and calls for days 1-20 only (suffix _d20, robustness R8)
         output/tables/portwatch_validation.csv: comparison with the IMF's country totals (Monthly_TradeNow)
"""

import numpy as np
import pandas as pd

import config

TYPES = ["container", "dry_bulk", "general_cargo", "roro", "tanker"]
TONS = [f"{f}_{t}" for f in ("import", "export") for t in TYPES]
CALLS = [f"portcalls_{t}" for t in TYPES]
DAILY_DIR = config.RAW_PORTWATCH / "daily"
TRADENOW = config.RAW_IMF_NOWCAST / "monthly_tradenow_pilot.csv"


def load_daily():
    files = sorted(DAILY_DIR.glob("*.parquet"))
    if not files:
        raise SystemExit(f"No daily files in {DAILY_DIR}; run src.fetch_portwatch first.")
    keep = ["date", "portid", "ISO3"] + TONS + CALLS
    parts = []
    for f in files:
        d = pd.read_parquet(f)
        parts.append(d[[c for c in keep if c in d.columns]])
    d = pd.concat(parts, ignore_index=True)
    d["date"] = pd.to_datetime(d["date"].astype(str).str[:10])
    for c in TONS + CALLS:
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0)
    print(f"Read {len(files)} ports, {len(d):,} daily rows, {d['ISO3'].nunique()} countries")
    return d


def aggregate(d):
    d["month"] = d["date"].dt.to_period("M").dt.to_timestamp()
    d["calls_total"] = d[CALLS].sum(axis=1)
    g = d.groupby(["ISO3", "month"])
    out = g[TONS + CALLS].sum()
    out["days_observed"] = g["date"].nunique()
    port_month = d.groupby(["ISO3", "month", "portid"])["calls_total"].sum()
    out["active_ports"] = (port_month > 0).groupby(level=[0, 1]).sum()
    out["ports_listed"] = port_month.groupby(level=[0, 1]).size()
    early = d[d["date"].dt.day <= 20].groupby(["ISO3", "month"])[TONS + CALLS].sum().add_suffix("_d20")
    out = out.join(early)
    out = out.reset_index()
    out["import"] = out[[f"import_{t}" for t in TYPES]].sum(axis=1)
    out["export"] = out[[f"export_{t}" for t in TYPES]].sum(axis=1)
    out["portcalls"] = out[CALLS].sum(axis=1)
    out["import_d20"] = out[[f"import_{t}_d20" for t in TYPES]].sum(axis=1)
    out["export_d20"] = out[[f"export_{t}_d20" for t in TYPES]].sum(axis=1)
    out["portcalls_d20"] = out[[f"{c}_d20" for c in CALLS]].sum(axis=1)
    return out


def validate(cm):
    if not TRADENOW.exists():
        print(f"\n(No {TRADENOW.name}; skipping the comparison with the IMF's totals.)")
        return None
    tn = pd.read_csv(TRADENOW)
    tn["month"] = pd.to_datetime(tn["date"].astype(str).str[:10])
    tn = tn[tn["ISO3"].astype(str).str.len() == 3]   # countries only (groups have numeric codes)
    cols = {"import": [f"ais_import_{t}" for t in TYPES], "export": [f"ais_export_{t}" for t in TYPES],
            "portcalls": [f"ais_portcalls_{t}" for t in TYPES]}
    for k, c in cols.items():
        tn[f"imf_{k}"] = tn[c].sum(axis=1)
    m = cm.merge(tn[["ISO3", "month"] + [f"imf_{k}" for k in cols]], on=["ISO3", "month"], how="inner")
    rows = []
    for iso, g in m.groupby("ISO3"):
        r = {"ISO3": iso, "months": len(g)}
        for k in cols:
            ratio = g[k] / g[f"imf_{k}"].replace(0, np.nan)
            r[f"{k}_median_ratio"] = ratio.median()
            r[f"{k}_share_within_2pct"] = ((ratio - 1).abs() <= 0.02).mean()
        rows.append(r)
    v = pd.DataFrame(rows)
    config.TABLES.mkdir(parents=True, exist_ok=True)
    v.round(4).to_csv(config.TABLES / "portwatch_validation.csv", index=False)
    return v


def main():
    d = load_daily()
    cm = aggregate(d)
    config.INTERIM.mkdir(parents=True, exist_ok=True)
    path = config.INTERIM / "country_month_portwatch.parquet"
    cm.to_parquet(path, index=False)
    print(f"Saved {path}: {len(cm):,} country-months, {cm['ISO3'].nunique()} countries, "
          f"{cm['month'].min():%Y-%m} to {cm['month'].max():%Y-%m}")
    last = cm["month"].max()
    print(f"Latest month {last:%Y-%m} has {int(cm.loc[cm['month'] == last, 'days_observed'].max())} days "
          f"(incomplete months are flagged by days_observed)")

    v = validate(cm)
    if v is not None:
        print(f"\nCOMPARISON WITH THE IMF'S COUNTRY TOTALS (Monthly_TradeNow), {len(v)} countries matched")
        for k in ("import", "export", "portcalls"):
            print(f"  {k:9s}: median ratio (ours / IMF) {v[f'{k}_median_ratio'].median():.3f}; "
                  f"countries with >= 90% of months within 2%: {(v[f'{k}_share_within_2pct'] >= 0.9).sum()} of {len(v)}")
        bad = v[(v["export_median_ratio"] - 1).abs() > 0.05].sort_values("export_median_ratio")
        if len(bad):
            print(f"\nCountries whose export tons differ from the IMF's by more than 5% (median ratio):")
            print(bad[["ISO3", "months", "export_median_ratio", "import_median_ratio", "portcalls_median_ratio"]]
                  .round(3).to_string(index=False))
        only_ours = sorted(set(cm["ISO3"]) - set(v["ISO3"]))
        print(f"\nCountries in PortWatch daily data but not in Monthly_TradeNow: {only_ours}")


if __name__ == "__main__":
    main()
