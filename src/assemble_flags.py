"""
Assemble data/manual/country_flags.csv (D12, Appendix C) from:
  country_flags_computed.csv   commodity exporter, high-tech share, pipeline candidates, land-border trade (WDI, IMTS)
  country_flags_products.csv   pharmaceutical / gold export shares (UN Comtrade)
  sids_un.csv                  UN-OHRLLS list of small island developing states
  country_flags_manual.csv     documented decisions for transshipment hubs and pipeline exporters, with sources

Usage, from the repo root:
    python -m src.assemble_flags

A flag is 1 if its rule holds, 0 otherwise; a country without the data a rule needs gets 0, and the missing input
is listed in the column `missing_data`.
"""

import pandas as pd

import config

FLAGS = ["transshipment_hub", "airfreight_exporter", "pipeline_exporter", "sids", "land_border_trader",
         "commodity_exporter"]


def main():
    m = config.MANUAL
    comp = pd.read_csv(m / "country_flags_computed.csv").set_index("ISO3")
    prod = pd.read_csv(m / "country_flags_products.csv").set_index("ISO3")
    sids = set(pd.read_csv(m / "sids_un.csv")["ISO3"])
    man = pd.read_csv(m / "country_flags_manual.csv")
    hubs = set(man[(man["flag"] == "transshipment_hub") & (man["value"] == 1)]["ISO3"])
    pipes = set(man[(man["flag"] == "pipeline_exporter") & (man["value"] == 1)]["ISO3"])

    f = pd.DataFrame(index=comp.index)
    f["transshipment_hub"] = f.index.isin(hubs).astype(int)
    f["airfreight_exporter"] = ((comp["airfreight_hightech"] == True)
                                | (prod["airfreight_pharma_gold"].reindex(f.index) == True)).astype(int)
    f["pipeline_exporter"] = ((comp["pipeline_candidate"] == True) & f.index.isin(pipes)).astype(int)
    f["sids"] = f.index.isin(sids).astype(int)
    f["land_border_trader"] = (comp["land_border_trader"] == True).astype(int)
    f["commodity_exporter"] = (comp["commodity_exporter"] == True).astype(int)

    missing = []
    for iso in f.index:
        gaps = [name for name, ok in (("WDI export composition", pd.notna(comp.loc[iso, "commodity_pct"])),
                                      ("WDI high-tech share", pd.notna(comp.loc[iso, "hightech_pct"])),
                                      ("UN Comtrade", pd.notna(prod["total_exports"].get(iso))),
                                      ("IMTS bilateral", pd.notna(comp.loc[iso, "land_border_share"]))) if not ok]
        missing.append("; ".join(gaps))
    f["missing_data"] = missing

    unknown = sorted((pipes & set(comp.index)) - set(comp.index[comp["pipeline_candidate"] == True]))
    if unknown:
        print(f"Note: documented pipeline exporters that fail the fuel >= 25% condition (not flagged): {unknown}")
    f.reset_index().to_csv(m / "country_flags.csv", index=False)
    print(f"Saved data/manual/country_flags.csv: {len(f)} countries")
    for c in FLAGS:
        print(f"  {c:20s} {int(f[c].sum()):3d}  {sorted(f.index[f[c] == 1])}")
    print(f"Countries with any flag: {int((f[FLAGS].sum(axis=1) > 0).sum())}; with none: {int((f[FLAGS].sum(axis=1) == 0).sum())}")
    print(f"Countries with some missing input: {int((f['missing_data'] != '').sum())}")


if __name__ == "__main__":
    main()
