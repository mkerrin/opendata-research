"""Cut TII's charging feeds, the CSO count and the home price into the EV chargers dashboard's data files.

(ESB's own site list and price plans are cut by dashboard-esb-ev-charges/make_esb_ev_charges_data.py for dashboard-esb-ev-charges.)

Run from anywhere:  python3 -I data/energy-prices/dashboard-ev-chargers/make_ev_chargers_data.py

Writes into dashboard-ev-chargers/:
  cso_counties.csv  county, locations, evses, fast_evses
              All operators' public charging in Ireland by county (and "Ireland" total) from CSO PCIEV03, latest
              snapshot: counts at the end of December 2025. County names without "Co. " to match sites.csv.
  tii_locations.csv  operator, idro_id, country, name, address, city, lat, lon, evses, connectors, dc_evses,
              max_kw, kw_unknown, tariff_ids, county, fast_evses, unknown_evses
              Every participating operator's public charging locations (Ireland and Northern Ireland) from TII's DXP
              feed, latest tii-dxp-ocpi/connectors-*.csv (flattened by make_tii_dxp.py). One row per location (unique
              by idro_id + location id). evses = charging points, dc_evses = those with a DC connector, max_kw =
              the location's most powerful connector (blank when the operator gives no power), kw_unknown = number of
              connectors with no power given. tariff_ids = the location's tariffs (';'-joined), keys of tii_tariffs.csv.
              county = the county the location's coordinates fall in (Tailte Éireann 2019 boundaries, generalised 20 m,
              from the population topic; a point just off the generalised coast goes to the nearest county within
              2 km), without "Co.", as in sites.csv. fast_evses = charging points with a connector of AC above 22 kW
              or DC of 50 kW and above (the CSO's PCIEV03 definition); unknown_evses = charging points with no
              power given on any connector (EZO, InstaVolt, Blink).
  tii_tariffs.csv  tariff_id, idro_id, kwh_min, kwh_max, start_fee, vat, text, connectors, locations
              Each tariff's ad-hoc price (no account) from TII's DXP tariffs feed, latest tii-dxp-tariffs/tariffs-*.csv
              (flattened by make_tii_tariffs.py), for the tariffs the locations above use. kwh_min / kwh_max = lowest
              and highest price per kWh that can apply at the start of a session (time-of-day and day-of-week
              variants; elements whose date range has ended are dropped), start_fee = flat fee per session (blank if
              none). All in euro including VAT: where the feed gives a VAT rate the price is net and the VAT is added
              here; where it gives none the price is taken as already including VAT, except for the operators in
              NET_OF_VAT. ESB's feed prices matched its website prices including VAT until 2026-12-09; from then
              (over 50 kW) and 2026-12-16/17 (its other two tariffs) they are exactly the website prices / 1.09, with
              VAT still blank, so ESB's get 9% added and are checked against the esb.ie Pay at the charger prices.
              vat = 'added' or 'included'. Overstay and time charges are left out.
  meta.csv    key, value   dates: cso_period, tii_downloaded and tii_updated (newest location update in the feed),
              tariffs_downloaded and tariffs_updated (newest tariff update).

Checks before writing: both tax columns of the home price for every half-year; the CSO counties add up to its
Ireland total for each count; every TII location on the island of Ireland (lat 51.3-55.5, lon -10.7 to -5.3), in a
county and with at least one charging point; every tariff a location uses is in the tariffs file; ESB's feed prices
with 9% VAT added equal esb.ie's Pay at the charger prices (else NET_OF_VAT is wrong); every price per kWh 0-1.50 and
every session fee under 5 euro.
"""

import csv
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # data/energy-prices/: this script lives in its dashboard folder
OUT = HERE / "dashboard-ev-chargers"
CSO = HERE / "cso-PCIEV03"
TII = HERE / "tii-dxp-ocpi"
TARIFFS = HERE / "tii-dxp-tariffs"
BAND = "KWH2500-4999"
BOUNDS = HERE.parent / "population" / "dgi-counties-national-statutory-boundaries-2019-generalised-20m"


# WGS84 latitude/longitude to Irish Transverse Mercator (EPSG:2157), the boundaries' coordinates (GRS80; ETRS89 and
# WGS84 differ by under a metre here). Transverse Mercator series (Snyder); Dublin GPO comes out within 5 m.
def to_itm(lat, lon):
    a = 6378137.0; f = 1 / 298.257222101; e2 = 2 * f - f * f; ep2 = e2 / (1 - e2)
    k0, la0, lo0, FE, FN = 0.99982, math.radians(53.5), math.radians(-8), 600000.0, 750000.0
    def M(p):
        return a * ((1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * p - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * math.sin(2 * p)
                    + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * math.sin(4 * p) - (35 * e2**3 / 3072) * math.sin(6 * p))
    p, l = math.radians(lat), math.radians(lon)
    N = a / math.sqrt(1 - e2 * math.sin(p)**2); T = math.tan(p)**2; C = ep2 * math.cos(p)**2; A = (l - lo0) * math.cos(p)
    x = FE + k0 * N * (A + (1 - T + C) * A**3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * A**5 / 120)
    y = FN + k0 * (M(p) - M(la0) + N * math.tan(p) * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A**4 / 24 + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * A**6 / 720))
    return x, y


def county_finder():
    """Return a function mapping (lat, lon) to a county name, or "" if the point is more than 2 km from any county."""
    f = sorted(BOUNDS.glob("????-??-??.geojson"))[-1]
    print(f"{BOUNDS.name}: using {f.name}")
    polys = []
    for ft in json.load(open(f, encoding="utf-8"))["features"]:
        g = ft["geometry"]
        rings = [r for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]) for r in poly]
        xs = [x for r in rings for x, _ in r]
        ys = [y for r in rings for _, y in r]
        polys.append((ft["properties"]["ENGLISH"].title(), rings, (min(xs), min(ys), max(xs), max(ys))))

    def inside(x, y, rings):
        c = False
        for r in rings:  # even-odd over every ring, so holes count as outside
            for (x1, y1), (x2, y2) in zip(r, r[1:]):
                if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                    c = not c
        return c

    def dist(x, y, rings):
        best = math.inf
        for r in rings:
            for (x1, y1), (x2, y2) in zip(r, r[1:]):
                dx, dy = x2 - x1, y2 - y1
                t = 0 if dx == dy == 0 else max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
                best = min(best, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
        return best

    def find(lat, lon):
        x, y = to_itm(lat, lon)
        for name, rings, (x0, y0, x1, y1) in polys:
            if x0 <= x <= x1 and y0 <= y <= y1 and inside(x, y, rings):
                return name
        near = [(dist(x, y, rings), name) for name, rings, (x0, y0, x1, y1) in polys
                if x0 - 2000 <= x <= x1 + 2000 and y0 - 2000 <= y <= y1 + 2000]
        near = [n for n in near if n[0] <= 2000]
        return min(near)[1] if near else ""
    return find


def latest(folder: Path) -> Path:
    f = sorted(folder.glob("????-??-??.csv"))[-1]
    print(f"{folder.name}: using {f.name}")
    return f


def write(name, header, rows):
    with open(OUT / name, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    print(f"wrote {OUT.name}/{name} ({len(rows)} rows)")






def main():
    OUT.mkdir(exist_ok=True)
    home = []
    with open(latest(HERE / "eurostat-nrg_pc_204"), encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if (r["geo"] == "IE" and r["nrg_cons"] == BAND and r["tax"] in ("I_TAX", "X_TAX")
                    and r["currency"] == "EUR" and r["TIME_PERIOD"] >= "2021" and r["OBS_VALUE"]):
                home.append((r["TIME_PERIOD"], r["tax"], r["OBS_VALUE"]))
    assert len(home) == 2 * len({h[0] for h in home}), "a half-year lacks one of I_TAX / X_TAX"
    write("home.csv", ["period", "tax", "eur_kwh"], sorted(home))

    stat = {"Electric charging locations": "locations", "Electric charging points (EVSEs)": "evses",
            "Fast electric charging points (EVSEs)": "fast_evses"}
    cso = {}
    with open(latest(CSO), encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["Statistic Label"] in stat:
                cso.setdefault(r["County"].removeprefix("Co. "), {})[stat[r["Statistic Label"]]] = r["VALUE"]
    cso_year = next(iter(json.loads((CSO / "source.json").read_text())["snapshots"][-1:]))["latest_period"]
    for k in ("locations", "evses", "fast_evses"):
        parts = sum(int(v[k]) for c, v in cso.items() if c != "Ireland")
        assert parts == int(cso["Ireland"][k]), f"CSO counties' {k} add up to {parts}, not {cso['Ireland'][k]}"
    write("cso_counties.csv", ["county", "locations", "evses", "fast_evses"],
          sorted([[c, v["locations"], v["evses"], v["fast_evses"]] for c, v in cso.items()], key=lambda r: -int(r[1])))

    tf = sorted(TII.glob("connectors-????-??-??.csv"))[-1]
    print(f"{TII.name}: using {tf.name}")
    county = county_finder()
    locs = {}
    with open(tf, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            key = (r["idro_id"], r["location_id"])
            l = locs.setdefault(key, {"r": r, "evses": set(), "dc": set(), "conn": 0, "kw": 0.0, "unk": 0, "tar": set(),
                                     "fast": set(), "known": set()})
            l["tar"].update(t for t in r["tariff_ids"].split(";") if t)
            l["evses"].add(r["evse_id"])
            if r["power_type"] == "DC":
                l["dc"].add(r["evse_id"])
            l["conn"] += 1
            if r["max_kw"]:
                l["known"].add(r["evse_id"])
                kwv = float(r["max_kw"])
                if (r["power_type"] == "DC" and kwv >= 50) or (r["power_type"] != "DC" and kwv > 22):
                    l["fast"].add(r["evse_id"])
            if r["max_kw"]:
                l["kw"] = max(l["kw"], float(r["max_kw"]))
            else:
                l["unk"] += 1
    tii = [(l["r"]["operator"], l["r"]["idro_id"], l["r"]["country_code"], l["r"]["location_name"], l["r"]["address"],
            l["r"]["city"], l["r"]["lat"], l["r"]["lon"], len(l["evses"]), l["conn"], len(l["dc"]),
            f"{l['kw']:g}" if l["kw"] else "", l["unk"], ";".join(sorted(l["tar"])),
            county(float(l["r"]["lat"]), float(l["r"]["lon"])), len(l["fast"]), len(l["evses"] - l["known"]))
           for l in locs.values()]
    nowhere = [t[3] for t in tii if not t[-3]]
    assert not nowhere, f"locations in no county: {nowhere[:5]}"
    off = [t[3] for t in tii if not (51.3 <= float(t[6]) <= 55.5 and -10.7 <= float(t[7]) <= -5.3) or t[8] < 1]
    assert not off, f"locations off the island or with no charging points: {off[:5]}"
    write("tii_locations.csv", ["operator", "idro_id", "country", "name", "address", "city", "lat", "lon", "evses",
                                "connectors", "dc_evses", "max_kw", "kw_unknown", "tariff_ids", "county", "fast_evses",
                                "unknown_evses"], tii)
    tii_updated = max(l["r"]["location_updated"] for l in locs.values())[:10]

    # Tariffs: the price per kWh (and any session fee) that can apply when a session starts, in euro incl. VAT.
    xf = sorted(TARIFFS.glob("tariffs-????-??-??.csv"))[-1]
    print(f"{TARIFFS.name}: using {xf.name}")
    day = xf.stem[8:]
    used = {}
    for l in locs.values():
        for t in l["tar"]:
            u = used.setdefault(t, {"conn": 0, "locs": 0})
            u["locs"] += 1
    with open(tf, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            for t in r["tariff_ids"].split(";"):
                if t:
                    used[t]["conn"] += 1
    # Operators whose feed prices are net of VAT although the feed gives no VAT rate: idro_id -> VAT %.
    NET_OF_VAT = {"IE-ESB": 9}
    tar = {}
    with open(xf, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if (r["end_date"] and r["end_date"][:10] <= day) or (r["start_date"] and r["start_date"][:10] > day):
                continue  # element no longer (or not yet) in force on the download day
            t = tar.setdefault(r["tariff_id"], {"idro": r["idro_id"], "text": r["tariff_text"], "kwh": [], "fee": [], "vat": set()})
            if r["min_duration_min"] not in ("", "0"):
                continue  # applies only later in a session (overstay, time charges)
            vat = r["vat"] or NET_OF_VAT.get(r["idro_id"], "")
            v = float(r["price"]) * (1 + float(vat) / 100 if vat != "" else 1)
            t["vat"].add("added" if vat != "" else "included")
            if r["component_type"] == "ENERGY":
                t["kwh"].append(v)
            elif r["component_type"] == "FLAT" and v > 0:
                t["fee"].append(v)
    # Check the ESB assumption: its ad hoc tariffs, VAT added, should equal esb.ie's Pay at the charger prices.
    pf = sorted((HERE / "esb-ecars-price-plans").glob("prices-????-??-??.csv"))[-1]
    site = {float(r["price_kwh"]) for r in csv.DictReader(open(pf, encoding="utf-8", newline=""))
            if r["territory"] == "RoI" and r["plan"] == "Pay at the charger"}
    feed = {round(k, 2) for t in tar.values() if t["idro"] == "IE-ESB" for k in t["kwh"]}
    print(f"  ESB ad hoc kWh prices, VAT added: {sorted(feed)}; esb.ie Pay at the charger ({pf.name}): {sorted(site)}")
    assert feed and feed <= site, "ESB feed prices with VAT added don't match esb.ie: check NET_OF_VAT"
    rows = []
    for tid, u in used.items():
        t = tar.get(tid)
        assert t is not None, f"tariff {tid} is used by a location but missing from the tariffs file"
        k = t["kwh"] or [0.0]  # tariffs with no energy price are free to charge
        rows.append([tid, t["idro"], f"{min(k):.4f}", f"{max(k):.4f}", f"{max(t['fee']):.2f}" if t["fee"] else "",
                     "/".join(sorted(t["vat"])) or "included", t["text"], u["conn"], u["locs"]])
    assert all(0 <= float(r[2]) <= float(r[3]) <= 1.50 for r in rows), "a price per kWh is outside 0-1.50"
    assert all(r[4] == "" or float(r[4]) < 5 for r in rows), "a session fee is 5 euro or more"
    write("tii_tariffs.csv", ["tariff_id", "idro_id", "kwh_min", "kwh_max", "start_fee", "vat", "text", "connectors",
                              "locations"], sorted(rows, key=lambda r: (r[1], r[3], r[0])))  # tariff id breaks ties, so the order is the same every run
    print(f"  {len(rows)} tariffs; locations without a tariff: {sum(1 for l in locs.values() if not l['tar'])}")
    print(f"  checked: CSO {cso_year} {int(cso['Ireland']['locations']):,} locations (counties add up); TII "
          f"{len(tii):,} locations, {sum(t[8] for t in tii):,} charging points from {len({t[1] for t in tii})} operators, "
          f"all in a county; ad hoc prices EUR {min(float(r[2]) for r in rows):.2f}-{max(float(r[3]) for r in rows):.2f} per kWh")
    tariffs_updated = max(r["tariff_updated"] for r in csv.DictReader(open(xf, encoding="utf-8", newline="")))[:10]

    write("meta.csv", ["key", "value"], [("cso_period", cso_year), ("tii_downloaded", tf.stem[11:]),
                                        ("tii_updated", tii_updated), ("tariffs_downloaded", day),
                                        ("tariffs_updated", tariffs_updated)])


if __name__ == "__main__":
    main()
