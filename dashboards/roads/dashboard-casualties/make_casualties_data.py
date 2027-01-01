"""Data files for the road casualties report (dashboard-casualties/).

    python3 -I data/roads/dashboard-casualties/make_casualties_data.py

Sources (latest snapshot of each), all CC BY 4.0:
  ROA17, ROA18, ROA19   people killed and injured, and fatal and injury collisions, by month, weekday and hour. Road Safety
                        Authority via CSO PxStat.
  ROA15                 people killed and injured by county, the same publisher.
  PEA08                 population by county, CSO, read from ../../population/.

Units: numbers of people (casualties) and of collisions. Injured means any severity. Collisions are those that killed or injured
someone.

Writes, next to the page:

  casualties_by_year.csv    year, killed, injured, fatal_collisions, injury_collisions: ROA17's All months row.
  casualties_by_time.csv    by (hour, weekday or month), slot, year, killed, injured, collisions. slot is 0 to 23 for the hour, 1 (Monday)
                            to 7 for the weekday, 1 to 12 for the month. Months cover every year, hours and weekdays the last five.
  casualties_by_county.csv  county, year, killed, injured, population: every year from 2001. injured is blank where not published,
                            population (persons, April) is given for the last six years only.

Known differences between the tables, checked for below: ROA19 (hours) misses ROA17 by a few people in 2006 and 2023, and ROA15's
counties add up to more injured people than ROA17 in 2019 to 2022, by 572 in 2019.
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "dashboard-casualties"
MONTHS = "January February March April May June July August September October November December".split()
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
STATS = {"Killed Casualties": "killed", "Injured Casualties": "injured", "Fatal Collisions": "fatal", "Injury Collisions": "injury",
         "All Fatal and Injury Collisions": "collisions", "All Killed and Injured Casualties": "casualties"}


def read(folder):
    """Rows of a dataset's latest snapshot, with y (year) and v (None when blank)."""
    snap = sorted((HERE / folder).glob("????-??-??.csv"))[-1]
    rows = list(csv.DictReader(open(snap, encoding="utf-8-sig")))
    for r in rows:
        r["y"], r["v"] = int(r["Year"]), None if r["VALUE"] == "" else float(r["VALUE"])
    print(f"read {folder}/{snap.name}: {len(rows)} rows")
    return rows


files, total, time = {}, {}, {}
for folder, by, col, allrow in (("cso-ROA17", "month", "Month of Year", "All months"), ("cso-ROA18", "weekday", "Day of Week", "All days"),
                                ("cso-ROA19", "hour", "Hour of Day", "All hours")):
    for r in read(folder):
        s = STATS[r["Statistic Label"]]
        if r["v"] is None:
            assert s == "casualties", f"{folder}: blank {s} in {r['y']}"  # December 2020; the two parts are there
        elif r[col] == allrow:
            total[by, r["y"], s] = int(r["v"])
        else:
            slot = {"month": MONTHS, "weekday": DAYS}[by].index(r[col]) + 1 if by != "hour" else int(r[col].replace("12 midnight", "0"))
            time[by, slot, r["y"], s] = int(r["v"])
years = sorted({y for b, y, _ in total if b == "month"})
SLOTS = {"hour": range(24), "weekday": range(1, 8), "month": range(1, 13)}
for by, slots in SLOTS.items():
    worst = max(abs(sum(time[by, k, y, s] for k in slots) - total[by, y, s]) for y in years for s in ("killed", "injured", "collisions"))
    apart = max(abs(total[by, y, s] - total["month", y, s]) for y in years for s in ("killed", "injured", "collisions"))
    assert worst <= 2 and apart <= 10, f"{by}: slots miss their total by {worst}, tables differ by {apart}"
    print(f"checked {by}: slots sum to their total within {worst}, total within {apart} of ROA17")
for y in years:
    t = {s: total["month", y, s] for s in STATS.values()}
    assert t["killed"] + t["injured"] == t["casualties"] and t["fatal"] + t["injury"] == t["collisions"], y
files["casualties_by_year.csv"] = (["year", "killed", "injured", "fatal_collisions", "injury_collisions"], [[y] + [total["month", y, s] for s in ("killed", "injured", "fatal", "injury")] for y in years])
files["casualties_by_time.csv"] = (["by", "slot", "year", "killed", "injured", "collisions"],
    [[by, k, y] + [time[by, k, y, s] for s in ("killed", "injured", "collisions")] for by, slots in SLOTS.items() for y in (years if by == "month" else years[-5:]) for k in slots])

county = {(r["County"], r["y"], r["Statistic Label"]): r["v"] for r in read("cso-ROA15")}
pop = {(r["County"], int(r["Year"])): r["v"] * 1000 for r in read("../population/cso-PEA08") if r["Age Group"] == "All ages" and r["Sex"] == "Both sexes"}
names, cy = sorted({c for c, *_ in county}), sorted({y for _, y, _ in county})
assert len(names) == 26 and all(county[c, y, "Persons Killed"] is not None for c in names for y in cy)
gaps = {}
for y in years:
    k, i = (sum(county[c, y, s] for c in names) for s in ("Persons Killed", "Persons Injured"))
    gaps[y] = int(i - total["month", y, "injured"])
    assert abs(k - total["month", y, "killed"]) <= 6 and abs(gaps[y]) <= 600, f"{y}: counties miss ROA17, killed {k}, injured by {gaps[y]}"
print("counties less ROA17, injured:", {y: g for y, g in gaps.items() if g})
num = lambda v: "" if v is None else round(v)
files["casualties_by_county.csv"] = (["county", "year", "killed", "injured", "population"],
    [[c.removeprefix("Co. "), y, num(county[c, y, "Persons Killed"]), num(county[c, y, "Persons Injured"]), round(pop[c, y]) if y > cy[-1] - 6 else ""] for c in names for y in cy])

for name, (header, rows) in files.items():
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"wrote {OUT.name}/{name}: {len(rows)} rows")
y = years[-1]
print(f"{y}: {total['month', y, 'killed']} killed, {total['month', y, 'injured']} injured, {total['month', y, 'collisions']} collisions")
