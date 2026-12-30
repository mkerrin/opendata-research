"""Cut the latest Eurostat HICP snapshot into the European electricity prices dashboard's data file.

    python3 -I data/energy-prices/dashboard-electricity-prices-europe/make_electricity_prices_europe_data.py

Writes dashboard-electricity-prices-europe/hicp.csv:
  month, geo, item, index, rch_a
    item   E = electricity (CP0451), T = all items (TOTAL)
    index  HICP, 2025 = 100 (I25)
    rch_a  annual rate of change, % (RCH_A), as Eurostat publishes it (blank before it exists)
  for the 27 EU countries, the EU-27 average (EU27_2020) and the euro area (EA), from 2015-01.

And the price levels (moved here from dashboard-electricity-prices/make_electricity_prices_data.py on 2026-12-06):
  eu_prices.csv   period, geo, tax, eur_kwh   household price, band DC (2,500-4,999 kWh), EU-27
                                              members and the EU-27 average, I_TAX and X_TAX, from 2015
  household_components.csv  year, geo, component, eur_kwh   EU-27 members and the EU-27 average, band DC, 2017 onwards:
                                                  energy & supply and network (nrg_pc_204_c), and net
                                                  taxes = mean(I_TAX) - mean(X_TAX) over the year's two
                                                  semesters (nrg_pc_204); negative when credits exceed taxes
  business_prices.csv  period, geo, band, eur_kwh   non-household price excl. VAT and recoverable taxes (X_VAT),
                                                    bands IA-IG, EU-27 members and EU-27 average, from 2015 (nrg_pc_205)
  business_components.csv  year, geo, band, component, eur_kwh   EU-27 members and EU-27 average, bands IA-IG, 2017 onwards:
                                                    energy & supply and network (nrg_pc_205_c), and non-recoverable
                                                    taxes = mean(X_VAT) - mean(X_TAX) over the year (nrg_pc_205)
Non-EU areas in the snapshot (UK, US, XK, ...) are dropped, so Eurostat's commercial-reuse limits don't apply.

Checks before writing: every area in the latest HICP month; Ireland's electricity index averages 100 in 2025; each
published annual rate matches the index (within 0.15 points); all 27 countries and the EU-27 average in the latest
half-year of both price tables; components plus taxes within 0.02 EUR/kWh of the year's mean price for Ireland and the
EU-27, and within 0.15 for the other countries (Eurostat's yearly components are consumption-weighted, so they never
match the half-year mean exactly, and miss it by up to about 0.1 in years when prices swung within the year). A year
without both energy-and-supply and network parts (Luxembourg 2024) is left out.
"""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # data/energy-prices/: this script lives in its dashboard folder
OUT = HERE / "dashboard-electricity-prices-europe"
EU = {"AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "ES", "FI", "FR", "HR", "HU", "IE", "IT",
      "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"}
AREAS = EU | {"EU27_2020", "EA"}
ITEMS = {"CP0451": "E", "TOTAL": "T"}
BAND = "KWH2500-4999"
EU_AVG = EU | {"EU27_2020"}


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


def main():
    folder = HERE / "eurostat-prc_hicp_minr"
    snap = sorted(folder.glob("????-??-??.csv"))[-1]
    print(f"eurostat-prc_hicp_minr: using {snap.name}")
    vals = {}
    with open(snap, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            if r["geo"] in AREAS and r["coicop18"] in ITEMS and r["TIME_PERIOD"] >= "2015-01" and r["OBS_VALUE"] != "":
                key = (r["TIME_PERIOD"], r["geo"], ITEMS[r["coicop18"]])
                if r["unit"] in ("I25", "RCH_A"):
                    vals.setdefault(key, {})[r["unit"]] = r["OBS_VALUE"]
    rows = [(m, g, i, v["I25"], v.get("RCH_A", "")) for (m, g, i), v in sorted(vals.items()) if "I25" in v]
    idx = {(m, g, i): float(v["I25"]) for (m, g, i), v in vals.items() if "I25" in v}
    last = max(m for m, _, _ in idx)
    missing = sorted(g for g in AREAS for i in ITEMS.values() if (last, g, i) not in idx)
    assert not missing, f"HICP {last}: no index for {missing}"
    ie25 = [v for (m, g, i), v in idx.items() if g == "IE" and i == "E" and m.startswith("2025")]
    assert len(ie25) == 12 and abs(sum(ie25) / 12 - 100) < 0.05, "Ireland's electricity index does not average 100 in 2025"
    worst = 0.0
    for (m, g, i), v in vals.items():
        prev = (f"{int(m[:4]) - 1}{m[4:]}", g, i)
        if v.get("RCH_A") and "I25" in v and prev in idx:
            worst = max(worst, abs((float(v["I25"]) / idx[prev] - 1) * 100 - float(v["RCH_A"])))
    assert worst < 0.15, f"a published annual rate differs from the index by {worst:.2f} points"
    print(f"  checked: {len(AREAS)} areas in {last}; IE electricity 2025 average {sum(ie25) / 12:.2f}; "
          f"annual rates match the index (worst gap {worst:.2f} points); IE electricity {last}: index "
          f"{idx[(last, 'IE', 'E')]:g}, {vals[(last, 'IE', 'E')].get('RCH_A', '?')}% on a year")
    OUT.mkdir(exist_ok=True)
    with open(OUT / "hicp.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["month", "geo", "item", "index", "rch_a"])
        w.writerows(rows)
    months = sorted({r[0] for r in rows})
    print(f"wrote {OUT.name}/hicp.csv ({len(rows)} rows, {len({r[1] for r in rows})} areas, {months[0]} to {months[-1]})")



def check_gaps(what, gaps):
    """Components plus taxes against the mean of the year's two half-yearly prices, worst gap per area."""
    core = max(gaps.get("IE", 0), gaps.get("EU27_2020", 0))
    g, other = max(((v, g) for g, v in gaps.items() if g not in ("IE", "EU27_2020")), default=(0.0, "-"))[::-1]
    print(f"  {what}: worst gap {core:.4f} EUR/kWh for Ireland and the EU-27, {other:.4f} for the other countries ({g}); "
          f"{len(gaps)} areas")
    assert core < 0.02, f"{what}: Ireland or the EU-27 off by {core:.4f} EUR/kWh"
    # Other countries: Eurostat's yearly parts are consumption-weighted, so in years when prices swung within the year
    # (Greece 2023, Spain 2021-22, Czechia 2022) they miss the plain mean of the two half-years by up to about 0.1.
    assert other < 0.15, f"{what}: {g} off by {other:.4f} EUR/kWh: check for a missing part"
    return other


def prices():
    hp = defaultdict(dict)  # (geo, tax) -> period -> value
    eu = []
    for r in latest("eurostat-nrg_pc_204"):
        if r["nrg_cons"] == BAND and r["geo"] in EU_AVG and r["tax"] in ("I_TAX", "X_TAX"):
            hp[(r["geo"], r["tax"])][r["TIME_PERIOD"]] = float(r["OBS_VALUE"])
            if r["TIME_PERIOD"] >= "2015":
                eu.append((r["TIME_PERIOD"], r["geo"], r["tax"], r["OBS_VALUE"]))
    lp = max(p for p, _, _, _ in eu)
    have = {g for p, g, t, _ in eu if p == lp and t == "I_TAX"}
    assert have == EU_AVG, f"household prices {lp}: missing {sorted(EU_AVG - have)}"
    ie_now = hp[("IE", "I_TAX")][lp]
    print(f"  checked: all {len(have)} areas in {lp}; Ireland {ie_now:.4f} EUR/kWh with all taxes, "
          f"EU-27 {hp[('EU27_2020', 'I_TAX')][lp]:.4f}")
    write("eu_prices.csv", ["period", "geo", "tax", "eur_kwh"], sorted(eu))

    comp = []
    names = {"NRG_SUP": "Energy and supply", "NETC": "Network"}
    for r in latest("eurostat-nrg_pc_204_c"):
        if r["nrg_cons"] == BAND and r["geo"] in EU_AVG and r["nrg_prc"] in names:
            comp.append((r["TIME_PERIOD"], r["geo"], names[r["nrg_prc"]], r["OBS_VALUE"]))
    # Keep only years with both parts: Eurostat leaves some out (Luxembourg 2024 has neither), and net taxes alone
    # would draw a bar of taxes only.
    both = {k for k in {(c[0], c[1]) for c in comp} if {c[2] for c in comp if (c[0], c[1]) == k} == set(names.values())}
    dropped = sorted({(c[1], c[0]) for c in comp if (c[0], c[1]) not in both})
    comp = [c for c in comp if (c[0], c[1]) in both]
    no_parts = sorted((g, y) for g in {c[1] for c in comp} for y in {c[0] for c in comp}
                      if (y, g) not in {(c[0], c[1]) for c in comp} and hp[(g, "I_TAX")].get(f"{y}-S1"))
    print(f"  household components: left out area-years with one part {dropped} and with none {no_parts}")
    years = sorted({c[0] for c in comp})
    gap_h = defaultdict(float)  # geo -> worst gap
    for geo in sorted({c[1] for c in comp}):
        for y in years:
            i = [hp[(geo, "I_TAX")].get(f"{y}-S{s}") for s in (1, 2)]
            x = [hp[(geo, "X_TAX")].get(f"{y}-S{s}") for s in (1, 2)]
            if None in i or None in x or (y, geo) not in both:
                continue
            comp.append((y, geo, "Taxes and levies (net)", f"{(sum(i) - sum(x)) / 2:.4f}"))
            # check: components + net taxes = mean I_TAX price, within rounding
            parts = sum(float(c[3]) for c in comp if c[0] == y and c[1] == geo)
            gap_h[geo] = max(gap_h[geo], abs(parts - sum(i) / 2))
    check_gaps("household components vs mean I_TAX price", gap_h)
    write("household_components.csv", ["year", "geo", "component", "eur_kwh"], sorted(comp))

    biz = []
    bp = defaultdict(dict)  # (geo, band, tax) -> period -> value
    for r in latest("eurostat-nrg_pc_205"):
        if r["nrg_cons"] in BIZ_BANDS and r["geo"] in EU_AVG:
            band = BIZ_BANDS[r["nrg_cons"]]
            bp[(r["geo"], band, r["tax"])][r["TIME_PERIOD"]] = float(r["OBS_VALUE"])
            if r["tax"] == "X_VAT" and r["TIME_PERIOD"] >= "2015":
                biz.append((r["TIME_PERIOD"], r["geo"], band, r["OBS_VALUE"]))
    lb = max(p for p, _, _, _ in biz)
    have_b = {g for p, g, _, _ in biz if p == lb}
    assert have_b == EU_AVG, f"business prices {lb}: missing {sorted(EU_AVG - have_b)}"
    write("business_prices.csv", ["period", "geo", "band", "eur_kwh"], sorted(biz))

    # Business components: energy & supply and network (nrg_pc_205_c) plus non-recoverable taxes,
    # = mean(X_VAT) - mean(X_TAX) over the year's two semesters (nrg_pc_205). VAT is excluded: businesses reclaim it.
    bc = []
    for r in latest("eurostat-nrg_pc_205_c"):
        if r["nrg_cons"] in BIZ_BANDS and r["geo"] in EU_AVG and r["nrg_prc"] in names:
            bc.append((r["TIME_PERIOD"], r["geo"], BIZ_BANDS[r["nrg_cons"]], names[r["nrg_prc"]], r["OBS_VALUE"]))
    both_b = {k for k in {c[:3] for c in bc} if {c[3] for c in bc if c[:3] == k} == set(names.values())}
    dropped_b = len({c[:3] for c in bc} - both_b)
    bc = [c for c in bc if c[:3] in both_b]
    print(f"  business components: left out {dropped_b} area-band-years missing a part")
    gap_b = defaultdict(float)
    for y, geo, band in sorted(both_b):
        v = [bp[(geo, band, "X_VAT")].get(f"{y}-S{s}") for s in (1, 2)]
        x = [bp[(geo, band, "X_TAX")].get(f"{y}-S{s}") for s in (1, 2)]
        if None in v or None in x:
            continue
        bc.append((y, geo, band, "Taxes and levies (non-recoverable)", f"{(sum(v) - sum(x)) / 2:.4f}"))
        parts = sum(float(c[4]) for c in bc if c[:3] == (y, geo, band))
        gap_b[geo] = max(gap_b[geo], abs(parts - sum(v) / 2))
    check_gaps("business components vs mean X_VAT price", gap_b)
    write("business_components.csv", ["year", "geo", "band", "component", "eur_kwh"], sorted(bc))


# Eurostat non-household bands (annual consumption) -> short band code used by the page
BIZ_BANDS = {"MWH_LT20": "IA", "MWH20-499": "IB", "MWH500-1999": "IC", "MWH2000-19999": "ID",
             "MWH20000-69999": "IE", "MWH70000-149999": "IF", "MWH_GE150000": "IG"}


if __name__ == "__main__":
    main()
    prices()
