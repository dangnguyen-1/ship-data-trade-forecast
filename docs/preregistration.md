# Pre-registration

Project: Using Satellite Ship Data to Predict Trade Before It's Published.
Machine learning models on IMF PortWatch ship-tracking data, predicting countries' official monthly exports and imports, benchmarked against simple baselines and the IMF's own nowcasts.

These decisions are fixed before any data is collected or any model is trained. The commit timestamp of this file is the record. Any later change goes in `docs/deviations.md` (date, original decision, new decision, reason); this file is not edited after the first commit.

**State of the work at this commit.** No data has been downloaded and no model has been trained.

## 1. Questions and hypotheses

**Q1 (accuracy).** H1: the selected machine learning model beats both simple baselines (persistence and the simple ship model) out of sample, for exports and for imports, with a bootstrap 95% interval for the MAE difference that lies below zero for both.

**Q2 (IMF benchmark).** H2 (two-sided): for the countries and months where the IMF publishes nowcasts, the pooled model's accuracy is compared with the IMF's. Either outcome is reported.

**Q3 (where it fails).** H3: accuracy gains over the baselines are smallest for transshipment hubs, air-freight-heavy exporters, pipeline energy exporters, small island developing states and heavy land-border traders. Supported if those flags have positive coefficients in the country-level regression (Section 6).

**Q4 (what drives the model).** H4: commodity price features improve accuracy, mainly for commodity exporters, by converting tons into dollar values. SHAP analysis identifies which ship types matter most for which country types.

## 2. Decisions

**D1: Periods.** PortWatch starts 1 January 2019, so year-over-year features start in January 2020. Initial training: January 2020 to December 2021. Validation (tuning and model selection): January to December 2022. Test (main results): January 2023 to December 2024. Holdout: January 2025 to the latest month with official data for most countries, analyzed once at the end.

**D2: Targets.** Year-over-year log growth of official exports and of official imports, in US dollars, from the IMF IMTS dataset (partner: world). Separate models for each flow.

**D3: Nowcast date and information set.** The nowcast for month m is made on the 15th day of month m + 1. Features may use PortWatch data up to the end of month m, monthly commodity prices up to month m, and official trade data only up to month m − 3 (robustness: m − 2).

**D4: Official data vintages.** If the IMF portal provides past vintages, each feature uses the vintage available on the nowcast date, and evaluation uses the latest vintage. If not, the latest vintage is used throughout, and this is stated as a limitation.

**D5: Country sample.** A country is included if it has (a) at least one port in PortWatch, (b) official monthly trade data for at least 90% of months from January 2019 to December 2024, and (c) on average at least 30 port calls per month. Landlocked countries are excluded by construction and listed separately.

**D6: Features.** As listed in Section 3, all measured on the nowcast date.

**D7: Models.** Ridge regression, random forest, gradient boosting (scikit-learn's histogram-based version) and XGBoost, each pooled across countries, trained separately for exports and imports.

**D8: Training scheme.** Retrain once per quarter. For quarter Q with first month m0, training rows are all country-months with target month m <= m0 − 3. Winsorization cutoffs, fill values and scaling parameters are computed from those rows only. Hyperparameters are tuned once, on the validation year (2022).

**D9: Model selection.** For each flow, the primary model is the one with the lowest 2022 validation MAE, recorded in `docs/data_log.md` with the date before any test-period evaluation.

**D10: Baselines.** (a) Persistence: the latest available official growth (month m − 3) carried forward. (b) Simple ship model: for each country, a linear regression of official growth on PortWatch tonnage growth over its own past data (expanding window, at least 12 months; otherwise the pooled version of the same regression). (c) IMF nowcasts, where published (Q2 only).

**D11: Inference.** Bootstrap 95% intervals for MAE differences, resampling whole months (all countries in a month together), 10,000 draws.

**D12: Country flags for Q3.** Defined from public sources before evaluating test results (Section 7), saved in `data/manual/country_flags.csv` with sources. The flags are not used as model features.

**D13: Trial log.** Every model variant evaluated on the test period is logged in `docs/trial_log.csv`; the count is reported.

## 3. Features (roadmap 11)

- **Growth:** year-over-year log growth in percent for totals; for ship-type components, the contribution to total growth: 100 × (tons_type,m − tons_type,m−12) / tons_total,m−12.
- **Ship features (month m, the flow being modeled):** total ton growth; contributions of container, dry bulk, general cargo, ro-ro and tanker; port-call growth; 12-month shares of tanker, container and dry bulk; ton growth lagged 1 and 2 months; ton growth of the opposite flow; coverage ratio (active ports in month m / the country's median active ports).
- **Prices and global:** year-over-year log growth of oil, gas, coal, iron ore, copper, agricultural and non-fuel commodity prices; oil growth × tanker share; average of iron ore and copper growth × dry bulk share; broad dollar index growth; Global Supply Chain Pressure Index.
- **Lagged official data:** growth in m − 3; average growth over m − 3 to m − 5; gap between official growth and ton growth in m − 3.
- **Calendar:** month of year; Lunar New Year shift (1 if in month m but not m − 12, −1 for the reverse, 0 otherwise), interacted with an East Asia indicator.
- **Country characteristics:** region and income group; log 2019 trade value; 2019 tons per dollar.
- **Optional:** year-over-year transit growth through the Suez Canal, Panama Canal and Strait of Hormuz.

## 4. Cleaning rules (roadmap 11.8)

- Winsorize the target and all growth features at the 1st and 99th percentiles, with cutoffs from training rows only at each retraining date.
- Missing values: native handling in gradient boosting and XGBoost; for ridge and random forest, the training-row median plus a missing-value indicator.
- Ridge features standardized with training-row means and standard deviations.

## 5. Hyperparameter grids (roadmap 13.2)

| Model | Grid |
|---|---|
| Ridge | alpha in {0.1, 1, 10, 100} |
| Random forest | 500 trees; max depth in {none, 8, 16}; minimum leaf size in {5, 20, 50} |
| Gradient boosting | learning rate in {0.03, 0.1}; max depth in {3, 6}; iterations in {200, 600}; L2 penalty in {0, 1} |
| XGBoost | learning rate in {0.03, 0.1}; max depth in {3, 6}; trees in {300, 800}; minimum child weight in {1, 10}; row and column subsampling 0.8 |

## 6. Evaluation (roadmap 14–16)

- **Q1 table, test period, per flow, all four models and both baselines:** MAE, RMSE, directional accuracy, relative MAE vs persistence, relative MAE vs the simple ship model. H1 supported if both bootstrap intervals (D11) for the primary model's MAE difference lie below zero.
- **Q3:** per-country relative MAE vs persistence and vs the simple ship model; grouped medians by flag with bootstrap intervals over countries; OLS of country relative MAE on the flags, log trade size and tons per dollar, with robust standard errors.
- **Q4:** SHAP importance and dependence for the primary model on test rows; ablations without price features, without lagged official data, and without ship features, each logged in the trial log.

## 7. Country flags (roadmap Appendix C), defined before test evaluation

| Flag | Rule |
|---|---|
| Transshipment hub | Main ports handle a large transshipment share, from UNCTAD's Review of Maritime Transport or similar port statistics |
| Air-freight-heavy exporter | High-tech exports at least 30% of manufactured exports (WDI), or a major pharmaceutical or gold exporter by value |
| Pipeline energy exporter | Fuel exports at least 25% of merchandise exports and substantial pipeline exports of oil or gas |
| Small island developing state | On the UN list |
| Heavy land-border trader | At least 40% of 2019 trade with countries sharing a land border |
| Major commodity exporter | Fuel, ores and metals, and food together at least 50% of merchandise exports |

## 8. Robustness and holdout (roadmap 17)

| ID | Change |
|---|---|
| R1 | Official data through m − 2 available |
| R2 | 2020 dropped from all training sets |
| R3 | Latest vs real-time vintages for lagged official data (if available) |
| R4 | Separate models for the 20 largest economies instead of pooling |
| R5 | Country-months with coverage ratio below 0.7 dropped |
| R6 | Transshipment hubs excluded from training (still predicted) |
| R7 | Log growth by ship type (with a small-value floor) instead of contributions |
| R8 (optional) | Only the first 20 days of month m |

Each check is recorded with a holds / weakens / reverses summary. The holdout is run once, after everything else is final, with results reported separately and nothing changed afterwards.
