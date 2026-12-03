"""
Phase 12 (roadmap 17; R9 from the deviations log): robustness checks, procedure fixed in docs/deviations.md.

Usage, from the repo root (after src.train --stage test):
    python -m src.robustness

Each check runs the primary model (same configuration) through the test-period scheme and compares it with
persistence and the simple ship model on the check's own rows. Verdict per flow: holds (beats persistence, interval
below zero), weakens (better on average, interval includes zero), reverses (worse than persistence on average).
R3 (vintages) is not run: IMTS vintages are not available.
Outputs: output/tables/robustness.csv; rows added to docs/trial_log.csv
"""

import json
from datetime import date

import numpy as np
import pandas as pd

import config
from src import build_features as B
from src import train as TR
from src.evaluate import month_bootstrap

FLOW_TONS = {"exports": "export", "imports": "import"}


def summarize(p, rng):
    """p: ISO3, month, y, pred, persistence, simple_ship. Returns the comparison and the verdict."""
    p = p.dropna(subset=["y", "pred", "persistence", "simple_ship"])
    mae = lambda c: float((p["y"] - p[c]).abs().mean())
    d, lo, hi = month_bootstrap(p, "pred", "persistence", rng)
    d2, lo2, hi2 = month_bootstrap(p, "pred", "simple_ship", rng)
    verdict = "holds" if hi < 0 else ("weakens" if d < 0 else "reverses")
    return {"n": len(p), "countries": p["ISO3"].nunique(), "MAE_model": mae("pred"), "MAE_persistence": mae("persistence"),
            "MAE_simple_ship": mae("simple_ship"), "rel_MAE_vs_persistence": mae("pred") / mae("persistence"),
            "diff_vs_persistence": d, "ci_lo": lo, "ci_hi": hi, "diff_vs_simple_ship": d2, "ci2_lo": lo2, "ci2_hi": hi2,
            "verdict": verdict}


def run(table, primary, params, train_filter=None):
    features = [c for c in table.columns if c not in TR.ID_COLS]
    tq = TR.quarters(config.TEST[0], config.TEST[1])
    return TR.run_scheme(table, features, primary, params, tq, train_filter)


def r1_table(t):
    t = t.sort_values(["ISO3", "month"]).copy()
    g = t.groupby("ISO3")["y"]
    t["y_lag3"] = g.shift(2)
    t["y_lag3to5_avg"] = pd.concat([g.shift(k) for k in (2, 3, 4)], axis=1).mean(axis=1, skipna=False)
    t["gap_lag3"] = t["y_lag3"] - t["ton_g_lag2"]
    return t


def r7_table(t, cm, flow):
    f = FLOW_TONS[flow]
    cm = cm.sort_values(["ISO3", "month"]).copy()
    base = cm[cm["month"].dt.year == 2019].groupby("ISO3")[f].mean()
    floor = 0.01 * cm["ISO3"].map(base)
    new = cm[["ISO3", "month"]].copy()
    for typ in B.TYPES:
        col = f"{f}_{typ}"
        prev = cm.groupby("ISO3")[col].shift(12)
        with np.errstate(divide="ignore", invalid="ignore"):
            new[f"contrib_{B.SHORT[typ]}"] = 100 * np.log((cm[col] + floor) / (prev + floor))
    t = t.drop(columns=[c for c in new.columns if c.startswith("contrib_")]).merge(new, on=["ISO3", "month"], how="left")
    return t


def r8_inputs(cm):
    d = cm.copy()
    for c in [c for c in cm.columns if c.endswith("_d20")]:
        d[c[:-4]] = cm[c]
    return d


def main():
    rng = np.random.default_rng(config.RANDOM_SEED)
    sel = json.loads(TR.SELECTION.read_text())
    flags = pd.read_csv(config.MANUAL / "country_flags.csv").set_index("ISO3")
    hubs = set(flags.index[flags["transshipment_hub"] == 1])
    sdds = set(pd.read_csv(config.MANUAL / "sdds_subscribers.csv")["ISO3"])
    cm = pd.read_parquet(config.INTERIM / "country_month_portwatch.parquet")
    imts = pd.read_parquet(config.INTERIM / "imts_monthly.parquet")
    sup = pd.read_parquet(config.INTERIM / "supporting_monthly.parquet")
    for d in (cm, imts, sup):
        d["month"] = pd.to_datetime(d["month"])
    meta = B.country_meta()
    rows, trials = [], []

    for flow in config.FLOWS:
        table = pd.read_parquet(config.PROCESSED / f"model_table_{flow}.parquet")
        table["month"] = pd.to_datetime(table["month"])
        countries = sorted(table["ISO3"].unique())
        last = table["month"].max()
        cmf = cm[cm["month"] <= last]
        primary = sel[flow]["primary"]
        params = sel[flow]["tuned"][primary]["params"]
        main_p = pd.read_parquet(config.OUTPUT / "predictions" / f"test_{flow}.parquet").rename(
            columns={f"pred_{primary}": "pred"})
        main_p["month"] = pd.to_datetime(main_p["month"])
        big = sorted(table.groupby("ISO3")["log_trade_size"].first().nlargest(20).index)

        def record(check, p, note="", new_variant=True):
            r = {"flow": flow, "check": check, "note": note, **summarize(p, rng)}
            rows.append(r)
            if new_variant:
                trials.append({"date": date.today().isoformat(), "phase": "Phase 12 robustness", "flow": flow,
                               "variant": f"{primary} {check}", "primary": False, "period": "test 2023-2024"})
            print(f"  {flow:7s} {check:38s} rel MAE {r['rel_MAE_vs_persistence']:.3f}  "
                  f"diff {r['diff_vs_persistence']:+.2f} [{r['ci_lo']:+.2f}, {r['ci_hi']:+.2f}]  {r['verdict']}", flush=True)

        record("main", main_p, new_variant=False)

        old_lag = config.OFFICIAL_LAG
        config.OFFICIAL_LAG = 2
        try:
            record("R1 official data through m-2", run(r1_table(table), primary, params))
        finally:
            config.OFFICIAL_LAG = old_lag
        record("R2 no 2020 in training", run(table, primary, params, lambda t: t["month"].dt.year != 2020))
        rows.append({"flow": flow, "check": "R3 vintages", "note": "not run: IMTS vintages not available", "verdict": "n/a"})

        own = [run(table[table["ISO3"] == c], primary, params) for c in big]
        p4 = pd.concat(own, ignore_index=True)
        record("R4 country-specific, 20 largest", p4, "own-country training rows only")
        record("R4 pooled (same 20, comparison)", main_p[main_p["ISO3"].isin(big)], "main model on the same 20 countries",
               new_variant=False)

        keep = table["coverage_ratio"].isna() | (table["coverage_ratio"] >= config.COVERAGE_RATIO_MIN)
        record("R5 coverage ratio >= 0.7", run(table[keep], primary, params),
               f"{int((~keep).sum())} country-months removed")
        record("R6 hubs excluded from training", run(table, primary, params, lambda t: ~t["ISO3"].isin(hubs)))
        record("R7 log growth by ship type", run(r7_table(table, cmf, flow), primary, params), "floor 1% of 2019 mean tons")
        t8 = B.build_table(flow, r8_inputs(cmf), imts, sup, meta, countries, last)
        record("R8 days 1-20 of month m", run(t8, primary, params))
        record("R9 SDDS reporters only", main_p[main_p["ISO3"].isin(sdds)], "main predictions, 64 countries",
               new_variant=False)

    r = pd.DataFrame(rows)
    r.round(4).to_csv(config.TABLES / "robustness.csv", index=False)
    log = config.DOCS / "trial_log.csv"
    old = pd.read_csv(log) if log.exists() and log.stat().st_size > 0 else pd.DataFrame()
    pd.concat([old, pd.DataFrame(trials)], ignore_index=True).to_csv(log, index=False)
    pd.set_option("display.width", 220)
    print("\nROBUSTNESS (primary model vs persistence; verdict per the logged rule)")
    print(r[["flow", "check", "countries", "MAE_model", "MAE_persistence", "rel_MAE_vs_persistence", "ci_lo", "ci_hi",
             "diff_vs_simple_ship", "ci2_hi", "verdict"]].round(3).to_string(index=False))
    print(f"\nTrial log: {len(trials)} robustness variants added.")


if __name__ == "__main__":
    main()
