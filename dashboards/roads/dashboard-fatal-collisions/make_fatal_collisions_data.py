"""Data files for the fatal road collisions report (dashboard-fatal-collisions/).

    python3 -I data/roads/dashboard-fatal-collisions/make_fatal_collisions_data.py

Sources (latest snapshot of each), all CC BY 4.0:
  ROA29, ROA12, ROA15, ROA16, ROA17, ROA18, ROA19, ROA27   road deaths and collisions, Road Safety Authority via CSO PxStat.
  PEA01, PEA08   population estimates by age and by county, CSO, read from ../../population/.

Units: numbers of people killed, numbers of collisions, and people living in an area in April (the CSO publishes thousands;
written here as persons). A fatal collision can kill more than one person, so deaths and fatal collisions differ.

Writes, next to the page:

  monthly.csv     year, month (1 to 12), deaths: every month from January 2000 (ROA29).
  yearly.csv      year, deaths, fatal_collisions: deaths from 2000 (ROA12); fatal collisions from 2005 (ROA17), blank when
                  not published.
  road_users.csv  year, road_user, deaths: from 2000 (ROA12). "Other" is the total less the four named groups, because the
                  smaller groups change in 2007 and 2025.
  counties.csv    county, year, deaths, fatal_collisions, population: from 2020. Deaths ROA15, fatal collisions ROA27 (blank
                  when not published), population PEA08.
  times.csv       by (hour, weekday or month), slot, year, fatal_collisions, all_collisions: the last five years of
                  ROA19, ROA18 and ROA17. all_collisions is fatal plus injury collisions. Hours run 0 to 23, weekdays 1
                  (Monday) to 7, months 1 to 12.
  age_sex.csv     year, sex, age, road_user, deaths, population: the last five years of ROA16, its ages merged into bands that
                  PEA01 also has. population is everyone of that sex and age, whatever the road user. Deaths at an
                  unknown age are left out (the number is printed).
"""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "dashboard-fatal-collisions"
MONTHS = "January February March April May June July August September October November December".split()
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
USERS = {"All Car users": "Car users", "Pedestrians": "Pedestrians", "Motor cyclists": "Motorcyclists", "Pedal cyclists": "Cyclists"}
AGES = {"0 - 5 years": "0–14", "6 - 9 years": "0–14", "10 - 14 years": "0–14", "15 - 17 years": "15–24", "18 - 20 years": "15–24",
        "21 - 24 years": "15–24", "25 - 34 years": "25–34", "35 - 44 years": "35–44", "45 - 54 years": "45–54",
        "55 - 64 years": "55–64", "65 years and over": "65+"}
POP_AGES = {"0 - 14 years": "0–14", "15 - 24 years": "15–24", "25 - 29 years": "25–34", "30 - 34 years": "25–34",
            "35 - 39 years": "35–44", "40 - 44 years": "35–44", "45 - 49 years": "45–54", "50 - 54 years": "45–54",
            "55 - 59 years": "55–64", "60 - 64 years": "55–64", "65 years and over": "65+"}


def read(folder):
    """Rows of a dataset's latest snapshot as dicts, with stat (the measure), year and v (None when blank)."""
    snap = sorted((HERE / folder).glob("????-??-??.csv"))[-1]
    rows = []
    for r in csv.DictReader(open(snap, encoding="utf-8-sig")):
        r["stat"] = r.get("Statistic Label") or r.get("STATISTIC Label")
        r["year"] = int((r.get("Year") or r["Month"])[:4])
        r["v"] = None if r["VALUE"] == "" else float(r["VALUE"])
        rows.append(r)
    print(f"read {folder}/{snap.name}: {len(rows)} rows")
    return rows


files = {}

# Deaths by month.
monthly = {(r["year"], MONTHS.index(r["Month"].split()[1]) + 1): int(r["v"]) for r in read("cso-ROA29")}
last_y, last_m = max(monthly)
assert len(monthly) == (last_y - 2000) * 12 + last_m, "a month is missing"
files["monthly.csv"] = (["year", "month", "deaths"], [(*k, v) for k, v in sorted(monthly.items())])

# Deaths by road user, and the yearly total.
users, deaths = defaultdict(int), {}
parts = defaultdict(int)
for r in read("cso-ROA12"):
    if r["v"] is None:
        continue
    if r["Road User Type"] == "All road users":
        deaths[r["year"]] = int(r["v"])
    else:
        users[r["year"], USERS.get(r["Road User Type"], "Other")] += int(r["v"])
        parts[r["year"]] += int(r["v"])
assert parts == deaths, "road user types do not sum to the total"
assert all((y, u) in users for y in deaths for u in [*USERS.values(), "Other"]), "a road user group is missing"
gap = {y: sum(v for (q, _), v in monthly.items() if q == y) - d for y, d in deaths.items()}
assert max(map(abs, gap.values())) <= 3, f"ROA29 and ROA12 differ by more than before: {gap}"
print("checked ROA29 against ROA12; years that differ:", {y: g for y, g in gap.items() if g})
files["road_users.csv"] = (["year", "road_user", "deaths"], [(y, u, users[y, u]) for y in sorted(deaths) for u in [*USERS.values(), "Other"]])

# Collisions by month, weekday and hour, and the yearly number of fatal ones.
times, fatal = defaultdict(dict), {}
STATS = {"Fatal Collisions": "fatal", "All Fatal and Injury Collisions": "all"}
for folder, by, col, slots, total in [("cso-ROA19", "hour", "Hour of Day", None, "All hours"), ("cso-ROA18", "weekday", "Day of Week", DAYS, "All days"),
                                      ("cso-ROA17", "month", "Month of Year", MONTHS, "All months")]:
    tot, add = {}, defaultdict(float)
    for r in read(folder):
        if r["stat"] not in STATS:
            continue
        s = STATS[r["stat"]]
        if r[col] == total:
            tot[r["year"], s] = r["v"]
            if by == "month" and s == "fatal":
                fatal[r["year"]] = int(r["v"])
            continue
        slot = slots.index(r[col]) + 1 if slots else int(r[col].replace("12 midnight", "0"))
        times[by, slot, r["year"]][s] = int(r["v"])
        add[r["year"], s] += r["v"]
    worst = max(abs(add[k] - tot[k]) for k in tot)
    assert worst <= 2, f"{folder}: slots miss the total by {worst}"
    print(f"checked {folder}: slots sum to the total within {worst:.0f}")
assert {s for b, s, _ in times if b == "hour"} == set(range(24))
five = range(max(fatal) - 4, max(fatal) + 1)
rows = [(b, s, y, v["fatal"], v["all"]) for (b, s, y), v in sorted(times.items()) if y in five]
assert len(rows) == (24 + 7 + 12) * 5 and all(a >= f for *_, f, a in rows)
files["times.csv"] = (["by", "slot", "year", "fatal_collisions", "all_collisions"], rows)
assert all(fatal[y] <= deaths[y] + 6 for y in fatal), "more fatal collisions than deaths"
files["yearly.csv"] = (["year", "deaths", "fatal_collisions"], [(y, deaths[y], fatal.get(y, "")) for y in sorted(deaths)])

# Counties.
kill = {(r["County"].removeprefix("Co. "), r["year"]): int(r["v"]) for r in read("cso-ROA15") if r["stat"] == "Persons Killed"}
coll, coll_all = {}, {}
for r in read("cso-ROA27"):
    if r["stat"] == "Fatal Collisions":
        (coll_all if r["County"] == "All Counties" else coll)[r["County"] if r["County"] != "All Counties" else r["year"], r["year"]] = int(r["v"])
pop = {(r["County"].removeprefix("Co. "), r["year"]): round(r["v"] * 1000) for r in read("../population/cso-PEA08")
       if r["Age Group"] == "All ages" and r["Sex"] == "Both sexes"}
counties = sorted({c for c, _ in kill})
assert len(counties) == 26 and set(counties) == {c for c, _ in coll} == {c for c, _ in pop} - {"Ireland"}
ys = range(2020, max(deaths) + 1)
for y in ys:
    assert sum(kill[c, y] for c in counties) == deaths[y], f"counties do not sum to the deaths in {y}"
    assert abs(sum(pop[c, y] for c in counties) - pop["Ireland", y]) <= 400
    if (y, y) in coll_all:
        assert abs(sum(coll[c, y] for c in counties) - coll_all[y, y]) <= 1
files["counties.csv"] = (["county", "year", "deaths", "fatal_collisions", "population"],
                         [(c, y, kill[c, y], coll.get((c, y), ""), pop[c, y]) for c in counties for y in ys])

# Age and sex.
people = defaultdict(float)
for r in read("../population/cso-PEA01"):
    if r["year"] in five and r["Sex"] != "Both sexes" and r["Age Group"] in POP_AGES:
        people[r["year"], r["Sex"], POP_AGES[r["Age Group"]]] += r["v"] * 1000
age, unknown, known = defaultdict(int), 0, 0
for r in read("cso-ROA16"):
    if r["stat"] != "Killed Casualties" or r["year"] not in five or r["Age Group"] == "All ages" or r["Road User Type"] in ("Car drivers", "Car passengers"):
        continue
    u = {"All road users": "All", "Other road users": "Other"}.get(r["Road User Type"]) or USERS[r["Road User Type"]]
    if r["Age Group"] == "Age unknown":
        unknown += int(r["v"]) * (u == "All")
        continue
    age[r["year"], r["Sex"], AGES[r["Age Group"]], u] += int(r["v"])
    known += int(r["v"]) * (u == "All")
for (y, s, a, u), v in age.items():
    if u == "All":
        off = v - sum(age[y, s, a, q] for q in [*USERS.values(), "Other"])
        assert abs(off) <= 1, f"road users miss the total by {off} for {s}, {a}, {y}"
        if off:  # 2020: one man counted as 55-64 by road user and 65+ in the total
            print(f"note: ROA16 road users differ from their total by {off:+d} for {s}, {a}, {y}")
killed17 = 0
for r in read("cso-ROA17"):
    if r["stat"] == "Killed Casualties" and r["Month of Year"] == "All months" and r["year"] in five:
        killed17 += int(r["v"])
missing = killed17 - known - unknown
assert 0 <= missing <= 10, f"ROA16 misses {missing} deaths in ROA17"
print(f"checked ROA16 {five[0]}-{five[-1]}: {known} deaths with a known age and sex, {unknown} of unknown age, {missing} of unknown sex, of {killed17}")
files["age_sex.csv"] = (["year", "sex", "age", "road_user", "deaths", "population"], [(*k, v, round(people[k[:3]])) for k, v in sorted(age.items())])
assert len(age) == 5 * 2 * 7 * 6 and all(people[k[:3]] > 0 for k in age)

for name, (header, data) in files.items():
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(data)
    print(f"wrote {OUT.name}/{name}: {len(data)} rows")
ytd = [sum(monthly[y, m] for m in range(1, last_m + 1)) for y in (last_y, last_y - 1)]
print(f"{last_y} to {MONTHS[last_m - 1]}: {ytd[0]} deaths, against {ytd[1]} a year before; {max(deaths)}: {deaths[max(deaths)]} deaths; "
      f"{max(fatal)}: {fatal[max(fatal)]} fatal collisions")
