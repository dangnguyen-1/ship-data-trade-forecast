"""
Phase 7 (roadmap 12, D10): the two simple baselines.

  persistence        prediction(c, m) = y(c, m - 3), the latest official growth available on the nowcast date
  simple ship model  y(c, m) = a_c + b_c x ton_g(c, m), fitted on country c's own training rows (at least
                     SIMPLE_SHIP_MIN_MONTHS); a pooled regression on all countries' training rows otherwise
Both are used through the same quarterly scheme as the models (src.train): training rows are country-months
whose official data was available at the start of the quarter.
"""

import numpy as np
import pandas as pd

import config


def persistence(rows):
    return rows["y_lag3"].to_numpy(float)


def _line(x, y):
    """Least-squares intercept and slope; None if x has no variation."""
    ok = ~(np.isnan(x) | np.isnan(y))
    x, y = x[ok], y[ok]
    if len(x) < 2 or np.std(x) == 0:
        return None
    b = np.cov(x, y, bias=True)[0, 1] / np.var(x)
    return y.mean() - b * x.mean(), b


def simple_ship(train, predict):
    """Per-country line of y on ton_g, fitted on train; pooled line for countries with too few rows."""
    pooled = _line(train["ton_g"].to_numpy(float), train["y"].to_numpy(float))
    out = np.full(len(predict), np.nan)
    fits = {}
    for iso, g in train.groupby("ISO3"):
        if g[["ton_g", "y"]].dropna().shape[0] >= config.SIMPLE_SHIP_MIN_MONTHS:
            fits[iso] = _line(g["ton_g"].to_numpy(float), g["y"].to_numpy(float))
    for i, (iso, x) in enumerate(zip(predict["ISO3"], predict["ton_g"].to_numpy(float))):
        f = fits.get(iso) or pooled
        if f is not None and not np.isnan(x):
            out[i] = f[0] + f[1] * x
    return out
