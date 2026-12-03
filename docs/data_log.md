# Data log

## Pilot, step 1: PortWatch (2026-12-03)
- Access: PortWatch's ArcGIS API (services9.arcgis.com/weJ1QsnbMYJlCHdG). The daily port service is now Daily_Ports_Data (Daily_Trade_Data no longer exists). Port metadata: PortWatch_ports_database (2,071 ports; includes ISO3, continent, vessel counts by type, each port's share of its country's maritime imports and exports).
- Daily fields: date, year, month, day, portid, portname, country, ISO3; portcalls, import and export (metric tons), each split into container, dry_bulk, general_cargo, roro and tanker, plus a non-tanker "cargo" subtotal and the total. Matches roadmap Appendix B.
- Pilot ports (Shanghai, Rotterdam, Santos, Yokohama, Los Angeles-Long Beach): 2,888 daily rows each, 2019-01-01 to 2026-11-27, no missing days.
- Port names must be matched with the country: "Santos" also matches General Santos, Philippines.
- Other services found on the server: Monthly_TradeNow (to check: possibly the IMF trade nowcasts, Q2), PortWatch_countries_database, Daily_Trade_Data_WLD.
