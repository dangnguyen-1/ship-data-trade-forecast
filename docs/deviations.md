
## 2026-12-03: Addition before any model was trained: robustness check R9 (reliable reporters only)
- Finding: the IMTS API flags every value identically (DERIVATION_TYPE "M", OVERLAP "OL", no STATUS), for large reporters and for economies that do not publish timely monthly trade (e.g. Somalia, whose series is complete through 2026-07). All 328 country-flow series end in 2026-07. So IMTS values include IMF estimates for some countries, and the API does not identify them.
- Main sample unchanged (D5). Added R9: rerun the main results (Q1 tables) on countries that subscribe to the IMF's Special Data Dissemination Standard (SDDS or SDDS Plus), which commit to publishing monthly merchandise trade data; the subscriber list is taken from the IMF's Dissemination Standards Bulletin Board and saved in data/manual/sdds_subscribers.csv before any test-period result is evaluated.
- Limitation stated in the report: targets for non-reporting economies may be IMF estimates; the publication lag assumed in D3 (m - 3) cannot be verified per country from the API.
- Taiwan is not a reporting economy in IMTS and is excluded; 15 territories without separate IMTS data are excluded.
