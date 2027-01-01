"""Data files for the Ireland and EU road deaths report (dashboard-eu-comparison/).

    python3 -I data/roads/dashboard-eu-comparison/make_eu_comparison_data.py

Sources (latest snapshot of each), Eurostat, free reuse with credit:
  tran_sf_roadus   people killed by age, sex and driver / passenger / pedestrian; number and per million people.
  tran_sf_roadro   people killed by type of road.
  tran_sf_roadve   people killed by type of vehicle.
  tran_r_acci      people injured, number and per million people.

Only the 27 EU countries and Eurostat's EU total are kept, so no row falls under Eurostat's limits for other countries.

Writes, next to the page:

  eu_death_rates.csv  country, year, deaths, per_million: every year from 1999, with the EU total as EU 27.
  eu_deaths_by.csv    country, by (travel or road), slot, deaths, period: the latest five years added together. travel: on foot comes from
                      tran_sf_roadus and the vehicles from tran_sf_roadve, where pedestrians are under OTH. Mopeds are with motorcycles
                      and electric bicycles with bicycles.
  eu_age_sex.csv      country, sex, age, per_million, deaths, period: the average of the latest five yearly rates, and the people killed in
                      those five years. People of unknown age are left out.
  eu_injured.csv      country, year, injured, per_million: from 2015, when every country is published. No EU total is published.
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "dashboard-eu-comparison"
NAMES = {"BE": "Belgium", "BG": "Bulgaria", "CZ": "Czechia", "DK": "Denmark", "DE": "Germany", "EE": "Estonia", "IE": "Ireland", "EL": "Greece", "ES": "Spain",
         "FR": "France", "HR": "Croatia", "IT": "Italy", "CY": "Cyprus", "LV": "Latvia", "LT": "Lithuania", "LU": "Luxembourg", "HU": "Hungary", "MT": "Malta",
         "NL": "Netherlands", "AT": "Austria", "PL": "Poland", "PT": "Portugal", "RO": "Romania", "SI": "Slovenia", "SK": "Slovakia", "FI": "Finland",
         "SE": "Sweden", "EU27_2020": "EU 27"}
EU = "EU27_2020"
MEMBERS = [g for g in NAMES if g != EU]
AGES = {"Y_LT15": "0–14", "Y15-17": "15–17", "Y18-24": "18–24", "Y25-49": "25–49", "Y50-64": "50–64", "Y_GE65": "65+"}


def read(table, *dims):
    """{(geo, year, *dims): value} from a table's latest snapshot, EU countries and EU total only."""
    snap = sorted((HERE / f"eurostat-{table}").glob("????-??-??.csv"))[-1]
    rows = [r for r in csv.DictReader(open(snap, encoding="utf-8-sig")) if r["OBS_VALUE"] and r["geo"] in NAMES]
    print(f"read eurostat-{table}/{snap.name}: {len(rows)} EU rows")
    return {(r["geo"], int(r["TIME_PERIOD"]), *(r[d] for d in dims)): float(r["OBS_VALUE"]) for r in rows}


us = read("tran_sf_roadus", "sex", "age", "pers_cat", "unit")
road = read("tran_sf_roadro", "tra_infr")
veh = read("tran_sf_roadve", "vehicle")
acc = read("tran_r_acci", "victim", "unit")
CODES = {k[2] for k in veh} - {"TOTAL"}
total = {(g, y): v for (g, y, s, a, c, u), v in us.items() if (s, a, c, u) == ("T", "TOTAL", "TOTAL", "NR")}
years = sorted({y for _, y in total})
five = years[-5:]
period = f"{five[0]}-{five[-1]}"
files = {}

rows = []
for g, name in NAMES.items():
    for y in years:
        rows.append((name, y, int(total[g, y]), int(us[g, y, "T", "TOTAL", "TOTAL", "P_MHAB"])))
worst = max(abs(sum(total[g, y] for g in MEMBERS) - total[EU, y]) for y in years)
assert worst <= 1, f"countries miss the EU total by {worst}"
assert all(total[k] == road[(*k, "TOTAL")] == veh[(*k, "TOTAL")] for k in total), "the three tables' totals differ"
print(f"checked {years[0]} to {years[-1]}: countries sum to the EU total within {worst:.0f}, and the three tables' totals agree")
files["eu_death_rates.csv"] = (["country", "year", "deaths", "per_million"], rows)

rows = []
for g, name in NAMES.items():
    add = lambda f: int(sum(f(y) for y in five))
    t = add(lambda y: total[g, y])
    foot = add(lambda y: us.get((g, y, "T", "TOTAL", "PED", "NR"), 0))
    v = lambda *codes: add(lambda y: sum(veh.get((g, y, c), 0) for c in codes))
    travel = {"Car": v("CAR"), "On foot": foot, "Motorcycle or moped": v("MOTO_2WH", "MOTO_LE125", "MOTO_GT125", "MOTO_NSP", "MOP"), "Bicycle": v("BIKE", "EPAC")}
    assert abs(v("OTH") - foot) <= 0.02 * t, f"{name}: vehicle 'other' {v('OTH')} is not the pedestrians {foot}"
    travel["Unknown"] = v("UNK") + v("OTH") - foot
    travel["Other"] = v(*(CODES - {"CAR", "OTH", "MOTO_2WH", "MOTO_LE125", "MOTO_GT125", "MOTO_NSP", "MOP", "BIKE", "EPAC", "UNK"}))
    assert sum(travel.values()) == t and min(travel.values()) >= 0, f"{name}: {travel} of {t}"
    r = lambda c: add(lambda y: road.get((g, y, c), 0))
    kinds = {"Rural road": r("RD_RUR"), "Urban road": r("RD_URB"), "Motorway": r("MWAY"), "Unknown": r("UNK")}
    assert sum(kinds.values()) == t, f"{name}: roads {kinds} of {t}"
    rows += [(name, by, slot, n, period) for by, d in (("travel", travel), ("road", kinds)) for slot, n in d.items()]
print(f"checked {period}: types of road and ways of travelling sum to every country's total")
files["eu_deaths_by.csv"] = (["country", "by", "slot", "deaths", "period"], rows)

rows = []
for g, name in NAMES.items():
    for s, sname in (("T", "All"), ("M", "Men"), ("F", "Women")):
        n = {a: int(sum(us[g, y, s, a, "TOTAL", "NR"] for y in five)) for a in AGES}
        whole = sum(us[g, y, s, "TOTAL", "TOTAL", "NR"] for y in five)
        unknown = sum(us.get((g, y, s, "UNK", "TOTAL", "NR"), 0) for y in five)
        assert sum(n.values()) + unknown == whole, f"{name}, {sname}: ages {n} and {unknown} unknown, not {whole}"
        rows += [(name, sname, aname, round(sum(us[g, y, s, a, "TOTAL", "P_MHAB"] for y in five) / 5, 1), n[a], period) for a, aname in AGES.items()]
print(f"checked {period}: ages sum to the total for every country and sex")
files["eu_age_sex.csv"] = (["country", "sex", "age", "per_million", "deaths", "period"], rows)

inj = [(NAMES[g], y, int(acc[g, y, "INJ", "NR"]), int(acc[g, y, "INJ", "P_MHAB"])) for g in MEMBERS for y in range(2015, years[-1] + 1) if (g, y, "INJ", "P_MHAB") in acc]
gaps = [(NAMES[g], y) for g in MEMBERS for y in range(2015, years[-1] + 1) if (g, y, "INJ", "P_MHAB") not in acc]
assert len(gaps) <= 1, gaps
print("injured not published for:", gaps)
files["eu_injured.csv"] = (["country", "year", "injured", "per_million"], inj)

for name, (header, data) in files.items():
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(data)
    print(f"wrote {OUT.name}/{name}: {len(data)} rows")
print(f"{years[-1]} deaths per million: Ireland {us['IE', years[-1], 'T', 'TOTAL', 'TOTAL', 'P_MHAB']:.0f}, EU {us[EU, years[-1], 'T', 'TOTAL', 'TOTAL', 'P_MHAB']:.0f}")
