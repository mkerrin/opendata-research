"""Cut the latest Irish electricity-price snapshots into the dashboard's data file.

    python3 -I data/energy-prices/dashboard-electricity-prices/make_electricity_prices_data.py

Writes to dashboard-electricity-prices/:
  monthly.csv     month, series, value   CPI electricity and all items (CPM24, Dec 2023 = 100),
                                         wholesale electricity (WPM37, 2021 = 100), from 2015-01, and Ireland's
                                         day-ahead spot price (Ember, EUR/MWh, full months, from 2018-10)

The Eurostat price levels (eu_prices, components, business_prices, business_components) moved to
dashboard-electricity-prices-europe/make_electricity_prices_europe_data.py and dashboard-electricity-prices-europe/ on 2026-12-06.
"""
import calendar
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # data/energy-prices/: this script lives in its dashboard folder
OUT = HERE / "dashboard-electricity-prices"


def latest(folder):
    f = sorted((HERE / folder).glob("????-??-??.csv"))[-1]
    print(f"{folder}: using {f.name}")
    with open(f, encoding="utf-8-sig") as fh:
        return [r for r in csv.DictReader(fh) if (r.get("VALUE") or r.get("OBS_VALUE") or "") != ""]


def write(name, header, rows):
    with open(OUT / name, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    print(f"wrote {OUT.name}/{name} ({len(rows)} rows)")


def check(monthly, wpm):
    """Stop before writing if the series don't hold together."""
    by = {}
    for m, series, v in monthly:
        assert (m, series) not in by, f"duplicate {series} {m}"
        by[(m, series)] = float(v)
        assert float(v) > 0, f"{series} {m}: {v} is not a positive value"
    for series in sorted({s for _, s, _ in monthly}):
        months = sorted(m for m, s in by if s == series)
        y, mo = int(months[0][:4]), int(months[0][5:])
        expect = []
        while f"{y}-{mo:02d}" <= months[-1]:
            expect.append(f"{y}-{mo:02d}")
            y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
        assert months == expect, f"{series}: months missing between {months[0]} and {months[-1]}"
    # Index bases: CPM24 is December 2023 = 100; WPM37 is 2021 = 100 (the 2021 average).
    for series in ("Retail electricity", "All items"):
        assert abs(by[("2023-12", series)] - 100) < 0.05, f"{series} Dec 2023 is {by[('2023-12', series)]}, not 100"
    w21 = [v for (m, s), v in by.items() if s == "Wholesale electricity" and m.startswith("2021")]
    assert len(w21) == 12 and abs(sum(w21) / 12 - 100) < 0.5, f"wholesale 2021 average {sum(w21) / len(w21):.2f}, not 100"
    # The CSO's own 12-month change for the latest wholesale month must match the index.
    last = max(m for m, s in by if s == "Wholesale electricity")
    yoy = (by[(last, "Wholesale electricity")] / by[(f"{int(last[:4]) - 1}{last[4:]}", "Wholesale electricity")] - 1) * 100
    gap = abs(yoy - wpm[last])
    assert gap < 0.15, f"wholesale {last}: index gives {yoy:.1f}% on a year, the CSO publishes {wpm[last]}%"
    print(f"  checked: no gaps or duplicates; CPI Dec 2023 = 100, wholesale 2021 average = {sum(w21) / 12:.2f}; "
          f"wholesale {last} {yoy:+.1f}% on a year (CSO {wpm[last]:+.1f}%, gap {gap:.2f})")
    for series in sorted({s for _, s, _ in monthly}):
        m = max(mm for mm, s in by if s == series)
        print(f"  latest {series}: {m} {by[(m, series)]:g}")


def main():
    OUT.mkdir(exist_ok=True)

    monthly = []
    names = {"CP0451": "Retail electricity", "CP00": "All items"}
    for r in latest("cso-CPM24"):
        code = r["C04624V05409"]
        if r["Statistic Label"] == "Consumer Price Index" and code in names and r["TLIST(M1)"] >= "201501":
            m = r["TLIST(M1)"]
            monthly.append((f"{m[:4]}-{m[4:]}", names[code], r["VALUE"]))
    wpm_yoy = {}
    for r in latest("cso-WPM37"):
        if r["Type of Energy"] != "Electricity":
            continue
        m = r["TLIST(M1)"]
        if r["Statistic Label"] == "Wholesale Price Index (Excl VAT)":
            monthly.append((f"{m[:4]}-{m[4:]}", "Wholesale electricity", r["VALUE"]))
        elif r["Statistic Label"] == "Percentage Change over 12 month in Wholesale Price Index":
            wpm_yoy[f"{m[:4]}-{m[4:]}"] = float(r["VALUE"])
    # Ember day-ahead (spot) price for Ireland, EUR/MWh, full months only: the latest month is partial until the
    # daily file reaches its last day. Read directly: latest() keeps only rows with VALUE/OBS_VALUE.
    def ember(folder):
        f = sorted((HERE / folder).glob("????-??-??.csv"))[-1]
        print(f"{folder}: using {f.name}")
        with open(f, encoding="utf-8-sig", newline="") as fh:
            return [r for r in csv.DictReader(fh) if r["ISO3 Code"] == "IRL" and r["Price (EUR/MWhe)"] != ""]
    last_day = max(r["Date"] for r in ember("ember-wholesale-daily"))
    y, mo, d = (int(x) for x in last_day.split("-"))
    complete_to = last_day[:7] if d == calendar.monthrange(y, mo)[1] else f"{y - (mo == 1)}-{(mo - 2) % 12 + 1:02d}"
    spot = [(r["Date"][:7], "Spot price (day-ahead)", r["Price (EUR/MWhe)"]) for r in ember("ember-wholesale-monthly")
            if r["Date"][:7] <= complete_to]
    print(f"  spot price: {spot[0][0]} to {spot[-1][0]} (daily file ends {last_day}, so full months to {complete_to})")
    monthly += spot
    check(monthly, wpm_yoy)
    write("monthly.csv", ["month", "series", "value"], sorted(monthly))


if __name__ == "__main__":
    main()
