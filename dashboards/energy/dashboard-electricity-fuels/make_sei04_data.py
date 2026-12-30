"""Cut the data for dashboard-electricity-fuels from the latest SEI04 snapshot.

    python3 -I data/energy/dashboard-electricity-fuels/make_sei04_data.py

Source: SEI04 Fuels Used in Electricity Production, SEAI's figures hosted on CSO PxStat,
CC BY 4.0 (data.gov.ie record sei04-fuels-used-in-electricity-production). Whole ktoe,
converted here to GWh (1 ktoe = 11.63 GWh).

electricity_fuels.csv  (year, level, group, fuel, ktoe, gwh), 1990+:
  level  total  SEAI's "Sum of all fuel products" (fuel inputs plus net electricity imports)
         group  SEAI's own group totals: Natural gas, Renewables, Net imports, Oil, Coal, Peat,
                Non-renewable waste
         fuel   the detailed fuels in each group (a one-fuel group repeats its name's fuel)
Zero rows are dropped; negative values (net electricity exports in some years) are kept.
Each group's fuels are checked to add up to the group, and the groups to the total, within
whole-ktoe rounding.
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the topic folder, data/energy (this script lives in its dashboard folder)
OUT = HERE / "dashboard-electricity-fuels"
GWH = 11.63
TOL = 3  # ktoe: whole-ktoe rounding

# group code, group name, [(fuel code, fuel name), ...]
GROUPS = [
    ("04", "Natural gas", [("04", "Natural gas")]),
    ("05", "Renewables", [("0502", "Wind"), ("0503", "Biomass"), ("050801", "Solar PV"), ("0501", "Hydro"),
                          ("0504", "Landfill gas"), ("0505", "Biogas")]),
    ("0601", "Net imports", [("0601", "Net electricity imports")]),
    ("03", "Oil", [("0306", "Fuel oil"), ("0308", "Gasoil and diesel"), ("0302", "Refinery gas"), ("0307", "LPG")]),
    ("01", "Coal", [("0101", "Bituminous coal")]),
    ("02", "Peat", [("0201", "Milled peat"), ("0202", "Sod peat")]),
    ("10", "Non-renewable waste", [("10", "Non-renewable waste")]),
]

snap = sorted((HERE / "cso-SEI04").glob("20??-??-??.csv"))[-1]
print(f"[cso-SEI04] using {snap.relative_to(HERE)}")
v = {}
with open(snap, encoding="utf-8-sig") as fh:
    for r in csv.DictReader(fh):
        if r["VALUE"] != "":
            v[(r["C02404V02898"], int(r["TLIST(A1)"]))] = float(r["VALUE"])
years = sorted({y for _, y in v})

rows, problems = [], []


def add(y, level, group, fuel, k):
    if k:
        rows.append({"year": y, "level": level, "group": group, "fuel": fuel, "ktoe": f"{k:g}",
                     "gwh": f"{k * GWH:.1f}"})


for y in years:
    tot = v[("-", y)]
    add(y, "total", "", "", tot)
    gsum = 0
    for gc, gname, fuels in GROUPS:
        g = v.get((gc, y), 0)
        gsum += g
        add(y, "group", gname, "", g)
        fsum = 0
        for fc, fname in fuels:
            f = v.get((fc, y), 0)
            fsum += f
            add(y, "fuel", gname, fname, f)
        if abs(fsum - g) > TOL:
            problems.append(f"{y} {gname}: fuels {fsum} vs group {g}")
    if abs(gsum - tot) > TOL:
        problems.append(f"{y}: groups {gsum} vs total {tot}")

if problems:
    raise SystemExit("sums do not match:\n" + "\n".join(problems))

OUT.mkdir(exist_ok=True)
with open(OUT / "electricity_fuels.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=["year", "level", "group", "fuel", "ktoe", "gwh"])
    w.writeheader()
    w.writerows(rows)
print(f"wrote {OUT.relative_to(HERE)}/electricity_fuels.csv: {len(rows)} rows, {years[0]}-{years[-1]}")

y = years[-1]
t = v[("-", y)]
print(f"{y}: total {t:g} ktoe = {t * GWH / 1000:.2f} TWh")
for gc, gname, fuels in GROUPS:
    g = v.get((gc, y), 0)
    print(f"  {gname:20} {g:6g} ktoe {g * GWH / 1000:6.2f} TWh {g / t * 100:5.1f}%")
neg = [(fc, yy, k) for (fc, yy), k in v.items() if k < 0]
print(f"negative values: {len(neg)}", sorted(neg, key=lambda x: x[1]))
