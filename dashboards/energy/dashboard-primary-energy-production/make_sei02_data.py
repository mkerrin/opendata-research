"""Cut the data for dashboard-primary-energy-production from the latest SEI02 snapshot.

    python3 -I data/energy/dashboard-primary-energy-production/make_sei02_data.py

Source: SEI02 Primary Energy Production, SEAI's figures hosted on CSO PxStat,
CC BY 4.0 (data.gov.ie record sei02-primary-energy-production). Whole ktoe,
converted here to GWh (1 ktoe = 11.63 GWh).

production_by_fuel.csv  (year, fuel, group, gwh)  indigenous primary energy production, 1990+:
  fuel   Coal, Peat, Natural gas, the 8 renewables (Wind, Biomass, Solar, Geothermal, Hydro,
         Liquid biofuel, Biogas, Landfill gas) and Non-renewable waste
  group  Renewables, Natural gas, Coal & peat, Non-renewable waste
Zero rows are dropped. The renewables are checked to add up to SEI02's renewables total (05),
and the fuels to its total indigenous production (08), within whole-ktoe rounding.
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the topic folder, data/energy (this script lives in its dashboard folder)
OUT = HERE / "dashboard-primary-energy-production"
GWH = 11.63
TOL = 4  # ktoe: whole-ktoe rounding (2007 parts fall 3 ktoe short of the total)

FUELS = [  # (code, name, group)
    ("0502", "Wind", "Renewables"),
    ("0503", "Biomass", "Renewables"),
    ("0508", "Solar", "Renewables"),
    ("0509", "Geothermal", "Renewables"),
    ("0501", "Hydro", "Renewables"),
    ("0506", "Liquid biofuel", "Renewables"),
    ("0505", "Biogas", "Renewables"),
    ("0504", "Landfill gas", "Renewables"),
    ("04", "Natural gas", "Natural gas"),
    ("02", "Peat", "Coal & peat"),
    ("01", "Coal", "Coal & peat"),
    ("10", "Non-renewable waste", "Non-renewable waste"),
]


def latest(folder, pattern):
    f = sorted((HERE / folder).glob(pattern))[-1]
    print(f"[{folder}] using {f.relative_to(HERE)}")
    return f


v = {}
with open(latest("cso-SEI02", "20??-??-??.csv"), encoding="utf-8-sig") as fh:
    for r in csv.DictReader(fh):
        if r["VALUE"] != "":
            v[(r["C02404V02898"], int(r["TLIST(A1)"]))] = float(r["VALUE"])
years = sorted({y for _, y in v})

rows, worst = [], 0.0
for y in years:
    ren = sum(v.get((c, y), 0) for c, _, g in FUELS if g == "Renewables")
    gap_r = abs(ren - v[("05", y)])
    assert gap_r <= TOL, ("renewables", y, ren, v[("05", y)])
    tot = sum(v.get((c, y), 0) for c, _, _ in FUELS)
    gap_t = abs(tot - v[("08", y)])
    assert gap_t <= TOL, ("total", y, tot, v[("08", y)])
    worst = max(worst, gap_r, gap_t)
    for c, name, g in FUELS:
        x = v.get((c, y), 0)
        if x:
            rows.append(dict(year=y, fuel=name, group=g, gwh=round(x * GWH, 1)))

OUT.mkdir(exist_ok=True)
with open(OUT / "production_by_fuel.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["year", "fuel", "group", "gwh"])
    w.writeheader()
    w.writerows(rows)
last = years[-1]
t = sum(r["gwh"] for r in rows if r["year"] == last) / 1000
r_ = sum(r["gwh"] for r in rows if r["year"] == last and r["group"] == "Renewables") / 1000
print(f"wrote production_by_fuel.csv ({len(rows)} rows, {years[0]}-{last}); {last} total {t:.2f} TWh "
      f"(SEI02 08: {v[('08', last)] * GWH / 1000:.2f}), renewables {r_:.2f} TWh ({r_ / t * 100:.1f}%); "
      f"largest sum gap {worst:g} ktoe")
