"""Cut the EU Weekly Oil Bulletin and Eurostat's gas price tables into dashboard-oil-gas-prices.

    python3 -I data/energy-prices/dashboard-oil-gas-prices/make_oil_gas_prices_data.py

Writes to dashboard-oil-gas-prices/:
  oil.csv        date, geo, product, with_tax, without_tax    € per litre (bulletin € per 1,000 l / 1000).
                 Petrol (Euro-super 95), diesel and heating oil, every week from 2005, for the EU-27 countries
                 and the EU (weighted average) and EUR (euro area) averages. Zeros (blanks filled with 0) and the
                 UK are dropped.
  gas.csv        period, sector, band, geo, tax, eur_kwh      half-yearly gas prices (nrg_pc_202 households,
                 nrg_pc_203 businesses), the EU-27 countries and EU27_2020, from 2007.
                 Taxes: I_TAX (all taxes), X_VAT (excluding VAT and recoverable taxes), X_TAX (excluding all).
  gas_parts.csv  year, sector, band, geo, part, eur_kwh       yearly price components (nrg_pc_202_c / 203_c), the
                 EU-27 countries and EU27_2020: Energy and supply, Network, Carbon and environmental taxes (TAX_ENV), Other taxes and
                 levies (TAX_FEE_LEV_CHRG less TAX_ENV and VAT: TAX_FEE_LEV_CHRG is all taxes including VAT), VAT.
                 Business parts leave out VAT (businesses reclaim it). Eurostat's yearly parts are
                 consumption-weighted, so they sum to a little more than the mean of the two half-years.

Each source's latest snapshot is used.

Checks before writing: the bulletin's unit is per 1,000 litres; Ireland has all three products with and without
tax in the latest week, no gap in its weeks longer than 21 days (the bulletin skips Christmas weeks), and no price
with tax below the price without it; Ireland's household gas price (band D2) in all three tax bases for the latest
half-year; Ireland's yearly components within 0.012 EUR/kWh of the mean of its two half-yearly prices.
"""
import csv
from datetime import date
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # data/energy-prices/: this script lives in its dashboard folder
OUT = HERE / "dashboard-oil-gas-prices"
EU27 = {"AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "ES", "FI", "FR", "HR", "HU", "IE", "IT", "LT", "LU",
        "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"}
PRODUCTS = {"euro95": "Petrol", "diesel": "Diesel", "heating_oil": "Heating oil"}
HH = {"GJ_LT20": "D1", "GJ20-199": "D2", "GJ_GE200": "D3"}
BIZ = {"GJ_LT1000": "I1", "GJ1000-9999": "I2", "GJ10000-99999": "I3", "GJ100000-999999": "I4",
       "GJ1000000-3999999": "I5", "GJ_GE4000000": "I6"}


def snap(folder, pattern="20??-??-??.csv"):
    d = json.load(open(HERE / folder / "source.json", encoding="utf-8"))
    s = d["snapshots"][-1]
    f = HERE / folder / s.get("tidy", s["file"])
    print(f"[{folder}] using {f.relative_to(HERE)}")
    return list(csv.DictReader(open(f, encoding="utf-8-sig")))


def write(name, cols, rows):
    with open(OUT / name, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        w.writerows(rows)
    print(f"wrote {name}: {len(rows)} rows")


OUT.mkdir(exist_ok=True)

# Oil: one row per week, country and product with both tax bases.
wob = snap("ec-weekly-oil-bulletin")
oil = defaultdict(dict)
for r in wob:
    g = "EL" if r["country"] == "GR" else r["country"]  # Eurostat's code for Greece, so both files agree
    if r["product"] not in PRODUCTS or float(r["price"]) <= 0:
        continue
    if g not in ("EU", "EUR") and g not in EU27:
        continue
    assert r["unit"] == "1000 l", r
    oil[(r["date"], g, r["product"])][r["tax"]] = float(r["price"]) / 1000
rows = [(d, g, PRODUCTS[p], f"{v.get('with_tax', 0):.4f}" if "with_tax" in v else "",
         f"{v['wo_tax']:.4f}" if "wo_tax" in v else "") for (d, g, p), v in sorted(oil.items())]
ie_weeks = sorted({d for d, g, _ in oil if g == "IE"})
wk = ie_weeks[-1]
for p in PRODUCTS:
    assert {"with_tax", "wo_tax"} <= oil.get((wk, "IE", p), {}).keys(), f"Ireland {p} {wk}: a tax basis is missing"
step = max((date.fromisoformat(b) - date.fromisoformat(a)).days for a, b in zip(ie_weeks, ie_weeks[1:]))
assert step <= 21, f"Ireland's weekly prices have a {step}-day gap"
assert all(v["with_tax"] >= v["wo_tax"] for v in oil.values() if len(v) == 2), "a price with tax is below the price without"
write("oil.csv", ["date", "geo", "product", "with_tax", "without_tax"], rows)

# Gas prices.
gas = []
for folder, sector, bands in (("eurostat-nrg_pc_202", "Households", HH), ("eurostat-nrg_pc_203", "Businesses", BIZ)):
    for r in snap(folder):
        g = r["geo"]
        if r["nrg_cons"] not in bands or r["OBS_VALUE"] == "" or float(r["OBS_VALUE"]) <= 0:
            continue
        if g != "EU27_2020" and g not in EU27:
            continue
        gas.append((r["TIME_PERIOD"], sector, bands[r["nrg_cons"]], g, r["tax"], r["OBS_VALUE"]))
gp = max(r[0] for r in gas if r[3] == "IE" and r[1] == "Households")
ie_gas = {r[4]: r[5] for r in gas if r[0] == gp and r[1] == "Households" and r[2] == "D2" and r[3] == "IE"}
assert set(ie_gas) == {"I_TAX", "X_VAT", "X_TAX"}, f"Ireland household gas {gp}: tax bases {sorted(ie_gas)}"
write("gas.csv", ["period", "sector", "band", "geo", "tax", "eur_kwh"], sorted(gas))

# Gas price components.
price = defaultdict(dict)  # (sector, band, geo, tax) -> period -> value, to check the parts add up
for p in gas:
    price[(p[1], p[2], p[3], p[4])][p[0]] = float(p[5])
parts = []
worst = 0.0
for folder, sector, bands in (("eurostat-nrg_pc_202_c", "Households", HH), ("eurostat-nrg_pc_203_c", "Businesses", BIZ)):
    c = defaultdict(dict)
    for r in snap(folder):
        if r["nrg_cons"] in bands and (r["geo"] == "EU27_2020" or r["geo"] in EU27) and r["OBS_VALUE"] != "":
            c[(r["TIME_PERIOD"], bands[r["nrg_cons"]], r["geo"])][r["nrg_prc"]] = float(r["OBS_VALUE"])
    for (y, band, g), v in sorted(c.items()):
        if "NRG_SUP" not in v or "NETC" not in v:
            continue
        env = v.get("TAX_ENV", 0.0)
        out = {"Energy and supply": v["NRG_SUP"], "Network": v["NETC"], "Carbon and environmental taxes": env,
               "Other taxes and levies": v.get("TAX_FEE_LEV_CHRG", 0.0) - env - v.get("VAT", 0.0)}
        if sector == "Households":
            out["VAT"] = v.get("VAT", 0.0)
        for k, x in out.items():
            parts.append((y, sector, band, g, k, f"{x:.4f}"))
        tax = "I_TAX" if sector == "Households" else "X_VAT"
        sem = [price[(sector, band, g, tax)].get(f"{y}-S{s}") for s in (1, 2)]
        if None not in sem and g == "IE":
            gap = sum(out.values()) - sum(sem) / 2
            worst = max(worst, abs(gap))
print(f"  IE components vs mean half-yearly price: worst gap {worst:.4f} EUR/kWh")
assert worst < 0.012, "components no longer add up to the price: check TAX_FEE_LEV_CHRG"
write("gas_parts.csv", ["year", "sector", "band", "geo", "part", "eur_kwh"], parts)
ie_oil = {p: oil[(wk, "IE", p)]["with_tax"] for p in PRODUCTS}
print(f"  checked: Ireland week of {wk}: petrol EUR {ie_oil['euro95']:.3f}, diesel {ie_oil['diesel']:.3f}, heating oil "
      f"{ie_oil['heating_oil']:.3f} a litre with tax; longest weekly gap {step} days; household gas (D2) {gp} "
      f"EUR {float(ie_gas['I_TAX']):.4f} per kWh with all taxes")
