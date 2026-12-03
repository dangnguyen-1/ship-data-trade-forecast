
## 2026-12-03: Addition before any model was trained: robustness check R9 (reliable reporters only)
- Finding: the IMTS API flags every value identically (DERIVATION_TYPE "M", OVERLAP "OL", no STATUS), for large reporters and for economies that do not publish timely monthly trade (e.g. Somalia, whose series is complete through 2026-07). All 328 country-flow series end in 2026-07. So IMTS values include IMF estimates for some countries, and the API does not identify them.
- Main sample unchanged (D5). Added R9: rerun the main results (Q1 tables) on countries that subscribe to the IMF's Special Data Dissemination Standard (SDDS or SDDS Plus), which commit to publishing monthly merchandise trade data; the subscriber list is taken from the IMF's Dissemination Standards Bulletin Board and saved in data/manual/sdds_subscribers.csv before any test-period result is evaluated.
- Limitation stated in the report: targets for non-reporting economies may be IMF estimates; the publication lag assumed in D3 (m - 3) cannot be verified per country from the API.
- Taiwan is not a reporting economy in IMTS and is excluded; 15 territories without separate IMTS data are excluded.

## 2026-12-03: Operational definitions for two Q3 flags (Appendix C), set before any flag was assigned and before any test-period evaluation
- Transshipment hub: a public source (UNCTAD, the port authority, or a port-industry publication) states that at least half of the container traffic of the country's main container port(s) is transshipment. Evaluated for the 12 candidates listed in Appendix C; the source, port and share are recorded for each. Candidates without such a source are not flagged.
- Pipeline energy exporter: computed condition fuel >= 25% of merchandise exports (WDI, 2019), plus a public energy source (IEA, US EIA country analysis, or the pipeline operator) documenting cross-border pipeline exports of crude oil or natural gas in 2019; the pipeline and source are recorded. Pipelines that only carry exports to the country's own port for shipment do not count.
- Air-freight-heavy exporter: the computed rule (high-tech >= 30% of manufactured exports) plus documented major exporters of pharmaceuticals or gold by value; each addition and its source is recorded.

## 2026-12-03: Threshold for the pharmaceutical / gold part of the air-freight flag, set before any value was seen
- "Major exporter of pharmaceuticals or gold by value" (Appendix C) = pharmaceutical products (HS 30) or non-monetary gold (HS 7108) at least 25% of total merchandise exports in 2019 (nearest year 2017-2021 if 2019 is missing, recorded), from UN Comtrade (reported exports). Applied to every sample country; matches the 25% threshold used in the pipeline rule.
