"""Load synthetic B2B CRM data into an Odoo Community database (Odoo 19+, CRM app installed).

The retail chain also sells to businesses (restaurants, hotels, offices, schools...) through
regional B2B teams. This script creates, through the JSON-2 API:

  - 6 sales teams (one per region) and 6 salespeople
  - 12 CRM tags, one per store ("S04 Nueva Cordoba"): the store that serves the account
  - 7 industry tags for companies and 2 extra lost reasons
  - 150 business customers in the stores' cities
  - ~700 opportunities opened between Jan 2025 and Nov 2026: won, lost, and still open

Usage (with ODOO_URL, ODOO_DB, ODOO_API_KEY set, see odoo_client.py):
    python seed_odoo_crm.py                      # uses ../data/stores/stores.csv
    python seed_odoo_crm.py --stores path/to/stores.csv
Run it once on an empty database; it stops if opportunities already exist.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from odoo_client import OdooClient, OdooError

SEED = 7
FIRST_OPEN = date(2025, 1, 2)
LAST_OPEN = date(2026, 11, 28)
AS_OF = date(2026, 11, 30)  # same last day as the sales data

INDUSTRIES = {
    # industry: (count, median monthly contract USD, base win rate, main category of interest)
    "Restaurant": (34, 4000, 0.45, "Beverages"),
    "Hotel": (16, 8500, 0.38, "Household"),
    "Cafe": (24, 1500, 0.52, "Dairy"),
    "Office": (28, 2500, 0.40, "Snacks"),
    "School": (14, 3000, 0.35, "Snacks"),
    "Gym": (16, 1200, 0.48, "Beverages"),
    "Catering": (18, 6000, 0.42, "Dairy"),
}
REGION_WIN_ADJ = {"AMBA": 0.0, "Centro": 0.08, "Cuyo": 0.02, "NOA": -0.03, "Patagonia": 0.05, "Costa": -0.08}
NAME_A = ["Andes", "Pampa", "Sierra", "Rio", "Sol", "Norte", "Austral", "Plaza", "Central", "Puerto", "Alto", "Valle",
          "Costa", "Delta", "Lago", "Cumbre", "Parana", "Aconcagua", "Mistral", "Ombu"]
NAME_B = {"Restaurant": ["Bodegon", "Parrilla", "Cantina", "Bistro"], "Hotel": ["Hotel", "Suites", "Posada"],
          "Cafe": ["Cafe", "Coffee Bar", "Confiteria"], "Office": ["Consulting", "Tech", "Logistics", "Partners"],
          "School": ["School", "Institute", "College"], "Gym": ["Fitness", "Gym", "Sports Club"],
          "Catering": ["Catering", "Eventos", "Banquetes"]}
SALESPEOPLE = {"AMBA": "Lucia Fernandez", "Centro": "Martin Gomez", "Cuyo": "Valentina Rossi",
               "NOA": "Joaquin Paz", "Patagonia": "Camila Ortiz", "Costa": "Tomas Herrera"}
EXTRA_LOST_REASONS = ["Chose a competitor", "No budget this year"]
OPEN_STAGE_NAMES = ("New", "Qualified", "Proposition")
LOST_WEIGHTS = {"Too expensive": 0.35, "Chose a competitor": 0.30, "Not enough stock": 0.10,
                "No budget this year": 0.20, "We don't have people/skills": 0.05}


def dt(d: date, hour: int = 10) -> str:
    return datetime(d.year, d.month, d.day, hour).strftime("%Y-%m-%d %H:%M:%S")


def by_name(client: OdooClient, model: str, domain=None) -> dict[str, int]:
    return {r["name"]: r["id"] for r in client.search_read(model, domain or [], ["name"])}


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stores", default=str(Path(__file__).resolve().parent.parent / "data/stores/stores.csv"))
    args = ap.parse_args()
    rng = np.random.default_rng(SEED)
    odoo = OdooClient()

    if odoo.call("crm.lead", "search_count", domain=[["active", "in", [True, False]]]):
        raise OdooError("This database already has opportunities. Use a fresh database for the demo.")

    # Fail before creating anything if the CRM app is not in its default configuration
    stages = {s["name"]: s for s in odoo.search_read("crm.stage", [], ["name", "is_won", "sequence"])}
    existing_reasons = set(by_name(odoo, "crm.lost.reason"))
    missing_stages = [n for n in OPEN_STAGE_NAMES if n not in stages]
    missing_reasons = [n for n in LOST_WEIGHTS if n not in existing_reasons | set(EXTRA_LOST_REASONS)]
    has_won_stage = any(s["is_won"] for s in stages.values())
    if missing_stages or missing_reasons or not has_won_stage:
        raise OdooError(f"Odoo CRM is missing stages {missing_stages}, lost reasons {missing_reasons} "
                        f"or a won stage (present: {has_won_stage}). Install the CRM app with its default data.")

    with open(args.stores, newline="", encoding="utf-8") as fh:
        stores = list(csv.DictReader(fh))
    regions = sorted({s["region"] for s in stores})
    country_ar = odoo.search_read("res.country", [["code", "=", "AR"]], ["id"])[0]["id"]

    # Salespeople and one B2B team per region
    users = {}
    for region in regions:
        name = SALESPEOPLE[region]
        login = name.lower().replace(" ", ".") + "@retail-demo.example"
        users[region] = odoo.create("res.users", [{"name": name, "login": login, "email": login}])[0]
    teams = {}
    for region in regions:
        teams[region] = odoo.create("crm.team", [{
            "name": f"B2B {region}", "user_id": users[region], "member_ids": [[6, 0, [users[region]]]],
        }])[0]

    # Store tags on opportunities, industry tags on companies, extra lost reasons
    store_tag = dict(zip([s["store_id"] for s in stores],
                         odoo.create("crm.tag", [{"name": f"{s['store_id']} {s['store_name']}"} for s in stores])))
    industry_tag = dict(zip(INDUSTRIES, odoo.create("res.partner.category", [{"name": i} for i in INDUSTRIES])))
    odoo.create("crm.lost.reason", [{"name": n} for n in EXTRA_LOST_REASONS])
    lost_reasons = by_name(odoo, "crm.lost.reason")
    won_stage = next(s["id"] for s in stages.values() if s["is_won"])
    open_stages = [stages[n]["id"] for n in OPEN_STAGE_NAMES]
    open_prob = {open_stages[0]: 10.0, open_stages[1]: 30.0, open_stages[2]: 60.0}

    # Business customers, each served by one store
    companies, used = [], set()
    for industry, (count, *_rest) in INDUSTRIES.items():
        for _ in range(count):
            store = stores[int(rng.integers(len(stores)))]
            while True:
                name = f"{rng.choice(NAME_A)} {rng.choice(NAME_B[industry])} {store['city'].split()[0]}"
                if name not in used:
                    used.add(name)
                    break
            companies.append({"name": name, "industry": industry, "store": store})
    partner_ids = odoo.create("res.partner", [{
        "name": c["name"], "is_company": True, "city": c["store"]["city"], "country_id": country_ar,
        "category_id": [[6, 0, [industry_tag[c["industry"]]]]],
        "email": c["name"].lower().replace(" ", ".") + "@example.com",
    } for c in companies])
    for c, pid in zip(companies, partner_ids):
        c["id"] = pid

    # Opportunities
    days = (LAST_OPEN - FIRST_OPEN).days
    n_opps = 700
    lead_vals, counts = [], {"won": 0, "lost": 0, "open": 0}
    for _ in range(n_opps):
        c = companies[int(rng.integers(len(companies)))]
        _, median_value, base_win, focus = INDUSTRIES[c["industry"]]
        region = c["store"]["region"]
        opened = FIRST_OPEN + timedelta(days=int(rng.integers(days + 1)))
        cycle = int(rng.gamma(3.0, 14.0)) + 7            # days until a decision, mean ~49
        expected_close = opened + timedelta(days=int(cycle * rng.uniform(0.7, 1.1)))
        value = round(float(median_value * rng.lognormal(0, 0.45)), -1)
        category = focus if rng.random() < 0.6 else str(
            rng.choice(["Beverages", "Snacks", "Dairy", "Household", "Personal Care"]))
        vals = {
            "name": f"{c['name']}: {category} monthly supply",
            "type": "opportunity",
            "partner_id": c["id"],
            "team_id": teams[region],
            "user_id": users[region],
            "tag_ids": [[6, 0, [store_tag[c["store"]["store_id"]]]]],
            "expected_revenue": value,
            "date_open": dt(opened),
            "date_deadline": expected_close.isoformat(),
        }
        decided = opened + timedelta(days=cycle)
        if decided <= AS_OF:
            # Bigger deals are a little harder to win
            p_win = base_win + REGION_WIN_ADJ[region] - 0.04 * np.log(value / median_value)
            if rng.random() < p_win:
                vals.update(stage_id=won_stage, probability=100.0, date_closed=dt(decided, 16))
                counts["won"] += 1
            else:
                reason = rng.choice(list(LOST_WEIGHTS), p=list(LOST_WEIGHTS.values()))
                vals.update(stage_id=int(rng.choice(open_stages, p=[0.25, 0.45, 0.30])), probability=0.0,
                            active=False, lost_reason_id=lost_reasons[reason], date_closed=dt(decided, 16))
                counts["lost"] += 1
        else:
            age = (AS_OF - opened).days
            stage = open_stages[0] if age < 14 else open_stages[1] if age < 35 else open_stages[2]
            vals.update(stage_id=stage, probability=open_prob[stage])
            counts["open"] += 1
        lead_vals.append(vals)

    for k in range(0, len(lead_vals), 200):
        odoo.create("crm.lead", lead_vals[k:k + 200])

    print(f"Created {len(users)} salespeople, {len(teams)} teams, {len(store_tag)} store tags, "
          f"{len(companies)} companies and {n_opps} opportunities "
          f"({counts['won']} won, {counts['lost']} lost, {counts['open']} open) in {odoo.url} / {odoo.db}")


def main():
    try:
        run()
    except OdooError as exc:
        raise SystemExit(f"error: {exc}") from exc


if __name__ == "__main__":
    main()
