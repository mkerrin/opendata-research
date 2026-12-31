"""Data files for the sectors against the plan report (dashboard-sectors-against-plan/).

    python3 -I data/carbon-emissions/dashboard-sectors-against-plan/make_sectors_against_plan_data.py
    (needs pdftotext, from poppler-utils)

Sources (latest snapshot of each):
  BIIESGE01          greenhouse gas emissions by sector, Environmental Protection Agency via CSO PxStat. CC BY 4.0.
  necp-ireland-2024  Ireland's National Energy and Climate Plan 2021-2030, July 2024 (PDF): tables 40 and 41 (PDF pages
                     344 and 345), its projections by sector, and ../ec-necp-ireland-2024/targets.csv, its targets.
                     CC BY 4.0, the Irish public sector standard licence.
  sectoral-emissions-ceilings  ../gov-sectoral-emissions-ceilings/sector_targets.csv: the Government's limit on each sector's
                     emissions, built from two PDFs by ../make_sector_targets_table.py. CC BY 4.0, as above.

Units: kilotonnes of CO2 equivalent (kt CO2e), as both publish. Land use is left out: the plan's sector tables omit it.

Sectors: the seven of the by-sector dashboard. Services is commercial + public services; the plan's Industry is its
manufacturing combustion + industrial processes + F-gases, which BIIESGE01 counts together as Industry.

Writes, next to the page:

  actual.csv   year, sector, kt_co2e: 1990 to the latest year.
  plan.csv     year, sector, scenario, kt_co2e, as published: 2021 to 2030, 2035, 2040 and 2050. scenario "existing" is the
               plan's With Existing Measures (WEM), "extra" its With Additional Measures (WAM). 2021 and 2022 are the
               emissions known when it was written; projections start in 2023.
  limits.csv   sector, limit_for, match, limit_2021_2025, limit_2026_2030, cut_2030_pct, level_2030: each sector's limits in Mt
               CO2e over five years, the cut wanted by 2030 on 2018, in %, and the Government's own figure for 2030 in Mt
               CO2e, rounded and based on the 2018 emissions known in 2022. limit_for is the sector as the Government names it; match is
               "same" when it covers the same emissions as the sector here, else "part": electricity, industry and other are
               split differently, but together they cover what energy industries, industry and waste cover here.
  targets.csv  sector, id, target, target_year, basis, source, page, note: the listed targets that bear on each sector.
"""
import csv
import re
import subprocess
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "dashboard-sectors-against-plan"
ACTUAL = {"Agriculture": "Agriculture", "Transport": "Transport", "Energy": "Energy industries", "Industry": "Industry",
          "Residential": "Residential", "Commercial Services": "Services", "Public Services": "Services", "Waste": "Waste"}
LAND, EXCL = "Land use, Landuse Change, Forestry (LULUCF)", "All Sectors, excl LULUCF"
ORDER = list(dict.fromkeys(ACTUAL.values()))
# The rows of tables 40 and 41, in order, and the sector each belongs to.
PLAN = ["Energy industries", "Residential", "Industry", "Services", "Transport", "Industry", "Industry", "Agriculture", "Waste"]
YEARS = [*range(2021, 2031), 2035, 2040, 2050]
# Which targets go with which sector: by the list's own areas, plus two that name the public sector.
AREAS = {"Agriculture": ["Agriculture and land"], "Transport": ["Transport"], "Energy industries": ["Renewable energy"],
         "Industry": ["Industry"], "Residential": ["Buildings"], "Services": [], "Waste": []}
EXTRA = {"Services": ["public-sector", "public-efficiency", "district-heating-2030"], "Transport": ["res-transport"]}
DROP = {"Energy industries": ["res-heat", "res-transport", "res-transport-old", "res-all"]}


def write(name, header, data):
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(data)
    print(f"wrote {OUT.name}/{name}: {len(data)} rows")


# Actual emissions, checked against the published total.
snap = sorted((HERE / "cso-BIIESGE01").glob("????-??-??.csv"))[-1]
print(f"read cso-BIIESGE01/{snap.name}")
actual, total = defaultdict(float), {}
for r in csv.DictReader(open(snap, encoding="utf-8-sig")):
    s, y, v = r["Common Reporting Format Sector"], int(r["Year"]), float(r["VALUE"])
    assert r["UNIT"] == "'000 tonnes C02 equivalent", f"unexpected unit {r['UNIT']!r}"
    if s in ACTUAL:
        actual[y, ACTUAL[s]] += v
    elif s == EXCL:
        total[y] = v
    else:
        assert s in (LAND, "All Sectors, incl LULUCF"), f"unknown sector {s!r}"
years = sorted(total)
assert years == list(range(1990, years[-1] + 1)) and len(actual) == len(years) * len(ORDER), "a year or sector is missing"
gap = max(abs(sum(actual[y, s] for s in ORDER) - total[y]) for y in years)
assert gap < 0.1, f"sectors miss the published total by {gap:.2f} kt"

# The plan's projections.
snap = sorted((HERE / "ec-necp-ireland-2024").glob("????-??-??.pdf"))[-1]
print(f"read ec-necp-ireland-2024/{snap.name}")
pages = subprocess.run(["pdftotext", "-layout", str(snap), "-"], capture_output=True, check=True, text=True).stdout.split("\f")
NUM = r"\d+\.\d+"
rows = [[float(n) for n in re.findall(NUM, line)] for p in (344, 345) for line in pages[p - 1].splitlines()
        if len(re.findall(NUM, line)) == len(YEARS)]
assert "Table 40" in pages[343] and "Table 41" in pages[343] and len(rows) == 2 * len(PLAN), f"{len(rows)} rows found in tables 40 and 41"
scen = {"existing": rows[:len(PLAN)], "extra": rows[len(PLAN):]}
assert all(a[:2] == b[:2] for a, b in zip(*scen.values())), "the two tables should share 2021 and 2022"
# Check 1: the same figures are printed in tables 6 and 7 (page 75).
other = {round(float(n), 2) for n in re.findall(r"\d+(?:\.\d+)?", pages[74])}  # one is printed without decimals
missing = sorted({round(v, 2) for r in rows for v in r} - other)
assert not missing, f"not in tables 6 and 7: {missing}"
# Check 2: each year's sectors add up to a pair of figures from tables 4 and 5 (page 74), the emissions inside and outside
# the EU trading system.
parts = [float(n) for n in re.findall(NUM, pages[73])]
worst = 0.0
for name, table in scen.items():
    for i, y in enumerate(YEARS):
        s = sum(r[i] for r in table)
        off = min(abs(a + b - s) for a in parts for b in parts if a < 16000 < b)
        worst = max(worst, off)
        assert off < 1.5, f"{name} {y}: sectors add up to {s:.1f} kt, {off:.1f} kt from tables 4 and 5"
plan = defaultdict(float)
for name, table in scen.items():
    for sector, r in zip(PLAN, table):
        for y, v in zip(YEARS, r):
            plan[y, sector, name] += v
# Check 3: for 2022 the plan's sectors are the ones BIIESGE01 has, but for later revisions.
diff = {s: actual[2022, s] / plan[2022, s, "existing"] - 1 for s in ORDER}
assert all(abs(d) < 0.08 for d in diff.values()), f"sectors don't match for 2022: {diff}"

# Targets by sector.
listed = list(csv.DictReader(open(HERE / "ec-necp-ireland-2024" / "targets.csv", encoding="utf-8")))
ids = {r["id"] for r in listed}
assert all(i in ids for d in (EXTRA, DROP) for v in d.values() for i in v), "a target id has changed"
tg = [[s, r["id"], r["target"], r["target_year"], r["basis"], r["source"], r["page"], r["note"]] for s in ORDER for r in listed
      if (r["category"] in AREAS[s] or r["id"] in EXTRA.get(s, [])) and r["id"] not in DROP.get(s, [])]

# The Government's limits by sector.
LIMIT = {"Agriculture": ("Agriculture", "same"), "Transport": ("Transport", "same"), "Energy industries": ("Electricity", "part"),
         "Industry": ("Industry", "part"), "Residential": ("Residential buildings", "same"),
         "Services": ("Commercial buildings", "same"), "Waste": ("Other", "part")}
print("read gov-sectoral-emissions-ceilings/sector_targets.csv")
ceil = {r["sector"]: r for r in csv.DictReader(open(HERE / "gov-sectoral-emissions-ceilings" / "sector_targets.csv", encoding="utf-8"))}
assert {r for r, v in ceil.items() if v["limit_2021_2025"] and v["kind"] == "sector"} == {v[0] for v in LIMIT.values()}, "a limit has no sector here"
limits = [[s, *LIMIT[s], *(ceil[LIMIT[s][0]][k] for k in ("limit_2021_2025", "limit_2026_2030", "cut_2030_pct", "level_2030"))] for s in ORDER]
assert all(all(r) for r in limits), "a limit is blank"
# Matching sectors should have had about the same emissions in 2018 (the source rounds, and agriculture has been revised).
for s in ORDER:
    if LIMIT[s][1] == "same":
        off = actual[2018, s] / 1000 - float(ceil[LIMIT[s][0]]["level_2018"])
        assert abs(off) < (2 if s == "Agriculture" else 0.6), f"{s}: 2018 differs by {off:.2f} Mt"
part = [s for s in ORDER if LIMIT[s][1] == "part"]
off = sum(actual[2018, s] for s in part) / 1000 - sum(float(ceil[LIMIT[s][0]]["level_2018"]) for s in part)
assert abs(off) < 1.5, f"{', '.join(part)} together: 2018 differs by {off:.2f} Mt"

print(f"checked {len(years)} years of emissions (largest gap {gap:.2f} kt) and {len(YEARS)} years of the plan "
      f"(largest gap {worst:.2f} kt)\n2022, current figures against the plan's: " + ", ".join(f"{s} {d:+.1%}" for s, d in diff.items()))
write("actual.csv", ["year", "sector", "kt_co2e"], [[y, s, round(actual[y, s], 2)] for y in years for s in ORDER])
write("plan.csv", ["year", "sector", "scenario", "kt_co2e"], [[y, s, n, round(plan[y, s, n], 2)] for n in scen for y in YEARS for s in ORDER])
write("limits.csv", ["sector", "limit_for", "match", "limit_2021_2025", "limit_2026_2030", "cut_2030_pct", "level_2030"], limits)
write("targets.csv", ["sector", "id", "target", "target_year", "basis", "source", "page", "note"], tg)
last = years[-1]
for s in ORDER:
    ch = lambda d, y: d[y] / d[2022] - 1
    a = {y: actual[y, s] for y in years}
    e, x = ({y: plan[y, s, n] for y in YEARS} for n in scen)
    print(f"  {s:18} 2022 to {last}: actual {ch(a, last):+.1%}, existing {ch(e, last):+.1%}, extra {ch(x, last):+.1%}; to 2030: {ch(e, 2030):+.1%}, {ch(x, 2030):+.1%}")
