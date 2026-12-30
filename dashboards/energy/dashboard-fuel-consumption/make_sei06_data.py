"""Cut the data for dashboard-fuel-consumption from the latest SEI06 snapshot.

    python3 -I data/energy/dashboard-fuel-consumption/make_sei06_data.py

Source: SEI06 Fuel Consumption (ktoe), SEAI's final energy consumption by sector and the
full 44-fuel detail, hosted on CSO PxStat, CC BY 4.0 (data.gov.ie record
sei06-fuel-consumption-ktoe). Whole ktoe, converted here to GWh (1 ktoe = 11.63 GWh).

fuel_use.csv  (year, sector, sub, fuel, gwh)  all final energy consumption, 1990+:
  sector  Industry, Transport, Homes, Commercial services, Public services, Agriculture, Fisheries
          (the same names as dashboard-energy-use-ireland)
  sub     "" for the sector's own row; industry's 14 sub-sectors, transport's 10 modes (4 road vehicle types, unspecified road
          fuel, fuel tourism, rail, domestic and international aviation, navigation), the 6 commercial
          and 4 public services activities (from 2009; earlier years are "Not split before 2009");
          Homes, Agriculture and Fisheries have only their sector row
  fuel    the most detailed fuels SEI06 has (no "Sum of ..." rows), e.g. biodiesel and bioethanol
          rather than liquid biofuel, solar thermal and solar PV rather than solar; plus "All fuels",
          SEI06's own total for the row
Only the most detailed fuels are written, so no fuel is counted twice. Sectors and sub-sectors are
both written as published (sub-sector figures are rounded up, so they add to a little more than their
sector); a page sums either sector rows or sub-sector rows, never both. All-zero rows are dropped.

Checks (printed, and asserted within a rounding tolerance):
  fuels    every "Sum of ..." fuel against its parts, and "Sum of all fuel products" against the
           fuel groups, for every sector row
  sectors  every sum row against its parts, and final energy consumption against the sectors,
           for every fuel
Quirks found and handled (see the page's Notes):
  - Geothermal (0509) repeats Ambient Heat (0509A) in every row; it is left out, and renewables add
    up without it.
  - Renewable Waste (050302) is not part of Biomass (0503), though its code suggests so; both are
    parts of renewables.
  - Fisheries (02001) is not part of Agricultural (020), and navigation (017402) is not part of
    fuel tourism (0174), though their codes suggest so.
  - Commercial and public services activities are 0 before 2009 (one stray biomass figure under
    other services excepted), so those years keep the sector's own figure as "Not split before 2009".
"""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the topic folder, data/energy (this script lives in its dashboard folder)
OUT = HERE / "dashboard-fuel-consumption"
GWH = 11.63
TOL = 15  # ktoe: whole-ktoe rounding over many parts (largest gap seen is printed)


def latest(folder, pattern):
    f = sorted((HERE / folder).glob(pattern))[-1]
    print(f"[{folder}] using {f.relative_to(HERE)}")
    return f


v = defaultdict(float)
src = latest("cso-SEI06", "20??-??-??.csv")
with open(src, encoding="utf-8-sig") as fh:
    for r in csv.DictReader(fh):
        if r["VALUE"] != "":
            v[(r["C02405V02899"], int(r["TLIST(A1)"]), r["C02404V02898"])] = float(r["VALUE"])
years = sorted({y for _, y, _ in v})
sectors_all = sorted({s for s, _, _ in v})

# ---- fuels: leaf name -> code; groups match dashboard-energy-use-ireland.
FUELS = {
    "Diesel and gasoil": "0308", "Petrol": "0303", "Kerosene": "0304", "Jet kerosene": "0305",
    "LPG": "0307", "Fuel oil": "0306", "Petroleum coke": "0309", "Naphtha": "0310",
    "Crude oil": "0301", "Refinery feedstock": "030101", "Refinery gas": "0302", "Bitumen": "0312",
    "White spirit": "0313", "Lubricants": "0314",
    "Natural gas": "04",
    "Electricity": "06",
    "Biomass": "0503", "Renewable waste": "050302", "Biodiesel": "050601", "Bioethanol": "050602",
    "Heat pumps (ambient heat)": "0509A", "Solar thermal": "050802", "Solar PV": "050801",
    "Biogas": "0505", "Landfill gas": "0504", "Hydro": "0501", "Wind": "0502",
    "Bituminous coal": "0101", "Anthracite and ovoids": "0102", "Coke": "0103", "Lignite": "0104",
    "Milled peat": "0201", "Sod peat": "0202", "Peat briquettes": "0203",
    "Non-renewable waste": "10", "Heat": "07",
}
FUEL_SUMS = {  # parent -> parts (leaf or sum codes)
    "01": ["0101", "0102", "0103", "0104"],
    "02": ["0201", "0202", "0203"],
    "03": ["0301", "030101", "0302", "0303", "0304", "0305", "0306", "0307", "0308", "0309", "0310",
           "0312", "0313", "0314"],
    "0506": ["050601", "050602"],
    "0508": ["050801", "050802"],
    "05": ["0501", "0502", "0503", "050302", "0504", "0505", "0506", "0508", "0509A"],
    "-": ["01", "02", "03", "04", "05", "10", "06", "07"],
}
LEAF_FUELS = set(FUELS.values())
assert LEAF_FUELS | set(FUEL_SUMS) | {"0509"} == {f for _, _, f in v}, "unexpected fuel codes"

# ---- sectors: (sector, sub) -> code, leaves only.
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
        "International aviation": "017302", "Domestic aviation": "017301", "Navigation": "017402"}),
    "Homes": ("018", {"Homes": "018"}),
    "Commercial services": ("01901", {
        "Information and communication": "0190104", "Wholesale, retail, and vehicle repair": "0190101",
        "Accommodation and food services": "0190103", "Financial, insurance and real estate": "0190105",
        "Transportation and storage": "0190102", "Other services sectors": "0190106"}),
    "Public services": ("01902", {
        "Education": "0190203", "Health, residential care and social work": "0190204",
        "Public administration": "0190202", "Water supply, sewerage, and waste management": "0190201"}),
    "Agriculture": ("020", {"Agriculture": "020"}),
    "Fisheries": ("02001", {"Fisheries": "02001"}),
}
SECTOR_SUMS = {
    "014": ["016", "017", "018", "019", "020", "02001"],
    "016": [f"016{i:02d}" for i in range(1, 15)],
    "017": ["0171", "0172", "0173", "0174", "017402", "0175"],
    "0171": ["017101", "017102", "017103", "017104"],
    "0173": ["017301", "017302"],
    "019": ["01901", "01902"],
    "01901": [f"01901{i:02d}" for i in range(1, 7)],
    "01902": [f"01902{i:02d}" for i in range(1, 5)],
}


def val(s, y, f):
    return v[(s, y, f)]


# ---- check both nestings.
report = []
for p, parts in FUEL_SUMS.items():
    worst = max(((abs(val(s, y, p) - sum(val(s, y, c) for c in parts)), s, y) for s in sectors_all for y in years))
    report.append(("fuel", p, worst))
geo = sum(1 for s in sectors_all for y in years if val(s, y, "0509") != val(s, y, "0509A"))
for p, parts in SECTOR_SUMS.items():
    yrs = years if p not in ("01901", "01902") else [y for y in years if y >= 2009]
    worst = max(((abs(val(p, y, f) - sum(val(c, y, f) for c in parts)), f, y) for f in LEAF_FUELS | set(FUEL_SUMS) for y in yrs))
    report.append(("sector", p, worst))
for kind, p, (gap, a, y) in report:
    print(f"  check {kind:6} {p:6} largest gap {gap:g} ktoe ({a}, {y})")
    assert gap <= TOL, (kind, p, gap, a, y)
print(f"  Geothermal differs from Ambient Heat in {geo} rows (left out)")
assert geo == 0

# ---- write the rows. Sub-sector figures are rounded up in SEI06 (many small values are 1 ktoe), so the
# sub-sectors of a sector add up to a little more than its published figure for many fuels (industry's
# biodiesel: 24 ktoe over its sub-sectors, 13 ktoe published, in 2025). So both levels are written, each
# as published: sector rows (sub "") for the sector views, sub-sector rows for the sub-sector views, and
# an "All fuels" row for each, SEI06's own total, so totals and shares match the published figures.
TOTAL = "All fuels"
rows = []
first_split = {}


def emit(y, sector, sub, code_vals, total):
    for f, x in code_vals.items():
        if abs(x) > 1e-9:
            rows.append(dict(year=y, sector=sector, sub=sub, fuel=f, gwh=round(x * GWH, 1)))
    if abs(total) > 1e-9:
        rows.append(dict(year=y, sector=sector, sub=sub, fuel=TOTAL, gwh=round(total * GWH, 1)))


worst_leaf = (0, None)
for y in years:
    for sector, (scode, subs) in SECTORS.items():
        s_tot = val(scode, y, "-")
        emit(y, sector, "", {f: val(scode, y, fc) for f, fc in FUELS.items()}, s_tot)
        gap = sum(val(scode, y, fc) for fc in FUELS.values()) - s_tot
        if abs(gap) > abs(worst_leaf[0]):
            worst_leaf = (gap, (sector, y))
        if len(subs) == 1:
            continue
        sub_tot = sum(val(c, y, "-") for c in subs.values())
        split = abs(s_tot - sub_tot) <= TOL
        if not split:
            # Services activities before SEAI's 2009 split: the sector's own fuels, less any stray activity figure.
            assert y < 2009 and sub_tot < 0.05 * s_tot, (sector, y, s_tot, sub_tot)
        elif sector in ("Commercial services", "Public services"):
            first_split.setdefault(sector, y)
        for sub, c in subs.items():
            emit(y, sector, sub, {f: val(c, y, fc) for f, fc in FUELS.items()}, val(c, y, "-"))
        if not split:
            emit(y, sector, "Not split before 2009",
                 {f: val(scode, y, fc) - sum(val(c, y, fc) for c in subs.values()) for f, fc in FUELS.items()},
                 s_tot - sub_tot)
print(f"  services activities from {first_split}")
print(f"  sector rows: detailed fuels minus SEI06's total, largest gap {worst_leaf[0]:g} ktoe {worst_leaf[1]}")
used = {r["fuel"] for r in rows if r["fuel"] != TOTAL}
print("  fuels never used in final consumption (dropped):", ", ".join(f for f in FUELS if f not in used))

OUT.mkdir(exist_ok=True)
with open(OUT / "fuel_use.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["year", "sector", "sub", "fuel", "gwh"])
    w.writeheader()
    w.writerows(rows)

last = years[-1]
tot = defaultdict(float)
for r in rows:
    if r["year"] == last and r["sub"] == "" and r["fuel"] == TOTAL:
        tot[r["sector"]] += r["gwh"]
print(f"wrote fuel_use.csv ({len(rows)} rows, {years[0]}-{last}, {(OUT / 'fuel_use.csv').stat().st_size:,} bytes)")
print(f"  {last} final energy {sum(tot.values()) / 1000:.2f} TWh (SEI06 014: {val('014', last, '-') * GWH / 1000:.2f} TWh = {val('014', last, '-'):g} ktoe)")
for s, x in sorted(tot.items(), key=lambda t: -t[1]):
    print(f"    {s:20} {x / 1000:7.2f} TWh  ({x / GWH:,.0f} ktoe)")
