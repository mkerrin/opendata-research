"""Cut the data for dashboard-net-energy-imports from the latest SEI03 and SEI05 snapshots.

    python3 -I data/energy/dashboard-net-energy-imports/make_sei03_data.py

Sources: SEAI statistics hosted on CSO PxStat, CC BY 4.0, credit SEAI.
  SEI03 Net Energy Imports (data.gov.ie record sei03-net-energy-imports)
  SEI05 Gross Energy Consumption (data.gov.ie record sei05-gross-energy-consumption)
Whole ktoe, converted here to GWh (1 ktoe = 11.63 GWh). Net imports = imports minus exports, so a
negative value is a net export (fuel oil from the Whitegate refinery, peat briquettes).

net_imports.csv  (year, level, group, fuel, gwh), 1990+:
  level  total   SEI03 "Net imports" (group and fuel blank)
         group   SEI03's own group totals: Oil, Natural gas, Electricity, Renewables, Coal
                 (Non-renewable waste is zero in every year and is dropped)
         fuel    the detailed fuels inside each group (Natural gas and Electricity have none)
  Zero rows are dropped. Groups are checked against the total, and fuels against their group,
  within whole-ktoe rounding.
primary_supply.csv  (year, gwh)  SEI05 "Primary energy supply including non energy".
"""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the topic folder, data/energy (this script lives in its dashboard folder)
OUT = HERE / "dashboard-net-energy-imports"
GWH = 11.63
TOL = 12  # ktoe: SEAI rounds each figure to whole ktoe, and the published group sums drift by up to ~10


def latest(folder):
    f = sorted((HERE / folder).glob("20??-??-??.csv"))[-1]
    print(f"[{folder}] using {f.relative_to(HERE)}")
    return f


v = defaultdict(float)
with open(latest("cso-SEI03"), encoding="utf-8-sig") as fh:
    for r in csv.DictReader(fh):
        if r["VALUE"] != "":
            v[(r["C02404V02898"], int(r["TLIST(A1)"]))] = float(r["VALUE"])
years = sorted({y for _, y in v})

# group name -> (SEI03 code, {fuel name: code})
GROUPS = {
    "Oil": ("03", {
        "Crude oil": "0301", "Refinery feedstock": "030101", "Refinery gas": "0302", "Petrol": "0303",
        "Kerosene": "0304", "Jet kerosene": "0305", "Fuel oil": "0306", "LPG": "0307",
        "Diesel and gasoil": "0308", "Petroleum coke": "0309"}),
    "Natural gas": ("04", {}),
    "Electricity": ("06", {}),
    "Renewables": ("05", {"Biomass": "0503", "Liquid biofuels": "0506"}),
    # SEI03 lists Briquettes (code 0203, peat briquettes) under coal products; its coal sum includes them.
    "Coal": ("01", {"Bituminous coal": "0101", "Anthracite and ovoids": "0102", "Lignite": "0104",
                    "Peat briquettes": "0203"}),
}
ALL_GROUPS = ["01", "03", "04", "05", "06", "10"]

rows, worst_total, worst_group = [], 0.0, 0.0
for y in years:
    t = v[("09", y)]
    gap = abs(sum(v[(c, y)] for c in ALL_GROUPS) - t)
    assert gap <= TOL, ("total", y, gap)
    worst_total = max(worst_total, gap)
    assert v[("10", y)] == 0, ("non-renewable waste is no longer zero", y)
    rows.append(dict(year=y, level="total", group="", fuel="", gwh=round(t * GWH, 1)))
    for g, (gc, fuels) in GROUPS.items():
        if v[(gc, y)]:
            rows.append(dict(year=y, level="group", group=g, fuel="", gwh=round(v[(gc, y)] * GWH, 1)))
        if fuels:
            gap = abs(sum(v[(c, y)] for c in fuels.values()) - v[(gc, y)])
            assert gap <= TOL, (g, y, gap)
            worst_group = max(worst_group, gap)
        for f, c in fuels.items():
            if v[(c, y)]:
                rows.append(dict(year=y, level="fuel", group=g, fuel=f, gwh=round(v[(c, y)] * GWH, 1)))

pes = {}
with open(latest("cso-SEI05"), encoding="utf-8-sig") as fh:
    for r in csv.DictReader(fh):
        if r["C02405V02899"] == "006" and r["VALUE"] != "":
            pes[int(r["TLIST(A1)"])] = float(r["VALUE"])
assert all(y in pes for y in years), "SEI05 does not cover every SEI03 year"

OUT.mkdir(exist_ok=True)
with open(OUT / "net_imports.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["year", "level", "group", "fuel", "gwh"])
    w.writeheader()
    w.writerows(rows)
with open(OUT / "primary_supply.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["year", "gwh"])
    for y in years:
        w.writerow([y, round(pes[y] * GWH, 1)])

last = years[-1]
neg = sum(1 for r in rows if r["gwh"] < 0)
print(f"wrote net_imports.csv ({len(rows)} rows, {neg} negative, {years[0]}-{last}) and primary_supply.csv")
print(f"largest gap: groups vs total {worst_total:g} ktoe, fuels vs group {worst_group:g} ktoe")
print(f"{last}: net imports {v[('09', last)]:g} ktoe = {v[('09', last)] * GWH / 1000:.2f} TWh; "
      f"primary energy supply {pes[last]:g} ktoe; share {v[('09', last)] / pes[last] * 100:.1f}%")
for g, (gc, _) in GROUPS.items():
    print(f"  {g}: {v[(gc, last)]:g} ktoe = {v[(gc, last)] * GWH / 1000:.2f} TWh")
