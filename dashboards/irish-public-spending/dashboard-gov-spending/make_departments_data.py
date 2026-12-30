"""Cut the voted spending of every department for dashboard-gov-spending.

    python3 -I data/irish-public-spending/dashboard-gov-spending/make_departments_data.py

Source: Voted public expenditure, the databank of the Department of Public Expenditure, Infrastructure, Public Service Reform
and Digitalisation (data.gov.ie), CC BY 4.0. Amounts are in € thousand, as in the source, where "(28)" is minus 28.

Writes, beside this script (for #departments, #department, #programmes and #subheads):

voted_departments.csv  (year, department, vote, programme, subhead, kind, eur_k)  one row per year, vote, programme, subhead
                       and kind (Pay, Non Pay, Pension, Capital, or AinA = appropriations-in-aid, negative). department
                       is the 2026 name of the department that carries on the work (LINEAGE below); codes are removed
                       from programme and subhead names; amounts that round to zero are left out.
dept_names.csv         (year, department, name_then)  what each department was called in each year

datasets_catalogue.csv, which the page also reads, is written by hand from the searches logged in ../notes.org.

Checks, before anything is written: every department has spending in the latest year (so no earlier name is unmapped),
and each year's amounts equal the databank's to within rounding. dept_kind.csv, which make_spending_data.py cuts from the
same databank, must agree with these totals too when both use the same snapshot.
"""
import csv
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the topic folder (this script lives in its dashboard folder)
OUT = HERE / "dashboard-gov-spending"
VOTED = "dgi-voted-public-expenditure"
CODE = re.compile(r"^\s*(?:[A-Za-z]{0,2}\d*[a-z]?(?:\.\d+)*)?\s*-\s*")

# Earlier department names -> the 2026 name of the department that carries on its main functions.
LINEAGE = {
    "Education & Skills Group": "Education And Youth",
    "Education": "Education And Youth",
    "Environment, Climate and Communications Group": "Climate, Energy And The Environment",
    "Environment, Climate And Communications": "Climate, Energy And The Environment",
    "Agriculture, Food and the Marine Group": "Agriculture, Food And The Marine",
    "Transport Group": "Transport",
    "Business, Enterprise & Innovation Group": "Enterprise, Tourism And Employment",
    "Enterprise, Trade And Employment": "Enterprise, Tourism And Employment",
    "Tourism, Culture, Arts, Gaeltacht, Sport and Media Group": "Culture, Communications And Sport",
    "Tourism, Culture, Arts, Gaeltacht, Sport And Media Group": "Culture, Communications And Sport",
    "Employment Affairs & Social Protection Group": "Social Protection",
    "Rural & Community Development Group": "Rural And Community Development And The Gaeltacht",
    "Rural & Community Development": "Rural And Community Development And The Gaeltacht",
    "Public Expenditure and Reform Group": "Public Expenditure, Infrastructure, Public Service Reform And Digitalisation Group",
    "Public Expenditure And Reform Group": "Public Expenditure, Infrastructure, Public Service Reform And Digitalisation Group",
    "Public Expenditure, National Development Plan Delivery And Reform Group": "Public Expenditure, Infrastructure, Public Service Reform And Digitalisation Group",
    "Children and Youth Affairs Group": "Children, Disability And Equality Group",
    "Children, Equality, Disability, Integration And Youth": "Children, Disability And Equality Group",
    "Justice Group": "Justice, Home Affairs And Migration Group",
    "Foreign Affairs Group": "Foreign Affairs And Trade Group",
}


def num(s):
    """'2,478' -> 2478.0; '(28)' -> -28.0 (appropriations-in-aid are written as bracketed negatives)."""
    s = (s or "").replace(",", "").strip()
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    try:
        return float(s)
    except ValueError:
        return 0.0


def clean(s):
    return re.sub(r"\s+", " ", (s or "").strip())


def main():
    src = sorted((HERE / VOTED).glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].csv"))[-1]
    print(f"{VOTED}: using {src.name}")
    agg, raw = {}, {}
    for x in csv.DictReader(open(src, encoding="utf-8-sig")):
        then = clean(x["Dept_Level_1"])
        dept = LINEAGE.get(then, then)
        aina = x["Type"].strip().lower() == "a in a"
        prog = "Appropriations-in-aid" if aina else CODE.sub("", clean(x["Level_3"])) or clean(x["Dept_Level_2"])
        l4 = clean(x["Level_4"])
        sub = CODE.sub("", l4 if l4 and l4 != "NULL" else prog)
        prog, sub = (re.sub(r"\bSif\b", "Social Insurance Fund", t.rstrip(": ").strip()) for t in (prog, sub))
        if prog.lower().startswith("social insurance fund -"):
            prog = "Social Insurance Fund"
            sub = "Social Insurance Fund payments" if sub.lower() in ("expenditure", "social insurance fund - expenditure") else sub
        kind = "AinA" if aina else (clean(x["Exp_Level_2"]) or "Non Pay")
        k = (x["Year"].strip(), dept, then, clean(x["Dept_Level_2"]), prog, sub, kind)
        agg[k] = agg.get(k, 0.0) + num(x["Amount_Value"])
        raw[k[0]] = raw.get(k[0], 0.0) + num(x["Amount_Value"])
    rows = [[*k, round(v)] for k, v in sorted(agg.items()) if abs(v) >= 0.5]
    names = sorted({(r[0], r[1], r[2]) for r in rows})

    last = max(raw)
    unmapped = sorted({r[1] for r in rows} - {r[1] for r in rows if r[0] == last})
    assert not unmapped, f"departments with no {last} spending (add them to LINEAGE): {unmapped}"
    worst = 0.0
    for y in raw:
        n = sum(1 for k in agg if k[0] == y)
        gap = abs(sum(r[-1] for r in rows if r[0] == y) - raw[y])
        assert gap <= 0.5 * n, (y, gap)
        worst = max(worst, gap)
    kinds = OUT / "dept_kind.csv"
    if kinds.exists():
        other = {}
        for r in csv.DictReader(open(kinds)):
            other[r["year"]] = other.get(r["year"], 0) + int(r["eur_k"])
        for y in set(other) & set(raw):
            assert abs(other[y] - raw[y]) < 100, f"{y}: dept_kind.csv has €{other[y]:,}k, the databank €{raw[y]:,.0f}k (run make_spending_data.py first)"
    print(f"checked: {len(raw)} years ({min(raw)} to {last}); largest gap to the databank's yearly total €{worst:.0f}k")

    for fn, header, data in (("dept_names.csv", ["year", "department", "name_then"], names),
                             ("voted_departments.csv", ["year", "department", "vote", "programme", "subhead", "kind", "eur_k"], [r[:2] + r[3:] for r in rows])):
        with open(OUT / fn, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(data)
        print(f"wrote {OUT.name}/{fn} ({len(data)} rows)")
    print(f"  {last}: gross €{sum(r[-1] for r in rows if r[0] == last and r[-2] != 'AinA') / 1e6:.2f}bn across {len({r[1] for r in rows if r[0] == last})} departments")


if __name__ == "__main__":
    main()
