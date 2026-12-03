"""
Project-wide parameters. Values mirror docs/preregistration.md.
Changing any of them after the first commit requires an entry in docs/deviations.md.
"""

from datetime import date
from pathlib import Path

# --- Paths ---
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RAW = DATA / "raw"
RAW_PORTWATCH = RAW / "portwatch"
RAW_IMTS = RAW / "imts"
RAW_IMF_NOWCAST = RAW / "imf_nowcast"
RAW_SUPPORTING = RAW / "supporting"
MANUAL = DATA / "manual"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"
OUTPUT = ROOT / "output"
FIGURES = OUTPUT / "figures"
TABLES = OUTPUT / "tables"
DOCS = ROOT / "docs"

# --- Periods (D1) ---
PORTWATCH_START = date(2019, 1, 1)
FEATURES_START = date(2020, 1, 1)
TRAIN_START = date(2020, 1, 1)
VALIDATION = (date(2022, 1, 1), date(2022, 12, 31))
TEST = (date(2023, 1, 1), date(2024, 12, 31))
HOLDOUT_START = date(2025, 1, 1)

# --- Targets and information set (D2, D3) ---
FLOWS = ["exports", "imports"]
NOWCAST_DAY = 15            # nowcast for month m made on day 15 of month m + 1
OFFICIAL_LAG = 3            # official data known through m - 3 (robustness R1: 2)

# --- Country sample (D5) ---
MIN_OFFICIAL_COVERAGE = 0.90
MIN_AVG_PORT_CALLS = 30
DEBUG_COUNTRIES = ["USA", "CHN", "JPN", "DEU", "KOR", "IND", "BRA", "MEX", "GBR", "FRA",
                   "ITA", "NLD", "ESP", "CAN", "AUS", "IDN", "SAU", "ZAF", "TUR", "VNM"]

# --- Features and cleaning (roadmap 11) ---
SHIP_TYPES = ["container", "drybulk", "general", "roro", "tanker"]
WINSOR_QUANTILES = (0.01, 0.99)
COVERAGE_RATIO_MIN = 0.7    # robustness R5

# --- Baselines (D10) ---
SIMPLE_SHIP_MIN_MONTHS = 12

# --- Hyperparameter grids (roadmap 13.2) ---
GRIDS = {
    "ridge": {"alpha": [0.1, 1, 10, 100]},
    "random_forest": {"n_estimators": [500], "max_depth": [None, 8, 16], "min_samples_leaf": [5, 20, 50]},
    "hist_gbm": {"learning_rate": [0.03, 0.1], "max_depth": [3, 6], "max_iter": [200, 600], "l2_regularization": [0, 1]},
    "xgboost": {"learning_rate": [0.03, 0.1], "max_depth": [3, 6], "n_estimators": [300, 800],
                "min_child_weight": [1, 10], "subsample": [0.8], "colsample_bytree": [0.8]},
}

# --- Inference (D11) ---
BOOTSTRAP_RUNS = 10_000
ALPHA = 0.05
RANDOM_SEED = 42
