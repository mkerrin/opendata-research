"""Data files for the emissions by industry report (dashboard-emissions-by-industry/).

    python3 -I data/carbon-emissions/dashboard-emissions-by-industry/make_emissions_by_industry_data.py

Source: the latest snapshot of EAA17, Greenhouse Gas Emissions by NACE Rev. 2 sector (CSO Air Emissions
Accounts, on CSO PxStat). Licence: CC BY 4.0, credit the CSO.

Units: kilotonnes of CO2 equivalent (kt CO2e), as published ("Thousand Tonnes"). The table also gives methane
and nitrous oxide in tonnes of gas; those two statistics are not used.

Writes, next to the page:

  emissions_by_industry.csv  year, code, co2, ch4, n2o, fgas, biomass: one row per year and category.
                             fgas is HFC + PFC + (SF6 and NF3), added here. biomass is CO2 from burning
                             biomass, which the CSO leaves out of the greenhouse gas total.
  industries.csv             code, name, label, group: the published category name, a short label and the
                             page's grouping, both chosen here.

Left out: the three published totals (the page adds the categories up, after the checks below show they
match) and three categories that are zero in every year (68a, 97-98 and 99).
"""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "dashboard-emissions-by-industry"
CO2, BIO, HFC, CH4, N2O, PFC, SF6, GHG = (f"EAA17C{n:02d}" for n in (1, 2, 3, 5, 7, 8, 9, 10))
HOUSE, NACE, ALL = "A500", "A100", "A600"
ZERO = {"68a", "9798", "99"}
CATS = {
    "agri": {"01": "Farming", "02": "Forestry", "03": "Fishing"},
    "air": {"51": "Air transport"},
    "home": {"A300": "Household transport", "A200": "Household heating", "A400": "Other household"},
    "manu": {"0509": "Mining and quarrying", "1012": "Food and drink", "1315": "Textiles and clothing",
             "16": "Wood products", "17": "Paper", "18": "Printing", "19": "Oil refining", "20": "Chemicals",
             "21": "Pharmaceuticals", "22": "Rubber and plastics", "23": "Cement, glass, ceramics",
             "24": "Basic metals", "25": "Metal products", "26": "Computers, electronics",
             "27": "Electrical equipment", "28": "Machinery", "29": "Motor vehicles",
             "30": "Other transport equip.", "3132": "Furniture and other", "33": "Machinery repair"},
    "power": {"35": "Electricity and gas"},
    "trans": {"49": "Land transport", "50": "Water transport", "52": "Warehousing, support",
              "53": "Post and couriers"},
    "other": {"36": "Water supply", "3739": "Waste and sewerage", "4143": "Construction", "45": "Motor trade",
              "46": "Wholesale", "47": "Retail", "5556": "Hotels and food service", "58": "Publishing",
              "5960": "Film, TV and radio", "61": "Telecoms", "6263": "IT services", "64": "Banking",
              "65": "Insurance", "66": "Financial support", "68": "Real estate", "6970": "Legal, accounting",
              "71": "Architects, engineers", "72": "Research", "73": "Advertising", "7475": "Other professional",
              "77": "Rental and leasing", "78": "Employment agencies", "79": "Travel agencies",
              "8082": "Security, office support", "84": "Public administration", "85": "Education",
              "86": "Healthcare", "8788": "Social care", "9092": "Arts and culture", "93": "Sport and leisure",
              "94": "Membership bodies", "95": "Computer, goods repair", "96": "Personal services"},
}
GROUP = {c: g for g, d in CATS.items() for c in d}
LABEL = {c: n for d in CATS.values() for c, n in d.items()}

snap = sorted((HERE / "cso-EAA17").glob("????-??-??.csv"))[-1]
print(f"read cso-EAA17/{snap.name}")
v, names = {}, {}
for r in csv.DictReader(open(snap, encoding="utf-8-sig")):
    s, c, y = r["STATISTIC"], r["C04273V05050"], int(r["Year"])
    names[c] = r["NACE Rev. 2 Sector"]
    if s in ("EAA17C04", "EAA17C06"):   # methane and nitrous oxide in tonnes of gas
        continue
    assert r["UNIT"] == "Thousand Tonnes", f"unexpected unit {r['UNIT']!r} for {s}"
    assert r["VALUE"], f"blank value: {s} {y} {c}"
    v[s, y, c] = float(r["VALUE"])

assert set(names) == set(GROUP) | ZERO | {HOUSE, NACE, ALL}, set(names) ^ (set(GROUP) | ZERO | {HOUSE, NACE, ALL})
years = sorted({y for _, y, _ in v})
assert years == list(range(years[0], years[-1] + 1)), "a year is missing"
assert all(x == 0 for (_, _, c), x in v.items() if c in ZERO), "a category taken as empty has emissions"
gap = defaultdict(float)
for y in years:
    home = [c for c in GROUP if GROUP[c] == "home"]
    ind = [c for c in GROUP if GROUP[c] != "home"]
    for s in (CO2, BIO, HFC, CH4, N2O, PFC, SF6, GHG):
        for name, cats, tot in (("households", home, HOUSE), ("industries", ind, NACE), ("everything", home + ind, ALL)):
            gap[name] = max(gap[name], abs(sum(v[s, y, c] for c in cats) - v[s, y, tot]))
    for c in GROUP:
        gap["gases"] = max(gap["gases"], abs(sum(v[s, y, c] for s in (CO2, CH4, N2O, HFC, PFC, SF6)) - v[GHG, y, c]))
for name, g in gap.items():
    assert g < 0.1, f"{name} miss the published total by {g:.3f} kt"
print(f"checked {len(years)} years: largest gaps to published totals, kt: "
      + ", ".join(f"{n} {g:.3f}" for n, g in gap.items()))

with open(OUT / "emissions_by_industry.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["year", "code", "co2", "ch4", "n2o", "fgas", "biomass"])
    for y in years:
        for c in GROUP:
            w.writerow([y, c, *(round(x, 3) for x in (v[CO2, y, c], v[CH4, y, c], v[N2O, y, c],
                        v[HFC, y, c] + v[PFC, y, c] + v[SF6, y, c], v[BIO, y, c]))])
with open(OUT / "industries.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["code", "name", "label", "group"])
    w.writerows([c, names[c], LABEL[c], GROUP[c]] for c in GROUP)
y = years[-1]
print(f"wrote {OUT.name}/emissions_by_industry.csv: {len(years) * len(GROUP)} rows, {years[0]}–{y}; industries.csv: {len(GROUP)} rows")
print(f"{y}: {v[GHG, y, ALL]:,.0f} kt in total, air transport {v[GHG, y, '51']:,.0f} kt")
