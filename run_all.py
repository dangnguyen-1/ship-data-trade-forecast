"""
Reproduce every result, in order.

Usage, from the repo root:
    python run_all.py              # from the data already downloaded (data/raw/, data/interim/)
    python run_all.py --download   # first re-download every source and rebuild the country flags
                                   # (needs internet access, and COMTRADE_API_KEY in .env for UN Comtrade)

The holdout (src.holdout) is not run: D1 allows one run, recorded in docs/holdout_run.txt.
Note: downloading again fetches the sources' current versions (PortWatch and the IMF revise past data).
"""

import argparse
import subprocess
import sys

DOWNLOAD = [
    ["-m", "src.fetch_portwatch"],
    ["-m", "src.build_country_month"],     # needed by fetch_imts (country list)
    ["-m", "src.fetch_imts"],
    ["-m", "src.fetch_imf_nowcast"],
    ["-m", "src.fetch_supporting"],
]
FLAGS = [
    ["-m", "src.build_flags"],
    ["-m", "src.build_flags_products"],
    ["-m", "src.assemble_flags"],
]
ANALYSIS = [
    ["-m", "pytest", "-q"],                 # leakage and formula unit tests must pass first
    ["-m", "src.build_country_month"],
    ["-m", "src.build_features"],           # country sample (D5) and model tables
    ["-m", "src.train"],                    # 2022 validation and model selection (D9)
    ["-m", "src.train", "--stage", "test"], # test-period predictions, 2023-2024
    ["-m", "src.evaluate"],                 # Q1
    ["-m", "src.benchmark_imf"],            # Q2
    ["-m", "src.heterogeneity"],            # Q3
    ["-m", "src.explain"],                  # Q4: SHAP and ablations
    ["-m", "src.robustness"],               # R1-R9
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    steps = (DOWNLOAD + FLAGS if args.download else []) + ANALYSIS
    for step in steps:
        name = " ".join(step[1:])
        print(f"\n=== {name} ===", flush=True)
        if subprocess.run([sys.executable, *step]).returncode != 0:
            sys.exit(f"{name} failed; stopping.")
    dedupe_trial_log()
    print("\nAll steps completed. Results in output/tables and output/figures.")


def dedupe_trial_log():
    """Rerunning a stage appends its variants again; keep one row per variant (the count stays honest)."""
    import pandas as pd
    import config
    path = config.DOCS / "trial_log.csv"
    if path.exists():
        log = pd.read_csv(path)
        key = [c for c in ("phase", "flow", "variant", "period") if c in log.columns]
        before = len(log)
        log = log.drop_duplicates(subset=key, keep="first")
        log.to_csv(path, index=False)
        print(f"Trial log: {len(log)} distinct rows ({before - len(log)} duplicates from reruns removed)")


if __name__ == "__main__":
    main()
