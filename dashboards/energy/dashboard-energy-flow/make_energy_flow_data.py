"""Cut the data for dashboard-energy-flow (a Sankey diagram of energy from supply to final use).

    python3 -I data/energy/dashboard-energy-flow/make_energy_flow_data.py

Sources (SEAI figures hosted on CSO PxStat, both CC BY 4.0), whole ktoe, converted here to GWh
(1 ktoe = 11.63 GWh):
  SEI01 Energy Balance           the detail: each fuel group's supply, transformation, own use and final use
  SEI05 Gross Energy Consumption the stage totals, used to check the flows (totals.csv)

flows.csv   one row per year and flow: year, source, target, gwh (only flows above 0).
  Origins   Indigenous production, Imports (net) -> each fuel group; imports (net) = primary energy
            supply - production, so it includes exports, marine bunkers and stock changes. Where that
            is negative (peat put into stock, electricity exported), the fuel flows on to
            "Net exports and stock build" instead.
  Fuels     Oil, Natural gas, Renewables, Coal, Peat, Non-renewable waste (SEI01's group totals).
            Imported electricity flows straight to Electricity.
  Fuel ->   Electricity generation: transformation input to public thermal power plants and CHP,
            plus the wind, hydro and solar electricity SEAI books under exchanges and transfers.
  Generation -> Electricity: their transformation output plus that renewable electricity;
            -> Generation losses: input - output.
  Fuel or Electricity -> Own use and other losses: own use and distribution losses, plus the net
            input to refineries, briquetting and pumped storage (input - output of the same fuel,
            and other fuels these plants use), when positive.
  Fuel or Electricity -> Non-energy use, and the final-use sectors: Transport, Homes, Industry,
            Commercial and public services, Agriculture and fisheries.
  Balancing items: what is left of each fuel's balance (the statistical difference, exchanges
            between fuels, refinery gains), drawn in from the left when the uses exceed the supply,
            or out to the right when the supply exceeds the uses.

totals.csv  one row per year and stage: year, stage, sei05_gwh, flows_gwh: SEI05's published total
  next to the same total added up from the SEI01 flows, so the diagram can be checked against SEI05.
"""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the topic folder, data/energy (this script lives in its dashboard folder)
OUT = HERE / "dashboard-energy-flow"
GWH = 11.63

GROUPS = {  # node name: SEI01 Fuel Type label
    "Oil": "Sum of all petroleum products", "Natural gas": "Natural gas",
    "Renewables": "Sum of all renewable energies", "Coal": "Sum of all coal products",
    "Peat": "Sum of all peat products", "Non-renewable waste": "Non renewable waste",
    "Electricity": "Electricity",
}
SECTORS = {
    "Transport": ["Sum of all transport"], "Homes": ["Residential"], "Industry": ["Sum of all industry sub-sectors"],
    "Commercial and public services": ["Sum of all commercial and public services"],
    "Agriculture and fisheries": ["Agricultural", "Fisheries"],
}
PES, PROD = "Primary energy supply including non energy", "Indigenous production"
GEN_IN = ["Transformation input- public thermal power plants", "Transformation input- combined heat and power plants"]
GEN_OUT = ["Transformation output- public thermal power plants",
           "Transformation output- combined heat and power plants- electricity"]
EXCH_ELEC = "Exchanges and transfers- electricity"
OTHER_IN = ["Transformation input- oil refineries and other energy sectors", "Transformation input- briquetting plants",
            "Transformation input- pumped storage consumption"]
OTHER_OUT = ["Transformation output- oil refineries", "Transformation output- briquetting plants",
             "Transformation output- pumped storage consumption"]
OWN, NE, FINAL, TOTAL = "Own use and distribution losses", "Non-energy consumption", "Total final energy consumption", "Sum of all fuel products"


def latest(folder):
    f = sorted((HERE / folder).glob("20??-??-??.csv"))[-1]
    print(f"[{folder}] using {f.relative_to(HERE)}")
    return f


v = defaultdict(float)
with open(latest("cso-SEI01"), encoding="utf-8-sig") as fh:
    for r in csv.DictReader(fh):
        if r["VALUE"] != "":
            v[(r["Energy Supply and Consumption"], r["Fuel Type"], int(r["Year"]))] = float(r["VALUE"])
sei05 = {}
with open(latest("cso-SEI05"), encoding="utf-8-sig") as fh:
    for r in csv.DictReader(fh):
        if r["VALUE"] != "":
            sei05[(r["Energy Supply and Consumption"], int(r["TLIST(A1)"]))] = float(r["VALUE"])
years = sorted({y for (_, _, y) in v})
assert not any(x for (b, f, y), x in v.items() if f == "Heat"), "SEI01 now has heat: add it as a fuel"

flows, totals, worst_bal = [], [], {}
for y in years:
    g = lambda rows, fuel: sum(v[(b, GROUPS[fuel], y)] for b in ([rows] if isinstance(rows, str) else rows))
    F = defaultdict(float)  # (source, target) -> ktoe
    gen_in = gen_out = 0.0
    for fuel in GROUPS:
        pes, prod = g(PES, fuel), g(PROD, fuel)
        uses = {}
        if fuel == "Electricity":
            F[("Imports (net)", fuel)] += max(0.0, pes)
            supply_in = max(0.0, pes)
            if pes < 0: uses["Net exports and stock build"] = -pes
            made = g(GEN_OUT, fuel) + g(EXCH_ELEC, fuel)
            F[("Electricity generation", fuel)] += made
            gen_out += made
            supply_in += made
        else:
            F[("Indigenous production", fuel)] += prod
            net = pes - prod
            if net >= 0: F[("Imports (net)", fuel)] += net
            else: uses["Net exports and stock build"] = -net
            supply_in = prod + max(0.0, net)
            to_gen = g(GEN_IN, fuel) + max(0.0, -g(EXCH_ELEC, fuel))
            uses["Electricity generation"] = to_gen
            gen_in += to_gen
        uses["Own use and other losses"] = max(0.0, g(OWN, fuel) + g(OTHER_IN, fuel) - g(OTHER_OUT, fuel))
        uses["Non-energy use"] = g(NE, fuel)
        for s, rows in SECTORS.items():
            uses[s] = g(rows, fuel)
        bal = sum(uses.values()) - supply_in
        worst_bal[fuel] = max(worst_bal.get(fuel, 0), abs(bal), key=abs)
        if bal > 0: F[("Balancing items", fuel)] += bal
        else: uses["Balancing items "] = -bal  # trailing space: the right-hand node, a different node from the left one
        for t, x in uses.items():
            F[(fuel, t)] += x
    F[("Electricity generation", "Generation losses")] = gen_in - gen_out
    assert gen_in >= gen_out, (y, gen_in, gen_out)
    for (s, t), x in F.items():
        assert x >= -1e-9, (y, s, t, x)
        if x > 0:
            flows.append({"year": y, "source": s, "target": t, "gwh": round(x * GWH, 1)})

    # The same stage totals as SEI05, from the flows, to check against it.
    fsum = lambda pred: sum(x for (s, t), x in F.items() if pred(s, t))
    fuels = set(GROUPS) - {"Electricity"}
    mine = {
        "Primary energy supply including non energy": fsum(lambda s, t: s in ("Indigenous production", "Imports (net)"))
            - fsum(lambda s, t: t == "Net exports and stock build"),
        "Non-energy consumption": fsum(lambda s, t: t == "Non-energy use"),
        "Final energy consumption": fsum(lambda s, t: t in SECTORS),
        "Own use and distribution losses": sum(v[(OWN, GROUPS[f], y)] for f in GROUPS),
        "Sum of all transformation input": v[("Sum of all transformation input", TOTAL, y)],
    }
    for stage, x in mine.items():
        if (stage, y) in sei05:
            totals.append({"year": y, "stage": stage, "sei05_gwh": round(sei05[(stage, y)] * GWH, 1), "flows_gwh": round(x * GWH, 1)})

OUT.mkdir(exist_ok=True)
for name, rows in (("flows.csv", flows), ("totals.csv", totals)):
    with open(OUT / name, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
gap = max(totals, key=lambda r: abs(r["sei05_gwh"] - r["flows_gwh"]))
print(f"wrote flows.csv ({len(flows)} rows) and totals.csv ({len(totals)} rows), {years[0]}-{years[-1]}")
print("largest balancing item per fuel, ktoe:", {k: round(x) for k, x in worst_bal.items()})
print(f"largest gap to SEI05: {gap['stage']} {gap['year']}: {gap['sei05_gwh']} vs {gap['flows_gwh']} GWh "
      f"({(gap['flows_gwh'] - gap['sei05_gwh']) / GWH:+.0f} ktoe)")
last = [r for r in flows if r["year"] == years[-1]]
print(f"{years[-1]}: {len(last)} flows; " + "; ".join(f"{r['source']} -> {r['target']} {r['gwh'] / 1000:.2f} TWh"
                                                   for r in sorted(last, key=lambda r: -r["gwh"])[:6]))
