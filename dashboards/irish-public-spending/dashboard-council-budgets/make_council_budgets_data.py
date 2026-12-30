"""Cut the data for dashboard-council-budgets from the latest council budgets snapshot.

    python3 -I data/irish-public-spending/dashboard-council-budgets/make_council_budgets_data.py

Source: Local authority and regional assembly annual budgets, Department of Housing, Local Government and Heritage
(data.gov.ie), CC BY-SA 4.0. Reads dgi-local-authority-and-regional-assembly-annual-budgets/<date>.combined.csv,
which ../housing_budgets.py writes from the raw workbooks. Amounts are in €, adopted budgets, revenue account only.

Writes, beside this script:

budgets.csv   (year, council, division_code, service_code, expenditure, income)  one row per council, year and
              service, € rounded to the euro; rows with no expenditure and no income are left out.
service_names.csv  (service_code, division_code, service)  one name per code: the name in the latest year it appears
              (A07 "RAS Programme" became "RAS and Leasing Programme"; E09 lost "and Upkeep").

Checks, before anything is written: every year from first to last is there, with all eight divisions; every service
code belongs to one division and starts with its letter; no council-service appears without a name; and each year's
expenditure and income equal the snapshot's to within rounding (€0.50 a row).
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the topic folder (this script lives in its dashboard folder)
BUDGETS = "dgi-local-authority-and-regional-assembly-annual-budgets"
OUT = HERE / "dashboard-council-budgets"


def latest_combined():
    snaps = sorted((HERE / BUDGETS).glob("????-??-??.combined.csv"))
    if not snaps:
        raise SystemExit(f"{BUDGETS}: no <date>.combined.csv yet (run housing_budgets.py)")
    return snaps[-1]


def write(fn, header, rows):
    with open(OUT / fn, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    print(f"wrote {OUT.name}/{fn} ({len(rows)} rows)")


def main():
    src = latest_combined()
    print(f"{BUDGETS}: using {src.name}")
    agg, names, raw, codes = {}, {}, {}, {}
    for r in csv.DictReader(open(src, encoding="utf-8")):
        e, i = float(r["expenditure"] or 0), float(r["income"] or 0)
        k = (r["year"], r["council"], r["division_code"], r["service_code"])
        a = agg.setdefault(k, [0.0, 0.0])
        a[0] += e
        a[1] += i
        t = raw.setdefault(r["year"], [0.0, 0.0])
        t[0] += e
        t[1] += i
        codes.setdefault(r["service_code"], set()).add(r["division_code"])
        if r["service_code"] not in names or r["year"] >= names[r["service_code"]][0]:
            names[r["service_code"]] = (r["year"], r["division_code"], r["service"].strip())
    rows = [[*k, round(v[0]), round(v[1])] for k, v in sorted(agg.items()) if round(v[0]) or round(v[1])]

    # Checks
    years = sorted(raw)
    assert years == [str(y) for y in range(int(years[0]), int(years[-1]) + 1)], years
    for c, ds in codes.items():
        assert len(ds) == 1 and c[:1] in ds, (c, ds)
        assert names[c][2], c
    worst = 0
    for y in years:
        yr = [r for r in rows if r[0] == y]
        assert {r[2] for r in yr} == set("ABCDEFGH"), (y, sorted({r[2] for r in yr}))
        n = sum(1 for k in agg if k[0] == y)
        for j in (0, 1):
            gap = abs(sum(r[4 + j] for r in yr) - raw[y][j])
            assert gap <= 0.5 * n, (y, j, gap)
            worst = max(worst, gap)
    print(f"checked: {len(years)} years ({years[0]} to {years[-1]}), 8 divisions in each; largest gap to the snapshot's yearly total €{worst:,.2f}")

    write("budgets.csv", ["year", "council", "division_code", "service_code", "expenditure", "income"], rows)
    write("service_names.csv", ["service_code", "division_code", "service"],
          [[c, d, n] for c, (_, d, n) in sorted(names.items())])
    for y in years[-2:]:
        print(f"  {y}: €{sum(r[4] for r in rows if r[0] == y) / 1e9:.2f}bn expenditure, €{sum(r[5] for r in rows if r[0] == y) / 1e9:.2f}bn income")


if __name__ == "__main__":
    main()
