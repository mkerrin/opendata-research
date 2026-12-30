"""Cut the data for dashboard-energy-use-ireland from the latest SEI01 snapshot.

    python3 -I data/energy/dashboard-energy-use-ireland/make_energy_use_data.py

Source: SEI01 Energy Balance, SEAI's national energy balance hosted on CSO PxStat,
CC BY 4.0 (data.gov.ie record sei01-energy-balance). Whole ktoe, converted here to
GWh (1 ktoe = 11.63 GWh).

energy_use.csv  (year, sector, sub, fuel, gwh)  all final energy consumption, 1990+:
  sector  Industry, Transport, Homes, Commercial services, Public services, Agriculture, Fisheries
  sub     industry's 14 sub-sectors, transport's 10 modes, the 6 commercial and 4 public services
          activities (from 2009; earlier years are "Not split before 2009"); Homes, Agriculture
          and Fisheries have one sub each, named after the sector
  fuel    the detailed fuels below; the page groups them into Oil, Natural gas, Electricity,
          Renewables, Coal & peat, and Waste & heat
Zero rows are dropped. Every sub is checked to add up to its SEI01 flow over all fuels,
every sector to its flow, and the sectors to total final energy consumption (015).

Replaces make_industry_dashboard_data.py and make_nonindustry_dashboard_data.py, whose two
dashboards were merged into this one on 2026-12-19.
"""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the topic folder, data/energy (this script lives in its dashboard folder)
OUT = HERE / "dashboard-energy-use-ireland"
GWH = 11.63
TOL = 4  # ktoe: whole-ktoe rounding


def latest(folder, pattern):
    f = sorted((HERE / folder).glob(pattern))[-1]
    print(f"[{folder}] using {f.relative_to(HERE)}")
    return f


v = defaultdict(float)
with open(latest("cso-SEI01", "20??-??-??.csv"), encoding="utf-8-sig") as fh:
    for r in csv.DictReader(fh):
        if r["VALUE"] != "":
            v[(r["C02405V02899"], int(r["TLIST(A1)"]), r["C02404V02898"])] = float(r["VALUE"])
years = sorted({y for _, y, _ in v})


def val(flow, y, fuels="-"):
    fuels = [fuels] if isinstance(fuels, str) else fuels
    return sum(v[(flow, y, f)] for f in fuels)


# Detailed fuels: name -> function(flow, year) -> ktoe. They add up to the flow's total (checked).
OIL_NAMED = ["0308", "0303", "0304", "0305", "0307", "0306"]
REN_NAMED = ["0503", "050302", "0506", "0509", "0505", "0508"]
FUELS = {
    "Diesel and gasoil": lambda c, y: val(c, y, "0308"),
    "Petrol": lambda c, y: val(c, y, "0303"),
    "Kerosene": lambda c, y: val(c, y, "0304"),
    "Jet kerosene": lambda c, y: val(c, y, "0305"),
    "LPG": lambda c, y: val(c, y, "0307"),
    "Fuel oil": lambda c, y: val(c, y, "0306"),
    "Other oil products": lambda c, y: val(c, y, "03") - val(c, y, OIL_NAMED),
    "Natural gas": lambda c, y: val(c, y, "04"),
    "Electricity": lambda c, y: val(c, y, "06"),
    "Biomass": lambda c, y: val(c, y, "0503"),
    "Renewable waste": lambda c, y: val(c, y, "050302"),
    "Liquid biofuels": lambda c, y: val(c, y, "0506"),
    "Heat pumps (ambient heat)": lambda c, y: val(c, y, "0509"),
    "Biogas and solar thermal": lambda c, y: val(c, y, ["0505", "0508"]),
    "Other renewables": lambda c, y: val(c, y, "05") - val(c, y, REN_NAMED),
    "Coal": lambda c, y: val(c, y, "01"),
    "Peat": lambda c, y: val(c, y, "02"),
    "Non-renewable waste": lambda c, y: val(c, y, "10"),
    "Heat": lambda c, y: val(c, y, "07"),
}

SECTORS = {
    "Industry": ("016", {
        "Food & beverages": "01602", "Basic & fabricated metals": "01609", "Non-metallic minerals": "01608",
        "Chemicals & man-made fibres": "01606", "Electrical & optical equipment": "01611", "Wood products": "01604",
        "Construction": "01614", "Other manufacturing": "01613", "Rubber & plastics": "01607",
        "Machinery & equipment": "01610", "Paper & printing": "01605", "Mining & quarrying": "01601",
        "Textiles": "01603", "Transport equipment": "01612"}),
    "Transport": ("017", {
        "Private cars": "017102", "Road freight": "017101", "Vans (light goods vehicles)": "017104",
        "Buses and coaches": "017103", "Unspecified road fuel": "0175", "Fuel tourism": "0174", "Rail": "0172",
        "International aviation": "017302", "Domestic aviation": "017301", "Navigation": "017401"}),
    "Homes": ("018", {"Homes": "018"}),
    "Commercial services": ("01901", {
        "Information and communication": "0190104", "Wholesale, retail, and vehicle repair": "0190101",
        "Accommodation and food services": "0190103", "Financial, insurance and real estate": "0190105",
        "Transportation and storage": "0190102", "Other services sectors": "0190106"}),
    "Public services": ("01902", {
        "Education": "0190203", "Health, residential care and social work": "0190204",
        "Public administration": "0190202", "Water supply, sewerage, and waste management": "0190201"}),
    # SEI01's nesting misleads: Fisheries (02001) is not part of Agricultural (020); both are part of 015.
    "Agriculture": ("020", {"Agriculture": "020"}),
    "Fisheries": ("02001", {"Fisheries": "02001"}),
}

rows, worst = [], 0.0
for y in years:
    tot_sectors = 0.0
    for sector, (sflow, subs) in SECTORS.items():
        s_total = val(sflow, y)
        assert abs(sum(fn(sflow, y) for fn in FUELS.values()) - s_total) <= TOL, (sector, y)
        sub_sum = 0.0
        parts = dict(subs)
        for sub, c in subs.items():
            fuels = {f: fn(c, y) for f, fn in FUELS.items()}
            gap = abs(sum(fuels.values()) - val(c, y))
            assert gap <= TOL, (sub, y, gap)
            worst = max(worst, gap)
            sub_sum += val(c, y)
            for f, x in fuels.items():
                if abs(x) > 1e-9:
                    rows.append(dict(year=y, sector=sector, sub=sub, fuel=f, gwh=round(x * GWH, 1)))
        rest = s_total - sub_sum
        if abs(rest) > TOL:
            # Services activities are 0 before SEAI's split (2009): keep the sector's own fuels as one sub.
            assert sub_sum == 0, (sector, y, rest)
            for f, fn in FUELS.items():
                x = fn(sflow, y)
                if abs(x) > 1e-9:
                    rows.append(dict(year=y, sector=sector, sub="Not split before 2009", fuel=f, gwh=round(x * GWH, 1)))
        tot_sectors += s_total
    assert abs(tot_sectors - val("015", y)) <= TOL, (y, tot_sectors, val("015", y))

OUT.mkdir(exist_ok=True)
with open(OUT / "energy_use.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["year", "sector", "sub", "fuel", "gwh"])
    w.writeheader()
    w.writerows(rows)
last = years[-1]
total = sum(r["gwh"] for r in rows if r["year"] == last)
print(f"wrote energy_use.csv ({len(rows)} rows, {years[0]}-{last}); {last} total {total / 1000:.1f} TWh "
      f"(SEI01 015: {val('015', last) * GWH / 1000:.1f}); largest fuel-sum gap {worst:g} ktoe")
