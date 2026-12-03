# Data log

## Pilot, step 1: PortWatch (2026-12-03)
- Access: PortWatch's ArcGIS API (services9.arcgis.com/weJ1QsnbMYJlCHdG). The daily port service is now Daily_Ports_Data (Daily_Trade_Data no longer exists). Port metadata: PortWatch_ports_database (2,071 ports; includes ISO3, continent, vessel counts by type, each port's share of its country's maritime imports and exports).
- Daily fields: date, year, month, day, portid, portname, country, ISO3; portcalls, import and export (metric tons), each split into container, dry_bulk, general_cargo, roro and tanker, plus a non-tanker "cargo" subtotal and the total. Matches roadmap Appendix B.
- Pilot ports (Shanghai, Rotterdam, Santos, Yokohama, Los Angeles-Long Beach): 2,888 daily rows each, 2019-01-01 to 2026-11-27, no missing days.
- Port names must be matched with the country: "Santos" also matches General Santos, Philippines.
- Other services found on the server: Monthly_TradeNow (to check: possibly the IMF trade nowcasts, Q2), PortWatch_countries_database, Daily_Trade_Data_WLD.

## Pilot, steps 2-3: IMF data (2026-12-03)
- IMTS via the IMF SDMX 3.0 API: https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/IMTS/1.0.0/{COUNTRY}.{INDICATOR}.{COUNTERPART}.{FREQ}, several values joined with "+". Exports XG_FOB_USD, imports MG_CIF_USD, partner World G001, monthly M. CSV via Accept: application/vnd.sdmx.data+csv;version=2.0.0. OBS_VALUE in US dollars (SCALE 6 is the display unit). No API key needed.
- Vintages: includeHistory=true returned one value per country-month (one publication date, 2026-10-31). D4: latest vintage used throughout unless the portal's Vintage selector provides earlier releases; stated as a limitation.
- Latest month for the six pilot countries: July 2026 (about four months' lag in December 2026).
- IMF nowcasts (Q2): PortWatch service Monthly_TradeNow, about 180 economies and IMF regional groups, monthly 2019-01 to 2026-10. Value and volume indices of exports and imports (2024 = 100) plus country totals of ship port calls and tons by type. It is an estimate, not spliced official data: e.g. Brazil 2022 exports 116.6 vs official 99.2; Japan 2025 98.3 vs 104.3; Albania far off (2019: 23.5 vs 74.6). Likely produced with the current model and data rather than as published at the time (limitation).

## Pilot, step 4: sanity check (2026-12-03)
- Correlation of year-over-year growth with official export value (IMTS), from Monthly_TradeNow country totals:
  - raw ship export tons, 2023-24: ALB 0.44, BRA 0.42, DEU -0.17, IND 0.63, JPN -0.19, ZAF 0.12; 2020-25: 0.08, 0.02, 0.40, 0.40, 0.51, 0.44.
  - IMF value estimate, 2023-24: 0.39, 0.27, -0.21, 0.62, 0.20, 0.60; 2020-25: 0.34, 0.75, 0.60, 0.80, 0.81, 0.83.
- Interpretation: the data and country mapping are sound (the IMF's value estimate tracks official exports closely over 2020-25 for large economies). Raw tons track dollar values poorly where prices move (Brazil 0.02 vs 0.75), consistent with H4. 2020-25 correlations are driven largely by the pandemic swings; in the calmer 2023-24 test period signal is weak even for the IMF estimate, so modest gains over baselines are expected.

## Pilot decisions (roadmap 6.5)
- PortWatch fields and history as expected: proceed (Daily_Ports_Data).
- IMTS vintages not available through the API: latest vintage throughout (D4 fallback), limitation.
- IMF nowcasts downloadable (Monthly_TradeNow, ~180 economies): Q2 as planned, using the value indices converted to year-over-year growth; limitation that they are likely current estimates rather than as published at the time.

## PortWatch full download (src/fetch_portwatch.py), 2026-12-03
- Daily_Ports_Data for all 2,071 ports in PortWatch_ports_database: 5,981,048 rows (2,071 ports x 2,888 days), 2019-01-01 to 2026-11-27, no empty ports, none ending early. Cached in data/raw/portwatch/daily/ (not committed); manifest.csv records rows, dates and download time per port.
- One interruption (local internet outage); resumed from the cache. Manifest entries for ports saved after the last manifest write are now filled in from the files at startup.

## Country-month aggregation (src/build_country_month.py), 2026-12-03
- 17,100 country-months: 180 countries x 95 months (2019-01 to 2026-11). November 2026 has 27 days (data to 2026-11-27); flagged by days_observed.
- Validation against the IMF's country totals in Monthly_TradeNow (same underlying port data): median ratio ours / IMF = 1.000 for imports, exports and port calls; at least 90% of months within 2% for 178 of 180 countries (imports, port calls) and 174 of 180 (exports); no country differs by more than 5% (median). The port-to-country mapping is confirmed.

## IMTS full download (src/fetch_imts.py), 2026-12-03
- 164 of the 180 PortWatch countries have IMTS data (33,784 rows, January 2018 to July 2026). No data for Taiwan and 15 territories (BES, BLM, COK, CYM, GLP, GUF, MAF, MNP, MTQ, MYT, PRI, REU, TCA, VGB, VIR).
- All 164 countries have at least 90% of months 2019-2024 for both flows, and all series end in July 2026; estimates are not flagged (see deviations, R9).
- IMF nowcast series: monthly_tradenow_2026-12-03.csv, 18,424 rows, 180 countries and 16 IMF groups (the script's summary line miscounts groups, whose codes are also three characters long), 2019-01 to 2026-10.

## Supporting data (src/fetch_supporting.py), 2026-12-03
- Commodity prices: IMF PCPS (SDMX 3.0, IMF.RES/PCPS), DATA_TRANSFORMATION = INDEX (the dataflow also has INDEX_PCH, INDEX_PCHY and USD; growth rates are computed in the project, so only INDEX is used). POILAPSP, PNGAS, PCOAL, PIORECR, PCOPP, PAGRI, PNFUEL, 2017-01 to 2026-10.
- Broad dollar index: FRED DTWEXBGS (daily), monthly average, to 2026-11.
- GSCPI: New York Fed gscpi_data.xlsx, which is served in the old Excel format (.xls) despite its name; read with xlrd. 1998-01 to 2026-10. The New York Fed re-estimates the full history with each release (limitation: current vintage, as with IMTS).
- Lunar New Year dates 2018-2026: data/manual/lunar_new_year.csv (hand-entered).

## Country sample and features (src/build_features.py), 2026-12-03
- D5 sample: 136 of 180 PortWatch countries. Excluded: 16 without IMTS data (Taiwan and 15 territories), 28 with fewer than 30 port calls per month on average 2019-2024 (mostly small islands). Full list with reasons: output/tables/country_sample.csv.
- The 136 countries account for 99.8% of 2019 trade (exports + imports) of the 164 IMTS countries.
- Model tables: 11,152 rows per flow (136 countries x 82 months, 2020-01 to 2026-10), 46 features; target available for 10,744 rows (to 2026-07). Missing feature values at most 3.7% of rows (lagged ship features in early 2020, which need pre-2020 data).
- Unit tests (roadmap 11.9): 5 passed, including that no feature for month m changes when official data for m - 2 to m, or ship data after m, is altered.

## Model selection on the 2022 validation year (src/train.py, D9), 2026-12-03
- Validation MAE (percentage points of year-over-year log growth), 136 countries, four quarterly retrainings in 2022:
  exports: random forest 22.505, XGBoost 22.676, hist gradient boosting 22.865, ridge 29.126; persistence 26.929, simple ship model 30.130.
  imports: hist gradient boosting 13.528, XGBoost 14.267, random forest 14.897, ridge 20.760; persistence 17.877, simple ship model 20.579.
- PRIMARY MODELS (fixed from this date, before any test-period evaluation):
  exports: random forest {"n_estimators": 500, "max_depth": 16, "min_samples_leaf": 20}
  imports: hist gradient boosting {"learning_rate": 0.03, "max_depth": 3, "max_iter": 200, "l2_regularization": 0}
- Full grid results: output/tables/validation_grid.csv; selection: output/models/selection.json.
- Validation diagnostics (2022 only, no test data used): errors are dominated by small, volatile economies. Exports: mean error 22.5, median 10.8; |actual growth| median 18.4, 90th percentile 64.4, maximum 468.6 (Antigua and Barbuda); 20 largest economies MAE 7.3 (persistence 7.8), other 116 MAE 25.1 (persistence 30.2). Imports: mean 13.5, median 8.8; 20 largest MAE 7.3 (persistence 9.6), others 14.6 (19.3). No change to models or evaluation (pre-registered).

## SDDS subscribers for R9 (data/manual/sdds_subscribers.csv), 2026-12-03
- Source: IMF Dissemination Standards Bulletin Board (dsbb.imf.org), SDDS and SDDS Plus country lists, copied from the website on 2026-12-03 (country codes taken from each country's DSBB page link). 48 SDDS subscribers (the euro area aggregate excluded) and 32 SDDS Plus adherents (consistent with the IMF's statement that Mauritius, March 2026, was the 32nd). Both tiers count as reporters for R9. Saved before any test-period result was evaluated.


## Q3 country flags (data/manual/country_flags.csv), 2026-12-03, before any test-period evaluation
- Computed (src/build_flags.py): commodity exporter, high-tech share, pipeline candidates (WDI 2019, nearest year otherwise), land-border trade share (IMTS 2019 by partner, monthly data summed, World total as denominator; neighbours from GeoNames).
- Pharmaceutical / gold exporters (src/build_flags_products.py): UN Comtrade reported exports, HS 30 or HS 7108 >= 25% of total exports, 2019 (nearest year 2017-2021 otherwise), via the free Comtrade API with a key (the keyless preview was rate-limited). Reporter codes restricted to current, single-country entries (the reference list also holds expired codes, e.g. Belgium-Luxembourg before 1999). 128 of 136 countries have data; none for GIB, GIN, GNQ, NCL, SOM, SXM, TKM, VEN. Flagged: IRL (pharma 31.3%), GHA, GUY, LBN, SDN (2018), SUR, TZA (gold).
- Small island developing states: UN-OHRLLS list (data/manual/sids_un.csv), 25 in the sample.
- Transshipment hubs and pipeline exporters: documented decisions for all 12 hub and 32 pipeline candidates, with sources (data/manual/country_flags_manual.csv). Hubs (9): SGP, MYS, LKA, MLT, ESP, MAR, OMN, PAN, HKG; not NLD (35.9%), BEL (29.0%), ARE (no source with a share). Pipeline exporters (11): RUS, NOR, DZA, AZE, KAZ, QAT, LBY, IRN, IRQ, MOZ, NGA; not EGY (2019 exports not documented) or the other fuel-heavy exporters (by ship). Canada exports by pipeline but its fuel share (22%) is below the pre-registered 25% condition, so it is not flagged.
- Assembled by src/assemble_flags.py. A country lacking the data for a rule gets 0 for that rule, with the gap recorded in missing_data.

## Q1 test-period results (src/train.py --stage test, src/evaluate.py), 2026-12-03
- 3,264 country-months per flow (136 countries x 24 months), every method on the same rows.
- Exports: primary random forest MAE 24.514 (RMSE 49.95); persistence 27.449; simple ship model 30.403. Relative MAE 0.893 vs persistence, 0.806 vs simple ship. MAE difference vs persistence -2.936 (95% month-block interval -4.612 to -1.335); vs simple ship -5.889 (-7.020 to -4.848). H1 supported.
- Imports: primary hist gradient boosting MAE 14.623 (RMSE 24.00); persistence 17.225; simple ship 19.065. Relative MAE 0.849 and 0.767. Differences -2.602 (-3.321 to -1.921) and -4.442 (-5.414 to -3.496). H1 supported.
- 20 largest economies: exports MAE 6.78 vs persistence 6.91 (relative 0.98); imports 6.19 vs 7.92 (0.78). Other 116: exports 0.89, imports 0.85.
- Trial log: 8 test-period variants (4 models x 2 flows).

## Q2 results (src/benchmark_imf.py), 2026-12-03
- IMF estimates (Monthly_TradeNow value indices) converted per roadmap 15.1: index rebased to the official 2024 average, growth against the official value 12 months earlier. All 136 sample countries overlap (3,264 country-months per flow).
- All countries: exports MAE primary 24.514 vs IMF 27.198 (difference -2.684, 95% month-block interval -4.818 to -0.548); imports 14.623 vs 16.325 (-1.702; -3.019 to -0.381). Model better on MAE. RMSE: exports 49.95 vs 47.70 (IMF lower), imports 24.00 vs 24.42. Directional accuracy: IMF higher (exports 0.706 vs 0.657; imports 0.723 vs 0.650).
- 20 largest economies: exports 6.777 vs IMF 6.066 (difference +0.711; -0.028 to 1.508); imports 6.191 vs 5.815 (+0.375; -0.497 to 1.252). No clear difference, point estimates favor the IMF; IMF directional accuracy higher (0.756 vs 0.708; 0.806 vs 0.729).
- Alternative conversion (growth of the IMF index itself) is much less accurate (exports MAE 39.4), as expected, since it includes the IMF's error in both months.
- Fairness notes: IMF series is likely the current, revised version; country-specific method; different timing (roadmap 15.3).

## Q3 and Q4 results (src/heterogeneity.py, src/explain.py), 2026-12-03
- Q3: primary model beats persistence in 98 of 136 countries (exports; median relative MAE 0.856) and 118 of 136 (imports; 0.798). H3 not supported: in the regression on all flags (HC1), 3 of 5 predicted coefficients positive for each flow, none significant. Commodity exporters do better for exports (coefficient -0.108, p = 0.036; grouped median 0.791 vs 0.916). R2 0.110 (exports), 0.054 (imports).
- Q4 ablations (change in test MAE when a group is removed): exports: lagged official +1.416, prices +1.360, ship features +0.561; imports: lagged official +1.775, prices +1.552, ship +0.444. For the 20 largest economies, removing ship features raises MAE by +0.966 (exports) and +0.856 (imports), about 14% of their MAE. H4: removing prices hurts commodity exporters most for exports (+2.358 vs +1.360 overall), supported; for imports the 20 largest are hurt most (+2.388), not commodity exporters. Ablation changes are point estimates (no intervals specified).
- SHAP (primary models, test rows): top features y_lag3, oil_g, y_lag3to5_avg for both flows; ship features (calls_g, ton_g, contrib_container) further down.
- Trial log: 6 ablation variants added (14 test-period variants in total).

## Robustness results (src/robustness.py), 2026-12-03
- Main result holds (model beats persistence, month-block interval below zero) in R1, R2, R5, R6, R7, R8 and R9 for both flows. Relative MAE vs persistence: exports 0.889-0.905 (main 0.893), imports 0.836-0.868 (main 0.849). R3 not run (no IMTS vintages).
- R4: country-specific models for the 20 largest economies are much worse than persistence (exports 1.414, imports 1.253; verdict reverses), while the pooled model on the same 20 is at 0.980 (exports, interval includes zero) and 0.782 (imports, holds). Pooling is essential.
- R8: ship features from days 1-20 only give the same accuracy (0.889, 0.851): the nowcast could be made about ten days earlier.
- R9: reporters only (64 SDDS countries): 0.889 and 0.836, so IMF gap-filling in IMTS is not driving the results.
- Trial log: 14 robustness variants added (28 test-period variants in total).

## Holdout results (src/holdout.py), run once on 2026-12-03; Q2 recomputed for one non-finite value (see deviations)
- Months 2025-01 to 2026-07, 136 countries (exports 2,583 / imports 2,584 country-months).
- Q1: exports MAE 20.549 vs persistence 26.113 (relative 0.787; interval -6.968 to -4.122) and simple ship 23.371; imports 13.254 vs 16.075 (0.825; -3.438 to -2.214) and 16.270. Model beats both baselines. 20 largest economies: exports 6.815 vs 7.046 (0.967, interval includes zero); imports 6.860 vs 7.012 (0.978, interval includes zero): the test-period big-economy imports gain (0.78) does not carry over.
- Q2: model better than the IMF estimates in all four comparisons: exports all -10.523 (-12.776 to -8.217), 20 largest -4.642 (-6.290 to -2.875); imports all -7.572 (-9.102 to -6.103), 20 largest -3.997 (-5.336 to -2.662). Directional accuracy model > IMF in all four. The IMF's error for the 20 largest economies rose from 6.07 (test) to 11.46 (holdout) for exports, while the model's stayed near 6.8: consistent with hindsight revision of the IMF's 2023-24 figures and/or 2025-26 shipping disruptions (tariffs, Strait of Hormuz); not separable here.
- Trial log: 2 holdout variants (30 evaluated variants in total).
