"""Data file for the emissions by sector report (dashboard-emissions-by-sector/).

    python3 -I data/carbon-emissions/dashboard-emissions-by-sector/make_emissions_by_sector_data.py

Source: the latest snapshot of BIIESGE01, Greenhouse Gas Emissions by Common Reporting Format
sector (Environmental Protection Agency, published on CSO PxStat). Licence: CC BY 4.0, credit the EPA.

Units: kilotonnes of CO2 equivalent (kt CO2e), as published ("'000 tonnes C02 equivalent").
No conversion here; the page divides by 1,000 to show million tonnes (Mt).

Writes, next to the page:

  emissions_by_sector.csv  year, sector, kt_co2e: one row per year and sector.
                           "Services" is Commercial Services + Public Services, added here.
                           "Land use" is Land use, Landuse Change, Forestry (LULUCF).
                           The published totals are not written: the page adds the sectors up,
                           after the checks below show they match.
"""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "dashboard-emissions-by-sector"
SECTORS = {
    "Agriculture": "Agriculture",
    "Transport": "Transport",
    "Energy": "Energy industries",
    "Industry": "Industry",
    "Residential": "Residential",
    "Commercial Services": "Services",
    "Public Services": "Services",
    "Waste": "Waste",
    "Land use, Landuse Change, Forestry (LULUCF)": "Land use",
}
EXCL, INCL = "All Sectors, excl LULUCF", "All Sectors, incl LULUCF"
ORDER = list(dict.fromkeys(SECTORS.values()))

snap = sorted((HERE / "cso-BIIESGE01").glob("????-??-??.csv"))[-1]
print(f"read cso-BIIESGE01/{snap.name}")
raw = defaultdict(dict)
for r in csv.DictReader(open(snap, encoding="utf-8-sig")):
    assert r["UNIT"] == "'000 tonnes C02 equivalent", f"unexpected unit {r['UNIT']!r}"
    s = r["Common Reporting Format Sector"]
    assert s in SECTORS or s in (EXCL, INCL), f"unknown sector {s!r}"
    assert r["VALUE"], f"blank value: {r['Year']} {s}"
    assert s not in raw[int(r["Year"])], f"duplicate row: {r['Year']} {s}"
    raw[int(r["Year"])][s] = float(r["VALUE"])

years = sorted(raw)
assert years == list(range(years[0], years[-1] + 1)), "a year is missing"
gap_excl = gap_incl = 0.0
rows = []
for y in years:
    v = raw[y]
    assert set(v) == set(SECTORS) | {EXCL, INCL}, f"{y}: sectors missing"
    out = defaultdict(float)
    for s, name in SECTORS.items():
        out[name] += v[s]
    excl = sum(x for n, x in out.items() if n != "Land use")
    gap_excl = max(gap_excl, abs(excl - v[EXCL]))
    gap_incl = max(gap_incl, abs(excl + out["Land use"] - v[INCL]))
    rows += [[y, n, round(out[n], 2)] for n in ORDER]
assert gap_excl < 0.1, f"sectors miss the published total by {gap_excl:.2f} kt"
assert gap_incl < 0.1, f"sectors and land use miss the published total by {gap_incl:.2f} kt"
print(f"checked {len(years)} years: largest gap to the published totals {gap_excl:.2f} kt "
      f"excluding land use, {gap_incl:.2f} kt including it")

with open(OUT / "emissions_by_sector.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["year", "sector", "kt_co2e"])
    w.writerows(rows)
last = raw[years[-1]]
print(f"wrote {OUT.name}/emissions_by_sector.csv: {len(rows)} rows, {years[0]}–{years[-1]}")
print(f"{years[-1]}: {last[EXCL]:,.0f} kt excluding land use, agriculture {last['Agriculture']:,.0f} kt "
      f"({last['Agriculture'] / last[EXCL]:.1%})")
