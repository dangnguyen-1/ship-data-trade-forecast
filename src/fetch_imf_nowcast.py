"""
Phase 3 / Q2 (roadmap 6.3, 15): the IMF's own trade estimates, from PortWatch's Monthly_TradeNow service.

Usage, from the repo root:
    python -m src.fetch_imf_nowcast

Monthly value and volume indices of exports and imports (2024 = 100) for about 180 economies and IMF country
groups, 2019 on, with the IMF's country totals of ship port calls and tons by type.
Output: data/raw/imf_nowcast/monthly_tradenow_<date>.csv (as downloaded, not committed)
"""

from datetime import date

import pandas as pd

import config
from src.fetch_portwatch import BASE, query_all

TRADENOW = BASE + "/Monthly_TradeNow/FeatureServer/0/query"


def main():
    df = pd.DataFrame(query_all(TRADENOW, "1=1"))
    config.RAW_IMF_NOWCAST.mkdir(parents=True, exist_ok=True)
    path = config.RAW_IMF_NOWCAST / f"monthly_tradenow_{date.today().isoformat()}.csv"
    df.to_csv(path, index=False)
    countries = df[df["ISO3"].astype(str).str.len() == 3]
    print(f"Saved {path.name}: {len(df):,} rows; {countries['ISO3'].nunique()} countries and "
          f"{df['ISO3'].nunique() - countries['ISO3'].nunique()} groups; {df['date'].min()} to {df['date'].max()}")


if __name__ == "__main__":
    main()
