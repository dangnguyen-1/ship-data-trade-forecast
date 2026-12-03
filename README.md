# Using Satellite Ship Data to Predict Trade Before It's Published

**Nowcasting monthly exports and imports for 136 countries from IMF PortWatch ship-tracking data with pooled machine learning models, benchmarked against simple baselines and the IMF's own estimates.**

Official trade figures arrive weeks or months late; ships report their positions in real time. This project aggregates daily cargo estimates from about 2,000 ports into country-month ship data, combines it with commodity prices and the latest official figures, and predicts each country's official year-over-year trade growth before it is published, under strict time-ordered testing. It is pre-registered: every analysis choice was committed before data collection, and the most recent 19 months were kept aside as a holdout and tested once.

Full write-up: **[docs/report.md](docs/report.md)**

## Main findings

| Question | Result |
|---|---|
| Do the models beat simple baselines? (H1) | Yes: 11% (exports) and 15% (imports) lower error than persistence, 19% and 23% lower than a per-country ship regression, on 2023–24; 21% and 18% lower than persistence in the 2025–26 holdout |
| How do they compare with the IMF's own estimates? (H2) | 2023–24: more accurate overall; the IMF is at least as good for the 20 largest economies. 2025–26: more accurate in every comparison, including the largest economies |
| Does ship data fail for hubs, air-freight or pipeline exporters, small islands, land-border traders? (H3) | Not detectably: no predicted group does significantly worse; commodity exporters do better for exports |
| What drives the predictions? (Q4) | Mostly recent official data and commodity prices; ship features add 2–3% overall but about 14% for the 20 largest economies |
| Robustness | The main result holds in all applicable checks, including reliable reporters only and ship data from the first 20 days of the month; country-specific models are far worse than pooling |

30 model variants were evaluated on test or holdout data; all are listed in [docs/trial_log.csv](docs/trial_log.csv).

## How it was done

- **Pre-registered:** [docs/preregistration.md](docs/preregistration.md), committed before any data was downloaded. Later changes, each with date and reason, are in [docs/deviations.md](docs/deviations.md).
- **No look-ahead:** nowcast on the 15th of the following month, official data only through month *m* − 3, quarterly expanding-window retraining, preprocessing from training rows only, no shuffling. Unit tests check each rule.
- **Validated data:** country aggregates match the IMF's own PortWatch totals; the test stage was locked in code until the model selection and the Q3 country flags (with sources) existed.

## Data

All sources are public; raw downloads are not included in the repository.

| Source | Content |
|---|---|
| IMF PortWatch (ArcGIS API) | Daily port calls and import/export tons by ship type, 2,071 ports, 2019 on; the IMF's monthly trade estimates (Monthly_TradeNow) |
| IMF IMTS (SDMX 3.0 API) | Official monthly goods exports and imports to the world, US dollars |
| IMF PCPS, FRED, New York Fed | Commodity price indices; broad dollar index; Global Supply Chain Pressure Index |
| World Bank, UN Comtrade, GeoNames, UN-OHRLLS, IMF DSBB | Country classifications and export composition, product exports, land borders, small island states, SDDS subscribers |

## Running it

Requires Python 3.11+.

```
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python run_all.py --download    # first time: downloads every source (about an hour; UN Comtrade needs a free API key in .env)
python run_all.py               # afterwards: reproduces every result from the downloaded data
```

`run_all.py` runs the unit tests, then the sample and features, validation and model selection, the test period, Q1–Q4 and the robustness checks. The holdout is not rerun (it was run once; see `docs/holdout_run.txt`).

## Repository layout

```
config.py          parameters, matching the pre-registration
run_all.py         reproduces every result
src/               downloads, aggregation, features, baselines, training, evaluation, Q2-Q4, robustness, holdout
tests/             leakage and formula unit tests (pytest)
data/manual/       hand-built inputs with sources: country flags, SDDS subscribers, SIDS list, Lunar New Year
data/raw/, interim/, processed/   downloads and derived tables (not committed)
output/tables/     result tables
output/figures/    figures
docs/              pre-registration, deviations, data log, trial log, report
```
