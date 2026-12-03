# Using Satellite Ship Data to Predict Trade Before It's Published

**Nowcasting monthly exports and imports for 136 countries from IMF PortWatch ship-tracking data with pooled machine learning models, benchmarked against simple baselines and the IMF's own estimates**

*Pre-registered study. Decisions fixed before any data was collected: [docs/preregistration.md](preregistration.md). Every later change, with its date and reason: [docs/deviations.md](deviations.md). Data notes and results log: [docs/data_log.md](data_log.md).*

---

## 1. Introduction

Official monthly trade figures arrive weeks or months after the month they describe. Ships, by contrast, report their positions in real time, and the IMF's PortWatch platform turns those signals into daily estimates of cargo loaded and unloaded at about 2,000 ports. This project asks whether that ship data, combined with commodity prices and the latest official figures, can predict each country's official year-over-year trade growth before it is published.

**Main findings** (test period 2023–2024, 136 countries, unless stated):

1. **The models beat both simple baselines** (H1 supported). The primary models cut the average error by **11% (exports) and 15% (imports) relative to persistence**, and by **19% and 23%** relative to a country-by-country regression on ship tonnage, with every month-block bootstrap interval below zero. The gains held in **2025–2026, a holdout tested once** (21% and 18% better than persistence).
2. **Against the IMF's own estimates, the result depends on the period** (H2, two-sided). In 2023–2024 the model was more accurate overall, while the IMF was at least as good for the 20 largest economies. In the 2025–2026 holdout the model was clearly more accurate everywhere, including the largest economies, where the IMF's error nearly doubled.
3. **The expected "problem" country types do not stand out** (H3 not supported). None of the five predicted flags (transshipment hubs, air-freight exporters, pipeline energy exporters, small islands, land-border traders) is associated with significantly worse relative accuracy. Commodity exporters do better than average for exports.
4. **Most of the gain comes from prices and recent official data, not from ship data** (Q4). Removing the ship features raises the error by only 2–3% overall, against 5–12% for prices or lagged official data. For the 20 largest economies, however, the ship features account for about 14% of the error, and without them the export model would be worse than persistence.
5. **Pooling is essential.** Country-specific models for the largest economies are far worse than persistence; the same economies, predicted by the pooled model, are not.

Thirty model variants were evaluated on test or holdout data; all are listed in [docs/trial_log.csv](trial_log.csv).

## 2. Background

**Official trade statistics.** Countries report the dollar value of goods exported (usually valued free on board) and imported (usually including cost, insurance and freight), with lags from weeks to several months, and revise them later. The IMF compiles them in its International Trade in Goods by partner country dataset (IMTS, formerly Direction of Trade Statistics). Year-over-year log growth removes most seasonality; Lunar New Year, which moves between January and February, is handled with a dedicated feature.

**Ship data.** Large vessels broadcast their position and draft through the Automatic Identification System (AIS). PortWatch identifies port calls and estimates cargo from changes in draft and a vessel's carrying capacity, by ship type (container, dry bulk, general cargo, roll-on/roll-off, tanker), daily from January 2019 (Cerdeiro and coauthors, IMF Working Paper 20/57). **Ship data measures tons, official data dollars:** a ton of crude oil is worth far less than a ton of electronics, and its value moves with prices. Trade by air, pipeline, road or rail is invisible.

**Prior work.** The IMF has developed country-level nowcasts from PortWatch data (**[verify title, authors and findings: IMF Working Paper 2026/099, Arslanalp and coauthors]**) and publishes estimates for many economies. This project's contribution is a single pooled machine learning model across 136 countries under strict time-ordered testing, a head-to-head benchmark against the IMF's published estimates, a systematic test of where ship data fails, and ablations showing what the ship data actually adds.

## 3. Data and sample

- **PortWatch:** daily port activity for all 2,071 ports (5,981,048 rows, January 2019 to November 2026), aggregated to 180 countries by month. The aggregates match the IMF's own country totals (median ratio 1.000 for imports, exports and port calls).
- **Official trade:** IMTS monthly exports and imports to the world, in US dollars, for 164 of the 180 countries (no data for Taiwan or for 15 territories counted under another country), January 2018 to July 2026, via the IMF's SDMX API.
- **Supporting data:** IMF commodity price indices (oil, gas, coal, iron ore, copper, agriculture, non-fuel), the broad US dollar index (FRED), the New York Fed's Global Supply Chain Pressure Index, Lunar New Year dates, and World Bank region and income groups.
- **The IMF's estimates:** PortWatch's Monthly_TradeNow series, monthly value indices (2024 = 100) for about 180 economies, found during the pilot.

**Pilot findings.** All sources worked; the IMF's API provides no past vintages of official data (Decision D4 falls back to the latest vintage); and the IMF's estimates can be downloaded, which made the Q2 benchmark possible for every sample country rather than a few G20 economies.

**Sample (D5).** 136 countries with at least one port, official data for at least 90% of months in 2019–2024, and at least 30 port calls a month; together 99.8% of 2019 trade among the 164 IMTS countries. Excluded: 16 economies without IMTS data and 28 with too few port calls (mostly small islands).

## 4. Method

**Target and timing.** Year-over-year log growth of official exports and imports in month *m*, nowcast on the 15th of month *m* + 1, using ship data through the end of *m*, prices through *m*, and official data only through *m* − 3 (a conservative publication lag).

**Features.** Ship tonnage growth; each ship type's contribution to it; port-call growth; 12-month ship-type shares; lags; the other flow's growth; a coverage ratio; commodity price growth and two tons-to-dollars interactions; dollar growth; supply-chain pressure; the latest official growth, its recent average and its gap with tonnage growth; month and Lunar New Year terms; region, income, trade size and tons per dollar. Unit tests confirm that no feature for month *m* changes when official data for *m* − 2 to *m*, or ship data after *m*, is altered.

**Models and scheme.** Ridge regression, random forest, histogram gradient boosting and XGBoost, pooled across countries, retrained every quarter on all country-months whose official data was available by then. Winsorizing cutoffs, fill values and scaling come from training rows only at each retraining date (also unit-tested).

**Baselines.** Persistence (the latest available official growth) and a simple ship model (a straight-line regression of official growth on tonnage growth for each country).

**Tuning and selection.** Each model's small grid was tuned on 2022 only, and the primary model for each flow was fixed by its 2022 error before 2023–2024 was touched: a **random forest for exports** and **gradient boosting for imports**. The test stage was locked in code until the model selection and the country flags for Q3 existed.

## 5. Q1: Accuracy

*Table 1. Test period 2023–2024, 136 countries, 3,264 country-months per flow (MAE and RMSE in percentage points of year-over-year growth).*

| Flow | Method | MAE | RMSE | Direction correct | Relative MAE vs persistence |
|---|---|---|---|---|---|
| Exports | **Random forest (primary)** | **24.51** | 49.95 | 65.7% | **0.893** |
| | Gradient boosting | 24.35 | 50.21 | 64.3% | 0.887 |
| | XGBoost | 24.42 | 50.36 | 63.6% | 0.890 |
| | Ridge | 25.69 | 50.39 | 58.4% | 0.936 |
| | Persistence | 27.45 | 57.84 | 64.3% | 1.000 |
| | Simple ship model | 30.40 | 57.08 | 47.2% | 1.108 |
| Imports | **Gradient boosting (primary)** | **14.62** | 24.00 | 65.0% | **0.849** |
| | Random forest | 15.21 | 24.41 | 65.6% | 0.883 |
| | XGBoost | 14.94 | 24.13 | 65.8% | 0.867 |
| | Ridge | 15.95 | 24.37 | 56.9% | 0.926 |
| | Persistence | 17.23 | 27.82 | 63.7% | 1.000 |
| | Simple ship model | 19.07 | 28.20 | 53.7% | 1.107 |

**H1 is supported for both flows.** The primary model's MAE minus persistence's is −2.94 for exports (95% month-block interval −4.61 to −1.34) and −2.60 for imports (−3.32 to −1.92); against the simple ship model, −5.89 (−7.02 to −4.85) and −4.44 (−5.41 to −3.50). The gains are close to those seen on the 2022 validation year (16% and 24% vs persistence).

**The errors are large because small, volatile economies dominate the average.** The median error is about half the mean, and for the 20 largest economies the MAE is about 6–7 points. There, the export model is only 2% better than persistence (6.78 vs 6.91), while the import model is 22% better (6.19 vs 7.92). Figure 1 shows the error by month.

**The simple ship model is worse than persistence** for both flows: raw tonnage, mapped country by country, does not beat carrying forward the last official figure.

## 6. Q2: Comparison with the IMF's estimates

The IMF's value indices were converted to the same target as roadmap 15.1 specifies: rebased so their 2024 average equals the official 2024 average, then compared with the official value 12 months earlier.

*Table 2. Primary model vs the IMF's estimates on the same country-months (MAE; difference with a 95% month-block interval).*

| Period | Sample | Flow | Model | IMF | Difference |
|---|---|---|---|---|---|
| Test 2023–24 | All 136 | Exports | 24.51 | 27.20 | −2.68 (−4.82 to −0.55) |
| | | Imports | 14.62 | 16.33 | −1.70 (−3.02 to −0.38) |
| | 20 largest | Exports | 6.78 | 6.07 | +0.71 (−0.03 to 1.51) |
| | | Imports | 6.19 | 5.82 | +0.38 (−0.50 to 1.25) |
| Holdout 2025–26 | All 136 | Exports | 20.55 | 31.07 | −10.52 (−12.78 to −8.22) |
| | | Imports | 13.25 | 20.83 | −7.57 (−9.10 to −6.10) |
| | 20 largest | Exports | 6.82 | 11.46 | −4.64 (−6.29 to −2.88) |
| | | Imports | 6.86 | 10.86 | −4.00 (−5.34 to −2.66) |

In 2023–2024, the model was more accurate across all countries, but the IMF was at least as good for the largest economies, and called the direction of change more often (76% vs 71% for exports). In the 2025–2026 holdout, the model was clearly more accurate in every comparison and called the direction more often too. **The IMF's error on the largest economies nearly doubled between the two periods, while the model's stayed near 6.8.**

**Fairness notes.** The IMF series is the current version and was probably revised against official data with hindsight, which would favor it in the earlier period; the holdout months are closer to genuine nowcasts. The 2025–2026 period also brought tariff shocks and the Strait of Hormuz disruption (the IMF's export estimate for Kuwait in May 2026 is zero), which may hurt a method leaning directly on ship movements more than one combining ship data with prices and official figures. The two explanations cannot be separated here. The IMF's method is country-specific and its timing differs from this project's nowcast date.

## 7. Q3: Where ship data fails

**The model beats persistence in 98 of 136 countries for exports and 118 for imports** (median relative MAE 0.856 and 0.798). Country flags were defined from public sources before any test result was seen (Appendix C of the roadmap; sources in data/manual/).

**H3 is not supported.** In a regression of each country's relative MAE on all six flags, trade size and tons per dollar (robust standard errors), three of the five predicted coefficients are positive for each flow, but none is significant, and the flags explain little (R² 0.11 for exports, 0.05 for imports). The grouped comparisons agree: no predicted group's median differs significantly from the rest. **Commodity exporters do better than average for exports** (coefficient −0.108, p = 0.036; median 0.79 vs 0.92), consistent with the model converting tons into dollars through prices. The worst countries are a mixed set (for exports: Kuwait, France, French Polynesia, Morocco, Venezuela; for imports: the UAE, DR Congo, Azerbaijan, Kazakhstan). **[Insert Figure 3, the world map, if geopandas was installed.]**

## 8. Q4: What drives the models

*Table 4. Change in test-period MAE when a feature group is removed (primary model, same settings; positive = the group helps). Point estimates.*

| Removed | Exports, all | Exports, 20 largest | Imports, all | Imports, 20 largest |
|---|---|---|---|---|
| Lagged official data | +1.42 | +0.90 | +1.78 | +1.24 |
| Commodity prices | +1.36 | +0.94 | +1.55 | +2.39 |
| Ship features | +0.56 | +0.97 | +0.44 | +0.86 |

**The ship features add real but modest accuracy overall** (2–3% of the error), less than prices or recent official data; the SHAP rankings agree, with the latest official growth, oil prices and the recent official average on top (Figures 4 and 5). **For the 20 largest economies, the ship features matter much more** (about 14% of their error); for their exports, the model without ship data would be worse than persistence. **H4 is supported for exports** (removing prices hurts commodity exporters most, +2.36) but not for imports, where the largest economies are hurt most, consistent with energy import bills moving with oil prices.

## 9. Robustness, limitations and holdout

**Robustness.** The main result holds in every applicable check for both flows (relative MAE vs persistence, exports / imports): official data through *m* − 2 (0.894 / 0.865), no 2020 in training (0.901 / 0.868), low-coverage months dropped (0.905 / 0.849), hubs out of training (0.896 / 0.848), log growth by ship type (0.893 / 0.845), ship data from the first 20 days only (0.889 / 0.851), and only the 64 countries subscribing to the IMF's SDDS data standards (0.889 / 0.836). The last check matters: the official data includes IMF gap-filling for countries that do not report promptly, and the model's gains are just as large among reliable reporters. The 20-day result means the nowcast could be made about ten days earlier at no loss. **Country-specific models** for the 20 largest economies are far worse than persistence (1.41 / 1.25), while the pooled model on the same economies is not. Vintages could not be checked (no IMTS vintages).

**Holdout (January 2025 to July 2026, run once).** The model beats both baselines across all countries (relative MAE 0.787 for exports, 0.825 for imports). For the 20 largest economies, both flows are within noise of persistence (0.967 and 0.978): the test-period gain for big economies' imports did not carry over. One IMF value (Kuwait, May 2026, an index of zero) was excluded from the holdout's Q2 table after the run, with no model rerun (deviations log).

**Limitations.**
- PortWatch revises its history; this project uses one downloaded version, not data as it existed in real time.
- IMTS past vintages are not available, so official data is the latest version throughout, and some values for non-reporting countries are IMF estimates that the API does not flag (addressed by the reporters-only check).
- The IMF benchmark is likely its revised series, not the estimates it published at the time.
- The sample starts in 2019; training includes the pandemic's extreme swings.
- Tons are not dollars; prices only partly bridge the gap. Air, pipeline, road and rail trade are invisible to ship data.
- Q3 flags rest partly on documented judgment (hubs, pipelines), and groups are small; ablation effects are point estimates without intervals.

## 10. Conclusion

Ship data helps predict official trade, but its distinct contribution is smaller than the headline suggests: a pooled model's gains over persistence come mostly from using commodity prices and recent official data well, with ship data adding a modest increment overall and a substantial one for the largest economies. The model was more accurate than the IMF's estimates in the most recent, least-revised period. The country types expected to defeat ship data did not stand out, and pooling across countries, rather than modeling each separately, is what makes the approach work.

## Appendix

- Pre-registration, deviations, data log: [docs/](.)
- Tables: output/tables/ (q1_*, q2_*, q3_*, q4_*, robustness.csv, holdout_*); figures: output/figures/
- Country flags and sources: data/manual/country_flags*.csv, sids_un.csv, sdds_subscribers.csv
