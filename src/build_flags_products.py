"""
Q3 air-freight flag, pharmaceutical / gold part (deviations log, 2026-12-03): pharmaceutical products (HS 30) or
non-monetary gold (HS 7108) >= 25% of total merchandise exports in 2019 (nearest year 2017-2021 otherwise), from
UN Comtrade's public preview API (no key needed).

Usage, from the repo root:
    python -m src.build_flags_products      # rerun after a rate limit; cached responses are reused

Requests ask for up to BATCH countries at once (the free API limits the number of calls). Raw responses are cached
in data/raw/supporting/comtrade/. Output: data/manual/country_flags_products.csv
"""

import hashlib
import json
import time

import pandas as pd
import requests

import config

REPORTERS = "https://comtradeapi.un.org/files/v1/app/reference/Reporters.json"
PREVIEW = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
DATA = "https://comtradeapi.un.org/data/v1/get/C/A/HS"   # with a free API key (comtradedeveloper.un.org)


def api_key():
    env = config.ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.strip().startswith("COMTRADE_API_KEY="):
                return line.split("=", 1)[1].strip() or None
    return None


KEY = api_key()
YEARS = [2019, 2018, 2020, 2017, 2021]   # 2019 first, then nearest
BATCH = 40
BATCH_WITH_KEY = 200
RAW = config.RAW_SUPPORTING / "comtrade"
THRESHOLD = 25.0


class RateLimited(Exception):
    pass


def get_json(url, params=None, name=None):
    path = RAW / name if name else None
    if path and path.exists():
        return json.loads(path.read_text())
    headers = {"Ocp-Apim-Subscription-Key": KEY} if (KEY and url == DATA) else {}
    for attempt in range(3):
        r = requests.get(url, params=params, headers=headers, timeout=180)
        if r.status_code == 200:
            if path:
                path.write_text(r.text)
            return r.json()
        if r.status_code in (403, 429):
            raise RateLimited(f"HTTP {r.status_code}")
        time.sleep(10 * (attempt + 1))
    raise SystemExit(f"Comtrade request failed (HTTP {r.status_code}): {r.url}")


def reporter_codes():
    js = get_json(REPORTERS, name="reporters.json")
    rows = js.get("results", js)
    out = {}
    for r in rows:   # only current, single-country entries (the list also holds expired and group codes)
        if r.get("reporterCodeIsoAlpha3") and not r.get("isGroup") and not r.get("entryExpiredDate"):
            out[r["reporterCodeIsoAlpha3"]] = r["reporterCode"]
    return out


def from_single_cache(code, year):
    """Responses cached by the earlier one-country-per-request version."""
    path = RAW / f"x_{code}_{year}.json"
    return json.loads(path.read_text()).get("data", []) if path.exists() else None


def fetch_batch(codes, year):
    key = hashlib.md5(",".join(map(str, sorted(codes))).encode()).hexdigest()[:10]
    js = get_json(DATA if KEY else PREVIEW, {"reporterCode": ",".join(map(str, codes)), "period": year, "cmdCode": "TOTAL,30,7108",
                            "flowCode": "X", "partnerCode": 0}, name=f"batch_{year}_{key}.json")
    time.sleep(2)
    return js.get("data", [])


def collect(records):
    out = {}
    for d in records:
        if d.get("partnerCode", 0) == 0 and d.get("flowCode", "X") == "X":
            c = out.setdefault(d["reporterCode"], {})
            c[str(d["cmdCode"])] = c.get(str(d["cmdCode"]), 0) + (d.get("primaryValue") or 0)
    return out


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    sample = pd.read_csv(config.TABLES / "country_sample.csv")
    countries = sorted(sample.loc[sample["included"], "ISO3"])
    codes = reporter_codes()
    code_to_iso = {codes[i]: i for i in countries if i in codes}
    found = {}   # reporter code -> (year, values)
    try:
        for year in YEARS:
            todo = [c for c in code_to_iso if c not in found]
            cached = {c: from_single_cache(c, year) for c in todo}
            for c, recs in cached.items():
                v = collect(recs or []).get(c, {})
                if v.get("TOTAL"):
                    found[c] = (year, v)
            todo = [c for c in todo if c not in found and cached[c] is None]
            size = BATCH_WITH_KEY if KEY else BATCH
            for i in range(0, len(todo), size):
                batch = todo[i:i + size]
                vals = collect(fetch_batch(batch, year))
                for c in batch:
                    if vals.get(c, {}).get("TOTAL"):
                        found[c] = (year, vals[c])
            print(f"  after {year}: {len(found)} of {len(code_to_iso)} countries have data")
    except RateLimited as e:
        print(f"\nComtrade rate limit reached ({e}). Progress is cached: run this script again later "
              f"(for example in an hour) and it continues where it stopped.")
        return

    rows = []
    for iso in countries:
        c = codes.get(iso)
        year, v = found.get(c, (None, {}))
        rows.append({"ISO3": iso, "year": year, "total_exports": v.get("TOTAL"),
                     "pharma_exports": v.get("30", 0) if v else None, "gold_exports": v.get("7108", 0) if v else None})
    t = pd.DataFrame(rows)
    t["pharma_pct"] = 100 * t["pharma_exports"] / t["total_exports"]
    t["gold_pct"] = 100 * t["gold_exports"] / t["total_exports"]
    t["airfreight_pharma_gold"] = ((t["pharma_pct"] >= THRESHOLD) | (t["gold_pct"] >= THRESHOLD)).where(
        t["total_exports"].notna())
    t.round(3).to_csv(config.MANUAL / "country_flags_products.csv", index=False)
    yes = t[t["airfreight_pharma_gold"] == True]
    print(f"\nSaved data/manual/country_flags_products.csv: {len(t)} countries, "
          f"{int(t['total_exports'].isna().sum())} without Comtrade data: {sorted(t.loc[t['total_exports'].isna(), 'ISO3'])}")
    print(f"Pharmaceuticals or gold >= {THRESHOLD:.0f}% of exports ({len(yes)}):")
    print(yes[["ISO3", "year", "pharma_pct", "gold_pct"]].round(1).to_string(index=False))
    print("Years other than 2019:", t.loc[t["year"].notna() & (t["year"] != 2019), ["ISO3", "year"]]
          .astype({"year": int}).values.tolist())


if __name__ == "__main__":
    main()
