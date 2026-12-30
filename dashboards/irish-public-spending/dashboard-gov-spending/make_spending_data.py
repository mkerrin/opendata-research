"""Cut the data for dashboard-gov-spending, dashboard-gov-debt and dashboard-european-general-expenditure.

    python3 -I data/irish-public-spending/dashboard-gov-spending/make_spending_data.py

Sources, the latest snapshot of each:
  GFQ04 expenditure, GFQ03 revenue, GFQ13 debt, GFQ12 debt as % of GDP: Central Statistics Office (PxStat), CC BY 4.0
  gov_10a_exp, government expenditure by function (COFOG): Eurostat, free reuse with credit
  Voted public expenditure databank: Department of Public Expenditure (data.gov.ie), CC BY 4.0

Writes to dashboard-gov-spending/:

gfq04_spending.csv  one row per quarter, € million: total expenditure (TE) and the ESA2010 items that make it up:
    public_pay D1, goods_services P2+D5+D29, investment P5+NP, interest D41, subsidies D3, social_benefits D62+D632,
    other_current_transfers D7, capital_transfers D9
gfq03_revenue.csv   one row per quarter, € million, on the same basis: total_revenue TR; taxes D2+D5+D91 and, within them,
    income_profit_taxes D51 (income_tax and corporation_tax are parts of it), vat D211, product_taxes D21 (includes VAT),
    production_taxes D29, other_direct_taxes D59, capital_taxes D91; social_contributions D61; sales P10;
    investment_income D4; current_transfers D39+D7; capital_transfers D9N. Revenue less spending is the surplus or deficit.
dept_kind.csv       (year, dept, kind, eur_k)  voted spending by department group and kind (Pay, Non Pay, Pension, Capital,
    and AinA = appropriations-in-aid, negative), € thousand
dept_items.csv      (year, dept, item, eur_k)  the same by item (Level_4, or Level_3 where that is blank or NULL, without its
    "V38 - " / "A.3 - " code), gross only, € thousand

to dashboard-gov-debt/:

gfq13_debt.csv      (quarter, gross_debt, net_debt, debt_pct_gdp)  € million at the end of each quarter (gross debt is the
    EU's face-value measure), and gross debt as % of annualised GDP (GFQ12)
gfq04_interest.csv  (quarter, interest)  D41, € million

and to dashboard-european-general-expenditure/:

cofog_ie.csv        (year, code, label, parent, eur_m, pc_tot, pc_gdp)  Ireland, general government total expenditure: the
    total, the 10 functions GF01-GF10 and their groups, € million, % of total expenditure and % of GDP

Checks, before anything is written: quarters run without a gap and are the same in GFQ04, GFQ03 and GFQ13; spending
items, and revenue items, add up to their totals to within €3 million; net debt is never above gross; the ten
functions add up to the total to within €1 million; every department's items add up to its gross kinds; and the kinds
add up to the databank's own amounts.
"""
import csv
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the topic folder (this script lives in its dashboard folder)
OUTPUTS = []  # (path, header, rows), written only after every check has passed


def put(path, header, rows, note):
    OUTPUTS.append((path, header, list(rows), note))


ITEMS = {  # GFQ04 item code (C03180V03844) -> column
    "01": "total", "15": "social_benefits", "03": "public_pay", "05": "goods_services", "30": "investment",
    "11": "interest", "12": "subsidies", "18": "other_current_transfers", "26": "capital_transfers",
}

snap = sorted((HERE / "cso-GFQ04").glob("????-??-??.csv"))[-1]
print(f"cso-GFQ04: using {snap.name}")
rows = {}
with open(snap, encoding="utf-8-sig", newline="") as fh:
    for r in csv.DictReader(fh):
        if r["C03180V03844"] in ITEMS and r["VALUE"] != "":
            rows.setdefault(r["Quarter"], {})[ITEMS[r["C03180V03844"]]] = r["VALUE"]
cols = ["total", "social_benefits", "public_pay", "goods_services", "investment", "interest",
        "subsidies", "other_current_transfers", "capital_transfers"]
out = HERE / "dashboard-gov-spending" / "gfq04_spending.csv"
span = [f"{y}Q{n}" for y in range(int(min(rows)[:4]), int(max(rows)[:4]) + 1) for n in range(1, 5)]
span = span[span.index(min(rows)):span.index(max(rows)) + 1]
assert sorted(rows) == span, sorted(set(span) - set(rows))
worst = max(abs(int(rows[q]["total"]) - sum(int(rows[q][c]) for c in cols[1:])) for q in rows)
assert worst <= 3, f"spending items differ from the total by €{worst}m"
put(out, ["quarter", *cols], ([q, *(rows[q][c] for c in cols)] for q in sorted(rows)), f"{min(rows)} to {max(rows)}")
print(f"  checked: {len(rows)} quarters, items against the total: largest gap €{worst}m")

# GFQ03: revenue
REV = {  # GFQ03 item code (C03181V03845) -> column
    "01": "total_revenue", "03": "taxes", "09": "income_profit_taxes", "091": "income_tax", "092": "corporation_tax", "06": "vat",
    "05": "product_taxes", "07": "production_taxes", "10": "other_direct_taxes", "11": "capital_taxes",
    "12": "social_contributions", "15": "sales", "19": "investment_income", "22": "current_transfers",
    "28": "capital_transfers",
}
REV_COLS = list(REV.values())
snap = sorted((HERE / "cso-GFQ03").glob("????-??-??.csv"))[-1]
print(f"cso-GFQ03: using {snap.name}")
rev = {}
with open(snap, encoding="utf-8-sig", newline="") as fh:
    for r in csv.DictReader(fh):
        if r["C03181V03845"] in REV and r["VALUE"] != "":
            rev.setdefault(r["Quarter"], {})[REV[r["C03181V03845"]]] = r["VALUE"]
out = HERE / "dashboard-gov-spending" / "gfq03_revenue.csv"
assert set(rev) == set(rows), sorted(set(rows) ^ set(rev))
parts = ("taxes", "social_contributions", "sales", "investment_income", "current_transfers", "capital_transfers")
worst = max(abs(int(rev[q]["total_revenue"]) - sum(int(rev[q][c]) for c in parts)) for q in rev)
assert worst <= 3, f"revenue items differ from the total by €{worst}m"
put(out, ["quarter", *REV_COLS], ([q, *(rev[q].get(c, "") for c in REV_COLS)] for q in sorted(rev)), f"{min(rev)} to {max(rev)}")
print(f"  checked: same quarters as GFQ04, items against the total: largest gap €{worst}m")

# GFQ13: gross and net debt (stocks at the quarter end)
DEBT = {"01": "gross_debt", "02": "net_debt"}  # GFQ13 item code (C03167V03823) -> column
snap = sorted((HERE / "cso-GFQ13").glob("????-??-??.csv"))[-1]
print(f"cso-GFQ13: using {snap.name}")
debt = {}
with open(snap, encoding="utf-8-sig", newline="") as fh:
    for r in csv.DictReader(fh):
        if r["C03167V03823"] in DEBT and r["VALUE"] != "":
            debt.setdefault(r["Quarter"], {})[DEBT[r["C03167V03823"]]] = r["VALUE"]
snap = sorted((HERE / "cso-GFQ12").glob("????-??-??.csv"))[-1]
print(f"cso-GFQ12: using {snap.name}")
with open(snap, encoding="utf-8-sig", newline="") as fh:
    for r in csv.DictReader(fh):
        if r["VALUE"] != "":
            debt.setdefault(r["Quarter"], {})["debt_pct_gdp"] = f"{float(r['VALUE']):.2f}"
DEBT["pct"] = "debt_pct_gdp"
assert set(debt) == set(rows), sorted(set(rows) ^ set(debt))
assert all(int(d["net_debt"]) <= int(d["gross_debt"]) for d in debt.values()), "net debt above gross debt"
assert "debt_pct_gdp" in debt[max(debt)], "no GFQ12 figure for the latest quarter"
print("  checked: same quarters as GFQ04, net debt within gross debt")
put(HERE / "dashboard-gov-debt" / "gfq13_debt.csv", ["quarter", *DEBT.values()],
    ([q, *(debt[q].get(c, "") for c in DEBT.values())] for q in sorted(debt)), f"{min(debt)} to {max(debt)}")
put(HERE / "dashboard-gov-debt" / "gfq04_interest.csv", ["quarter", "interest"],  # interest paid (GFQ04 D41), for the debt dashboard
    ([q, rows[q]["interest"]] for q in sorted(rows)), f"{min(rows)} to {max(rows)}")

# Eurostat gov_10a_exp: spending by function (COFOG), annual
folder = HERE / "eurostat-gov_10a_exp"
snap = sorted(folder.glob("????-??-??.csv"))[-1]
codes = sorted(folder.glob("cofog99-????-??-??.tsv"))[-1]
print(f"eurostat-gov_10a_exp: using {snap.name} and {codes.name}")
label = {}
with open(codes, encoding="utf-8") as fh:
    for line in fh:
        code, _, name = line.rstrip("\n").partition("\t")
        label[code] = name
cof = {}
UNIT = {"MIO_EUR": "eur_m", "PC_TOT": "pc_tot", "PC_GDP": "pc_gdp"}
with open(snap, encoding="utf-8-sig", newline="") as fh:
    for r in csv.DictReader(fh):
        if r["geo"] == "IE" and r["sector"] == "S13" and r["na_item"] == "TE" and r["unit"] in UNIT and r["OBS_VALUE"] != "":
            cof.setdefault((r["TIME_PERIOD"], r["cofog99"]), {})[UNIT[r["unit"]]] = r["OBS_VALUE"]
years = sorted({y for y, _ in cof})
assert years == [str(y) for y in range(int(years[0]), int(years[-1]) + 1)], years
worst = max(abs(float(cof[(y, "TOTAL")]["eur_m"]) - sum(float(cof[(y, f"GF{i:02d}")]["eur_m"]) for i in range(1, 11))) for y in years)
assert worst <= 1, f"functions differ from the total by €{worst:.1f}m"
assert all(c in label for _, c in cof), "a function code has no name"
put(HERE / "dashboard-european-general-expenditure" / "cofog_ie.csv", ["year", "code", "label", "parent", "eur_m", "pc_tot", "pc_gdp"],
    ([y, c, label[c], "" if c == "TOTAL" or len(c) == 4 else c[:4], *(cof[(y, c)].get(k, "") for k in UNIT.values())]
     for (y, c) in sorted(cof)), f"{years[0]} to {years[-1]}")
print(f"  checked: {years[0]} to {years[-1]}, ten functions against the total: largest gap €{worst:.1f}m")

# DPENDR voted expenditure by department (data.gov.ie voted-public-expenditure)
folder = HERE / "dgi-voted-public-expenditure"
snap = sorted(folder.glob("????-??-??.csv"))[-1]
print(f"dgi-voted-public-expenditure: using {snap.name}")


def amount(text):
    t = (text or "").strip().replace(",", "")
    if not t:
        return 0.0
    return -float(t[1:-1]) if t.startswith("(") else float(t)


CODE = re.compile(r"^\s*(?:[A-Za-z]{0,2}\d*[a-z]?(?:\.\d+)*)?\s*-\s*")
def clean(label):
    return CODE.sub("", label.strip()).strip().rstrip(":") or label.strip()


kinds, items, raw = {}, {}, 0.0
with open(snap, encoding="utf-8-sig", newline="") as fh:
    for r in csv.DictReader(fh):
        year, dept = r["Year"], r["Dept_Level_1"].strip()
        v = amount(r["Amount_Value"])
        raw += v
        if r["Type"].strip().lower() == "a in a":
            kinds[(year, dept, "AinA")] = kinds.get((year, dept, "AinA"), 0) + v
            continue
        kind = r["Exp_Level_2"].strip()
        if kind not in ("Pay", "Non Pay", "Pension", "Capital"):
            kind = "Non Pay"  # two 'Programme Total' rows
        kinds[(year, dept, kind)] = kinds.get((year, dept, kind), 0) + v
        l4 = r["Level_4"].strip()
        item = clean(l4 if l4 and l4 != "NULL" else r["Level_3"])
        if item.lower().startswith("sif"):
            item = "Social Insurance Fund"
        items[(year, dept, item)] = items.get((year, dept, item), 0) + v
gross, by_item = {}, {}
for (y, d, k), v in kinds.items():
    if k != "AinA":
        gross[(y, d)] = gross.get((y, d), 0) + v
for (y, d, _), v in items.items():
    by_item[(y, d)] = by_item.get((y, d), 0) + v
assert set(gross) == set(by_item) and all(abs(gross[k] - by_item[k]) < 0.5 for k in gross), "items don't add up to the kinds"
assert abs(sum(kinds.values()) - raw) < 0.5, (sum(kinds.values()), raw)
print(f"  checked: {len(gross)} department-years, items against kinds, and kinds against the databank's €{raw / 1e6:,.2f}bn in all")
put(HERE / "dashboard-gov-spending" / "dept_kind.csv", ["year", "dept", "kind", "eur_k"],
    ([*k, round(kinds[k])] for k in sorted(kinds)), f"{min(kinds)[0]} to {max(kinds)[0]}")
put(HERE / "dashboard-gov-spending" / "dept_items.csv", ["year", "dept", "item", "eur_k"],
    ([*k, round(items[k])] for k in sorted(items) if round(items[k]) != 0), f"{min(items)[0]} to {max(items)[0]}")

for path, header, data, note in OUTPUTS:
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(data)
    print(f"wrote {path.relative_to(HERE)} ({len(data)} rows, {note})")
q = max(rows)
print(f"  {q}: spending €{int(rows[q]['total']) / 1000:.2f}bn, revenue €{int(rev[q]['total_revenue']) / 1000:.2f}bn, gross debt €{int(debt[q]['gross_debt']) / 1000:.2f}bn")
