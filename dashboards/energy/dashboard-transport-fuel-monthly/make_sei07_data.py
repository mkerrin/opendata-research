"""Cut the data for dashboard-transport-fuel-monthly from the latest SEI07 snapshot.

    python3 -I data/energy/dashboard-transport-fuel-monthly/make_sei07_data.py

Source: SEI07 Monthly Fuel Consumption for Transport, SEAI's figures hosted on CSO PxStat,
CC BY 4.0 (data.gov.ie record sei07-monthly-fuel-consumption-for-transport).

transport_fuel.csv  (month, fuel, gwh, ml, kt)  one row per month and fuel, 2016-01 onwards:
  month  YYYY-MM
  fuel   Diesel, Biodiesel, Petrol, Bioethanol, Jet kerosene (SEI07's "Gasoline" is shown as petrol)
  gwh    energy, converted from terajoules (1 GWh = 3.6 TJ)
  ml     volume, converted from kilolitres to million litres (1 ML = 1,000 kL)
  kt     greenhouse gas emissions, kt CO2 equivalent, as published

Checks: every month has all 5 fuels and all 3 statistics, with no blanks. It also checks whether
"Diesel - road transport" includes the biodiesel blended into it, or is the fossil part only, from the
energy per litre and the emissions per unit of energy (see the printout and the page's Notes).
"""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the topic folder, data/energy (this script lives in its dashboard folder)
OUT = HERE / "dashboard-transport-fuel-monthly"
FUELS = {  # SEI07 name -> name on the page, in stack order
    "Diesel - road transport": "Diesel",
    "Biodiesel - road transport": "Biodiesel",
    "Gasoline - road transport": "Petrol",
    "Bioethanol - road transport": "Bioethanol",
    "Jet kerosene - aviation transport": "Jet kerosene",
}
STATS = {"Energy": ("Terajoule", "gwh"), "Volume": ("Kilolitre", "ml"), "Greenhouse gas emissions": ("ktCO2eq", "kt")}


def latest(folder, pattern):
    f = sorted((HERE / folder).glob(pattern))[-1]
    print(f"[{folder}] using {f.relative_to(HERE)}")
    return f


raw = {}
with open(latest("cso-SEI07", "20??-??-??.csv"), encoding="utf-8-sig") as fh:
    for r in csv.DictReader(fh):
        stat, fuel, unit = r["Statistic Label"], r["Type of energy"], r["UNIT"]
        assert stat in STATS and STATS[stat][0] == unit, (stat, unit)
        assert fuel in FUELS, fuel
        assert r["VALUE"] != "", (stat, r["Month"], fuel)
        code = r["TLIST(M1)"]
        raw[(stat, f"{code[:4]}-{code[4:]}", FUELS[fuel])] = float(r["VALUE"])

months = sorted({m for _, m, _ in raw})
for m in months:
    for f in FUELS.values():
        for s in STATS:
            assert (s, m, f) in raw, (s, m, f)

rows = []
for m in months:
    for f in FUELS.values():
        rows.append(dict(month=m, fuel=f,
                         gwh=round(raw[("Energy", m, f)] / 3.6, 3),
                         ml=round(raw[("Volume", m, f)] / 1000, 4),
                         kt=round(raw[("Greenhouse gas emissions", m, f)], 3)))

OUT.mkdir(exist_ok=True)
with open(OUT / "transport_fuel.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["month", "fuel", "gwh", "ml", "kt"])
    w.writeheader()
    w.writerows(rows)
print(f"wrote transport_fuel.csv ({len(rows)} rows, {months[0]} to {months[-1]}, {len(months)} months)")

# --- Is the biodiesel blend inside "Diesel"? Energy per litre and emissions per TJ, by fuel.
print("\nBlend check: MJ per litre and t CO2eq per TJ (min-max over all months)")
for f in FUELS.values():
    mjl = [raw[("Energy", m, f)] / raw[("Volume", m, f)] * 1000 for m in months]
    tpj = [raw[("Greenhouse gas emissions", m, f)] / raw[("Energy", m, f)] * 1000 for m in months]
    print(f"  {f:13s} {min(mjl):6.2f}-{max(mjl):6.2f} MJ/L   {min(tpj):6.2f}-{max(tpj):6.2f} t/TJ")
share = lambda m, bio, fos: raw[("Energy", m, bio)] / (raw[("Energy", m, bio)] + raw[("Energy", m, fos)])
print(f"  biodiesel share of diesel+biodiesel energy: {share(months[0], 'Biodiesel', 'Diesel'):.1%} ({months[0]})"
      f" -> {share(months[-1], 'Biodiesel', 'Diesel'):.1%} ({months[-1]})")
print("  Diesel's energy per litre stays fixed (fossil diesel's) while the blend share grows several-fold, and its"
      " emissions per TJ stay at fossil diesel's ~74-75 t: a blended figure would fall with the blend. So Diesel"
      " is the fossil part only and biodiesel is extra: blend share = biodiesel / (diesel + biodiesel).")

# --- Headline figures as the page computes them.
last = months[-1]
y, mo = int(last[:4]), int(last[5:])
prev = f"{y - 1}-{mo:02d}"
tot = lambda ms, k="gwh": sum(r[k] for r in rows if r["month"] in ms)
ytd = [f"{y}-{i:02d}" for i in range(1, mo + 1)]
ytd0 = [f"{y - 1}-{i:02d}" for i in range(1, mo + 1)]
r12 = months[-12:]
r12p = months[-24:-12]
print(f"\nLatest month {last}: {tot([last]):,.0f} GWh ({tot([last]) / tot([prev]) - 1:+.1%} on {prev}),"
      f" {tot([last], 'kt'):,.0f} kt CO2eq ({tot([last], 'kt') / tot([prev], 'kt') - 1:+.1%})")
print(f"Year to date {ytd[0]} to {ytd[-1]}: {tot(ytd):,.0f} GWh ({tot(ytd) / tot(ytd0) - 1:+.1%} on {ytd0[0]} to {ytd0[-1]}),"
      f" {tot(ytd, 'kt'):,.0f} kt CO2eq ({tot(ytd, 'kt') / tot(ytd0, 'kt') - 1:+.1%})")
print(f"12 months to {last}: {tot(r12) / 1000:,.2f} TWh ({tot(r12) / tot(r12p) - 1:+.1%} on the 12 months before)")
for f in FUELS.values():
    a = sum(r["gwh"] for r in rows if r["month"] == last and r["fuel"] == f)
    b = sum(r["gwh"] for r in rows if r["month"] == prev and r["fuel"] == f)
    print(f"  {f:13s} {a:8,.0f} GWh  {a / b - 1:+.1%}")
print(f"Blend {last}: biodiesel {share(last, 'Biodiesel', 'Diesel'):.1%} of diesel+biodiesel,"
      f" bioethanol {share(last, 'Bioethanol', 'Petrol'):.1%} of petrol+bioethanol")
