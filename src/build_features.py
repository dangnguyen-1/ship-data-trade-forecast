"""
Phases 5 and 6 (roadmap 10, 11): the country sample (D5) and the modeling tables, one per flow.

Usage, from the repo root:
    python -m src.build_features

Inputs:  data/interim/country_month_portwatch.parquet, imts_monthly.parquet, supporting_monthly.parquet;
         World Bank country classification (api.worldbank.org, cached in data/raw/supporting/)
Outputs: data/processed/model_table_exports.parquet, model_table_imports.parquet (not committed)
         output/tables/country_sample.csv (every country, included or not, with the reason)

One row per country and month m from 2020-01 to the last month with complete PortWatch data. Every feature uses
only information available on the nowcast date (D3, the 15th of month m + 1): PortWatch data through the end
of month m, monthly commodity and global data through month m, and official trade data through month m - 3.
Cleaning (winsorizing, filling, scaling) is done in training, from training rows only (roadmap 11.8).
"""

import json
from datetime import date

import numpy as np
import pandas as pd
import requests

import config

TYPES = ["container", "dry_bulk", "general_cargo", "roro", "tanker"]
SHORT = {"container": "container", "dry_bulk": "drybulk", "general_cargo": "general", "roro": "roro", "tanker": "tanker"}
OTHER = {"exports": "imports", "imports": "exports"}
TON = {"exports": "export", "imports": "import"}
COMMODITIES = ["oil", "gas", "coal", "ironore", "copper", "agri", "nonfuel"]
WB_URL = "https://api.worldbank.org/v2/country?format=json&per_page=400"


# ---------- small, tested helpers ----------

def log_growth(now, year_ago):
    """Year-over-year log growth in percent (Appendix D.1); NaN unless both values are positive."""
    now, year_ago = np.asarray(now, float), np.asarray(year_ago, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        g = 100 * np.log(now / year_ago)
    return np.where((now > 0) & (year_ago > 0), g, np.nan)


def contribution(type_now, type_year_ago, total_year_ago):
    """Contribution of one ship type to total tonnage growth, percentage points (Appendix D.2)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        c = 100 * (np.asarray(type_now, float) - np.asarray(type_year_ago, float)) / np.asarray(total_year_ago, float)
    return np.where(np.asarray(total_year_ago, float) > 0, c, np.nan)


def complete_panel(df, countries, months):
    """Reindex to every country x month, so shift(k) is always k calendar months."""
    idx = pd.MultiIndex.from_product([countries, months], names=["ISO3", "month"])
    return df.set_index(["ISO3", "month"]).reindex(idx)


def lag(panel, col, k):
    return panel.groupby(level="ISO3")[col].shift(k)


# ---------- inputs ----------

def country_meta():
    """World Bank region and income group per ISO3, cached as downloaded."""
    path = config.RAW_SUPPORTING / f"worldbank_countries_{date.today().isoformat()}.json"
    if not path.exists():
        r = requests.get(WB_URL, timeout=60)
        r.raise_for_status()
        path.write_text(r.text)
    js = json.loads(path.read_text())[1]
    meta = pd.DataFrame([{"ISO3": c["id"], "region": c["region"]["value"], "income": c["incomeLevel"]["value"]}
                         for c in js if c["region"]["value"] != "Aggregates"])
    return meta


def select_sample(cm, imts):
    """Decision D5. Returns one row per PortWatch country with included and reason."""
    win = (imts["month"] >= "2019-01-01") & (imts["month"] <= "2024-12-01")
    cov = imts[win].groupby(["ISO3", "flow"]).size().unstack().reindex(columns=["exports", "imports"]) / 72
    pw_win = (cm["month"] >= "2019-01-01") & (cm["month"] <= "2024-12-01")
    calls = cm[pw_win].groupby("ISO3")["portcalls"].mean()
    rows = []
    for iso in sorted(cm["ISO3"].unique()):
        c = cov.loc[iso] if iso in cov.index else pd.Series({"exports": 0.0, "imports": 0.0})
        reason = ""
        if iso not in cov.index:
            reason = "no official trade data (IMTS)"
        elif min(c.fillna(0)) < config.MIN_OFFICIAL_COVERAGE:
            reason = f"official data below {config.MIN_OFFICIAL_COVERAGE:.0%} of months 2019-2024"
        elif calls.get(iso, 0) < config.MIN_AVG_PORT_CALLS:
            reason = f"fewer than {config.MIN_AVG_PORT_CALLS} port calls per month on average"
        rows.append({"ISO3": iso, "included": reason == "", "reason": reason,
                     "official_coverage_exports": c.get("exports"), "official_coverage_imports": c.get("imports"),
                     "avg_port_calls_2019_2024": calls.get(iso)})
    return pd.DataFrame(rows)


# ---------- feature construction ----------

def build_table(flow, cm, imts, sup, meta, countries, last_month):
    months = pd.date_range("2018-01-01", last_month, freq="MS")
    f, g = TON[flow], TON[OTHER[flow]]

    pw = complete_panel(cm, countries, months)
    off = complete_panel(imts[imts["flow"] == flow][["ISO3", "month", "value_usd"]], countries, months)
    p = pd.DataFrame(index=pw.index)

    # target (official, month m) and lagged official data (month m - 3 and earlier only, D3)
    p["y"] = log_growth(off["value_usd"], lag(off, "value_usd", 12))
    p["y_lag3"] = lag(p, "y", 3)
    p["y_lag3to5_avg"] = pd.concat([lag(p, "y", k) for k in (3, 4, 5)], axis=1).mean(axis=1, skipna=False)

    # ship features (PortWatch through month m)
    p["ton_g"] = log_growth(pw[f], lag(pw, f, 12))
    for t in TYPES:
        p[f"contrib_{SHORT[t]}"] = contribution(pw[f"{f}_{t}"], lag(pw, f"{f}_{t}", 12), lag(pw, f, 12))
    p["calls_g"] = log_growth(pw["portcalls"], lag(pw, "portcalls", 12))
    roll = lambda col: pw.groupby(level="ISO3")[col].transform(lambda s: s.rolling(12, min_periods=12).sum())
    total12 = roll(f)
    for t in ("tanker", "container", "dry_bulk"):
        with np.errstate(divide="ignore", invalid="ignore"):
            p[f"share_{SHORT[t]}"] = np.where(total12 > 0, roll(f"{f}_{t}") / total12, np.nan)
    p["ton_g_lag1"] = lag(p, "ton_g", 1)
    p["ton_g_lag2"] = lag(p, "ton_g", 2)
    p["ton_g_other_flow"] = log_growth(pw[g], lag(pw, g, 12))
    med_active = pw.groupby(level="ISO3")["active_ports"].transform(lambda s: s.expanding().median())
    p["coverage_ratio"] = pw["active_ports"] / med_active.replace(0, np.nan)
    p["gap_lag3"] = p["y_lag3"] - lag(p, "ton_g", 3)

    # prices and global (month m)
    s = sup.set_index("month").reindex(months)
    for c in COMMODITIES:
        s[f"{c}_g"] = log_growth(s[c], s[c].shift(12))
    s["usd_g"] = log_growth(s["usd_broad"], s["usd_broad"].shift(12))
    s["lny_shift"] = s["lny_month"].fillna(0) - s["lny_month"].fillna(0).shift(12)
    glob = s[[f"{c}_g" for c in COMMODITIES] + ["usd_g", "gscpi", "lny_shift"]]
    p = p.join(glob, on="month")
    p["oil_x_tanker"] = p["oil_g"] * p["share_tanker"]
    p["metals_x_drybulk"] = (p["ironore_g"] + p["copper_g"]) / 2 * p["share_drybulk"]

    # calendar and country characteristics
    p = p.reset_index()
    p["month_sin"] = np.sin(2 * np.pi * p["month"].dt.month / 12)
    p["month_cos"] = np.cos(2 * np.pi * p["month"].dt.month / 12)
    p = p.merge(meta, on="ISO3", how="left")
    p["east_asia"] = (p["region"] == "East Asia & Pacific").astype(int)
    p["lny_x_east_asia"] = p["lny_shift"] * p["east_asia"]
    y2019 = imts[imts["month"].dt.year == 2019].groupby("ISO3")["value_usd"].sum()
    t2019 = cm[cm["month"].dt.year == 2019].groupby("ISO3")[["export", "import"]].sum().sum(axis=1)
    p["log_trade_size"] = np.log(p["ISO3"].map(y2019))
    p["tons_per_dollar"] = p["ISO3"].map(t2019) / p["ISO3"].map(y2019)
    p = pd.get_dummies(p, columns=["region", "income"], prefix=["region", "income"], dtype=int)

    p["flow"] = flow
    p["nowcast_date"] = p["month"] + pd.offsets.MonthBegin(1) + pd.Timedelta(days=config.NOWCAST_DAY - 1)
    p = p[p["month"] >= pd.Timestamp(config.FEATURES_START)].reset_index(drop=True)
    return p


def main():
    cm = pd.read_parquet(config.INTERIM / "country_month_portwatch.parquet")
    imts = pd.read_parquet(config.INTERIM / "imts_monthly.parquet")
    sup = pd.read_parquet(config.INTERIM / "supporting_monthly.parquet")
    for d in (cm, imts, sup):
        d["month"] = pd.to_datetime(d["month"])
    meta = country_meta()

    full = cm["days_observed"] == cm["month"].dt.days_in_month
    last_month = cm.loc[full].groupby("month")["ISO3"].size().index.max()
    cm = cm[cm["month"] <= last_month]

    sample = select_sample(cm, imts)
    config.TABLES.mkdir(parents=True, exist_ok=True)
    sample.round(4).to_csv(config.TABLES / "country_sample.csv", index=False)
    countries = sorted(sample.loc[sample["included"], "ISO3"])
    print(f"Country sample (D5): {len(countries)} of {len(sample)} PortWatch countries included")
    print(sample[~sample["included"]].groupby("reason")["ISO3"].apply(lambda s: ", ".join(s)).to_string())
    share = imts[(imts["month"].dt.year == 2019) & imts["ISO3"].isin(countries)]["value_usd"].sum() / \
        imts[imts["month"].dt.year == 2019]["value_usd"].sum()
    print(f"Share of 2019 trade (exports + imports) of the {imts['ISO3'].nunique()} IMTS countries: {share:.1%}")
    missing_meta = sorted(set(countries) - set(meta["ISO3"]))
    if missing_meta:
        print(f"No World Bank classification for: {missing_meta}")

    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    for flow in config.FLOWS:
        t = build_table(flow, cm, imts, sup, meta, countries, last_month)
        t.to_parquet(config.PROCESSED / f"model_table_{flow}.parquet", index=False)
        feats = [c for c in t.columns if c not in ("ISO3", "month", "flow", "nowcast_date", "y")]
        print(f"\n{flow}: {len(t):,} rows ({t['month'].min():%Y-%m} to {t['month'].max():%Y-%m}), "
              f"{len(feats)} features; target available for {t['y'].notna().sum():,} rows")
        miss = t[feats].isna().mean().sort_values(ascending=False)
        print("  most missing features (share of rows):", miss.head(6).round(3).to_dict())


if __name__ == "__main__":
    main()
