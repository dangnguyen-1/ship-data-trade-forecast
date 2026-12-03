"""
Phase 8 (roadmap 13; D7, D8, D9): training, tuning and model selection.

Usage, from the repo root:
    python -m src.train                   # validation stage: tune on 2022, select the primary model per flow
    python -m src.train --stage test      # test stage (2023-2024); refuses to run until the selection file,
                                          # data/manual/country_flags.csv and data/manual/sdds_subscribers.csv exist

Quarterly expanding window (13.1): for each quarter with first month m0, training rows are all country-months with
target month m <= m0 - 3; winsorizing cutoffs (1st/99th percentiles), fill values and scaling are computed from
those rows only; the model is fitted and predicts every country-month of the quarter.
Outputs (validation): output/tables/validation_grid.csv (every configuration), validation_summary.csv;
                      output/models/selection.json (tuned configuration per model type, primary model per flow)
"""

import argparse
import itertools
import json
from datetime import date

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from xgboost import XGBRegressor

import config
from src import baselines

ID_COLS = ["ISO3", "month", "flow", "nowcast_date", "y"]
SELECTION = config.OUTPUT / "models" / "selection.json"


def growth_columns(cols):
    """Columns winsorized at each retraining date: the target's lags and every growth-type feature (11.8)."""
    keys = ("_g", "contrib_", "y_lag", "gap_lag3", "_x_")
    return [c for c in cols if any(k in c for k in keys)]


class Prep:
    """Winsorize, fill and scale using training rows only."""

    def __init__(self, model_type, features):
        self.model_type, self.features = model_type, features
        self.wins = growth_columns(features)

    def fit(self, X, y):
        q = config.WINSOR_QUANTILES
        self.lo, self.hi = X[self.wins].quantile(q[0]), X[self.wins].quantile(q[1])
        self.y_lo, self.y_hi = np.nanquantile(y, q[0]), np.nanquantile(y, q[1])
        Xw = self._winsor(X)
        self.fill = Xw.median()
        self.missing_cols = [c for c in self.features if Xw[c].isna().any()]
        Z = self._fill(Xw)
        self.mean, self.std = Z.mean(), Z.std().replace(0, 1)
        return self

    def _winsor(self, X):
        X = X.copy()
        X[self.wins] = X[self.wins].clip(self.lo, self.hi, axis=1)
        return X

    def _fill(self, X):
        Z = X.copy()
        for c in self.missing_cols:
            Z[f"{c}_missing"] = Z[c].isna().astype(float)
        Z[self.features] = Z[self.features].fillna(self.fill)
        return Z

    def transform(self, X):
        Xw = self._winsor(X)
        if self.model_type in ("hist_gbm", "xgboost"):
            return Xw[self.features].to_numpy(float)          # native missing-value handling
        Z = self._fill(Xw)
        if self.model_type == "ridge":
            Z = (Z - self.mean) / self.std
        return Z.to_numpy(float)

    def y(self, y):
        return np.clip(y, self.y_lo, self.y_hi)


def make_model(model_type, params):
    seed = config.RANDOM_SEED
    if model_type == "ridge":
        return Ridge(**params)
    if model_type == "random_forest":
        return RandomForestRegressor(**params, n_jobs=-1, random_state=seed)
    if model_type == "hist_gbm":
        return HistGradientBoostingRegressor(**params, random_state=seed)
    return XGBRegressor(**params, n_jobs=-1, random_state=seed, tree_method="hist")


def quarters(start, end):
    return pd.date_range(start, end, freq="QS")


def run_scheme(table, features, model_type, params, quarter_starts, train_filter=None):
    """Predictions for every country-month in the given quarters (13.1). train_filter (optional, robustness checks)
    is a function of the training rows returning the rows to keep."""
    out = []
    for m0 in quarter_starts:
        train = table[(table["month"] <= m0 - pd.DateOffset(months=config.OFFICIAL_LAG)) & table["y"].notna()]
        if train_filter is not None:
            train = train[train_filter(train)]
        pred_rows = table[(table["month"] >= m0) & (table["month"] < m0 + pd.DateOffset(months=3))]
        if pred_rows.empty:
            continue
        prep = Prep(model_type, features).fit(train[features], train["y"].to_numpy(float))
        model = make_model(model_type, params)
        model.fit(prep.transform(train[features]), prep.y(train["y"].to_numpy(float)))
        p = pred_rows[["ISO3", "month", "y"]].copy()
        p["pred"] = model.predict(prep.transform(pred_rows[features]))
        p["persistence"] = baselines.persistence(pred_rows)
        p["simple_ship"] = baselines.simple_ship(train, pred_rows)
        out.append(p)
    return pd.concat(out, ignore_index=True)


def mae(y, p):
    ok = ~(np.isnan(y) | np.isnan(p))
    return float(np.mean(np.abs(y[ok] - p[ok])))


def grid(model_type):
    g = config.GRIDS[model_type]
    keys = list(g)
    return [dict(zip(keys, vals)) for vals in itertools.product(*(g[k] for k in keys))]


def validate():
    vq = quarters(config.VALIDATION[0], config.VALIDATION[1])
    rows, best = [], {}
    for flow in config.FLOWS:
        table = pd.read_parquet(config.PROCESSED / f"model_table_{flow}.parquet")
        features = [c for c in table.columns if c not in ID_COLS]
        best[flow] = {}
        for model_type in config.GRIDS:
            for params in grid(model_type):
                p = run_scheme(table, features, model_type, params, vq)
                ev = p[p["y"].notna()]
                m = mae(ev["y"].to_numpy(), ev["pred"].to_numpy())
                rows.append({"flow": flow, "model": model_type, "params": json.dumps(params), "val_mae": m,
                             "n": len(ev), "persistence_mae": mae(ev["y"].to_numpy(), ev["persistence"].to_numpy()),
                             "simple_ship_mae": mae(ev["y"].to_numpy(), ev["simple_ship"].to_numpy())})
                print(f"  {flow:7s} {model_type:13s} {json.dumps(params):95s} MAE {m:.3f}", flush=True)
                if model_type not in best[flow] or m < best[flow][model_type]["val_mae"]:
                    best[flow][model_type] = {"params": params, "val_mae": m}
    g = pd.DataFrame(rows)
    config.TABLES.mkdir(parents=True, exist_ok=True)
    g.to_csv(config.TABLES / "validation_grid.csv", index=False)

    selection = {"date": date.today().isoformat(), "validation_period": [str(d) for d in config.VALIDATION]}
    summ = []
    for flow in config.FLOWS:
        primary = min(best[flow], key=lambda k: best[flow][k]["val_mae"])
        selection[flow] = {"primary": primary, "tuned": best[flow]}
        b = g[g["flow"] == flow].iloc[0]
        for mt, v in best[flow].items():
            summ.append({"flow": flow, "model": mt, "best_params": json.dumps(v["params"]), "val_mae": v["val_mae"],
                         "primary": mt == primary})
        summ += [{"flow": flow, "model": "persistence (baseline)", "val_mae": b["persistence_mae"]},
                 {"flow": flow, "model": "simple ship model (baseline)", "val_mae": b["simple_ship_mae"]}]
    s = pd.DataFrame(summ)
    s.to_csv(config.TABLES / "validation_summary.csv", index=False)
    SELECTION.parent.mkdir(parents=True, exist_ok=True)
    SELECTION.write_text(json.dumps(selection, indent=2))
    print("\nVALIDATION 2022 (MAE, percentage points of year-over-year growth)")
    print(s.round(3).to_string(index=False))
    for flow in config.FLOWS:
        print(f"PRIMARY MODEL ({flow}): {selection[flow]['primary']}  {json.dumps(selection[flow]['tuned'][selection[flow]['primary']]['params'])}")
    print(f"\nSaved {SELECTION}. Record the choice in docs/data_log.md before running the test stage.")


def test_stage():
    """Phase 9 predictions (D8, D9): the fixed tuned models and the baselines through every quarter of the test period."""
    required = [SELECTION, config.MANUAL / "country_flags.csv", config.MANUAL / "sdds_subscribers.csv"]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise SystemExit("Test stage locked: these must exist first (D9, D12, R9): " + ", ".join(missing))
    sel = json.loads(SELECTION.read_text())
    tq = quarters(config.TEST[0], config.TEST[1])
    out_dir = config.OUTPUT / "predictions"
    out_dir.mkdir(parents=True, exist_ok=True)
    trials = []
    for flow in config.FLOWS:
        table = pd.read_parquet(config.PROCESSED / f"model_table_{flow}.parquet")
        features = [c for c in table.columns if c not in ID_COLS]
        merged = None
        for model_type, v in sel[flow]["tuned"].items():
            p = run_scheme(table, features, model_type, v["params"], tq)
            p = p.rename(columns={"pred": f"pred_{model_type}"})
            if merged is None:
                merged = p
            else:
                merged = merged.merge(p[["ISO3", "month", f"pred_{model_type}"]], on=["ISO3", "month"])
            trials.append({"date": date.today().isoformat(), "phase": "Phase 9", "flow": flow,
                           "variant": f"{model_type} {json.dumps(v['params'])}",
                           "primary": model_type == sel[flow]["primary"], "period": "test 2023-2024"})
            print(f"  {flow}: {model_type} done", flush=True)
        merged["primary"] = sel[flow]["primary"]
        merged.to_parquet(out_dir / f"test_{flow}.parquet", index=False)
        print(f"Saved {out_dir / f'test_{flow}.parquet'}: {len(merged):,} country-months")
    log = config.DOCS / "trial_log.csv"
    old = pd.read_csv(log) if log.exists() and log.stat().st_size > 0 else pd.DataFrame()
    pd.concat([old, pd.DataFrame(trials)], ignore_index=True).to_csv(log, index=False)
    print(f"Trial log: {len(trials)} test-period variants recorded in {log}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["validate", "test"], default="validate")
    args = parser.parse_args()
    validate() if args.stage == "validate" else test_stage()


if __name__ == "__main__":
    main()
