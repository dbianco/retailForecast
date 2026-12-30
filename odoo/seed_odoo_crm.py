"""Load synthetic B2B CRM data into an Odoo Community database (Odoo 19+, CRM app installed).

The retail chain also sells to businesses (restaurants, hotels, offices, schools...) through
regional B2B teams. This script creates, through the JSON-2 API:

  - 6 sales teams (one per region) and 6 salespeople
  - 12 CRM tags, one per store ("S04 Nueva Cordoba"): the store that serves the account
  - 7 industry tags for companies and 2 extra lost reasons
  - 150 business customers in the stores' cities
  - ~700 opportunities opened between Jan 2025 and Nov 2026: won, lost, and still open

It also creates three manual custom fields on crm.lead and one inherited form view, with no
custom module (F5, ensure_b2b_fields): x_b2b_category (selection of the 5 product categories),
x_contract_start and x_contract_end (dates; an empty end means an ongoing contract). They appear in
a "B2B contract" group on the opportunity form.

Usage (with ODOO_URL, ODOO_DB, ODOO_API_KEY set, see odoo_client.py):
    python seed_odoo_crm.py                      # uses ../data/stores/stores.csv
    python seed_odoo_crm.py --stores path/to/stores.csv
    python seed_odoo_crm.py --fields-only        # only create the B2B fields and view (idempotent)
Run it once on an empty database; it stops if opportunities already exist. --fields-only is the
rollout path for a database seeded before F5: it does not check for opportunities and writes no
records other than the field and view definitions.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from odoo_client import OdooClient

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
LOST_WEIGHTS = {"Too expensive": 0.35, "Chose a competitor": 0.30, "Not enough stock": 0.10,
                "No budget this year": 0.20, "We don't have people/skills": 0.05}


def dt(d: date, hour: int = 10) -> str:
    return datetime(d.year, d.month, d.day, hour).strftime("%Y-%m-%d %H:%M:%S")


B2B_CATEGORIES = ["Beverages", "Snacks", "Dairy", "Household", "Personal Care"]  # = dim_product.category
B2B_FIELDS = {
    "x_b2b_category": {"ttype": "selection", "field_description": "Product category",
                       "selection_ids": [[0, 0, {"value": c, "name": c, "sequence": i}]
                                         for i, c in enumerate(B2B_CATEGORIES, start=1)]},
    "x_contract_start": {"ttype": "date", "field_description": "Contract start"},
    "x_contract_end": {"ttype": "date", "field_description": "Contract end",
                       "help": "Last delivery day. Leave empty for an ongoing contract."},
}
B2B_VIEW_NAME = "crm.lead.form.b2b.contract"
# Inherits crm.crm_lead_view_form: a "B2B contract" group right after the title area that holds the
# expected revenue. The xpath is checked against Odoo 19 in quickstart V-O1 (operator).
B2B_VIEW_ARCH = """<data>
  <xpath expr="//sheet/group[1]" position="before">
    <group string="B2B contract" name="b2b_contract">
      <field name="x_b2b_category"/>
      <field name="x_contract_start"/>
      <field name="x_contract_end"/>
    </group>
  </xpath>
</data>"""


def ensure_b2b_fields(odoo) -> dict[str, int]:
    """Create the missing B2B custom fields on crm.lead and the inherited form view; return their ids
    (keys: the field names and "view"). Idempotent: fields are looked up by model and name, the view
    by name, and only what is missing is created. An installed view whose arch differs from
    B2B_VIEW_ARCH (ignoring whitespace) gets the current arch written, so a fixed xpath takes effect
    on a re-run against the same database."""
    existing = {r["name"]: r["id"] for r in odoo.search_read(
        "ir.model.fields", [["model", "=", "crm.lead"], ["name", "in", list(B2B_FIELDS)]], ["name"])}
    missing = [name for name in B2B_FIELDS if name not in existing]
    if missing:
        model_id = odoo.search_read("ir.model", [["model", "=", "crm.lead"]], ["id"])[0]["id"]
        new_ids = odoo.create("ir.model.fields", [
            {"name": name, "model_id": model_id, "state": "manual", **B2B_FIELDS[name]} for name in missing])
        existing.update(zip(missing, new_ids))
    ids = {name: existing[name] for name in B2B_FIELDS}

    views = odoo.search_read("ir.ui.view", [["name", "=", B2B_VIEW_NAME]], ["id", "arch"])
    if views:
        ids["view"] = views[0]["id"]
        if "".join((views[0].get("arch") or "").split()) != "".join(B2B_VIEW_ARCH.split()):
            odoo.call("ir.ui.view", "write", ids=[ids["view"]], vals={"arch": B2B_VIEW_ARCH})
    else:
        parent = odoo.search_read("ir.model.data", [["module", "=", "crm"], ["name", "=", "crm_lead_view_form"]],
                                  ["res_id"])[0]["res_id"]
        ids["view"] = odoo.create("ir.ui.view", [{
            "name": B2B_VIEW_NAME, "model": "crm.lead", "type": "form", "inherit_id": parent,
            "arch": B2B_VIEW_ARCH,
        }])[0]
    return ids


def by_name(client: OdooClient, model: str, domain=None) -> dict[str, int]:
    return {r["name"]: r["id"] for r in client.search_read(model, domain or [], ["name"])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stores", default=str(Path(__file__).resolve().parent.parent / "data/stores/stores.csv"))
    ap.add_argument("--fields-only", action="store_true",
                    help="only create the B2B custom fields and form view on crm.lead, then exit")
    args = ap.parse_args()
    rng = np.random.default_rng(SEED)
    odoo = OdooClient()

    if args.fields_only:
        ids = ensure_b2b_fields(odoo)
        print(f"B2B fields on crm.lead: {', '.join(f'{k} (id {v})' for k, v in ids.items() if k != 'view')}; "
              f"view {B2B_VIEW_NAME} (id {ids['view']}) in {odoo.url} / {odoo.db}")
        return

    if odoo.call("crm.lead", "search_count", domain=[["active", "in", [True, False]]]):
        raise SystemExit("This database already has opportunities. Use a fresh database for the demo.")

    stores = list(csv.DictReader(open(args.stores)))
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
    stages = {s["name"]: s for s in odoo.search_read("crm.stage", [], ["name", "is_won", "sequence"])}
    won_stage = next(s["id"] for s in stages.values() if s["is_won"])
    open_stages = [stages[n]["id"] for n in ("New", "Qualified", "Proposition")]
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
    for i in range(n_opps):
        c = companies[int(rng.integers(len(companies)))]
        _, median_value, base_win, focus = INDUSTRIES[c["industry"]]
        region = c["store"]["region"]
        opened = FIRST_OPEN + timedelta(days=int(rng.integers(days + 1)))
        cycle = int(rng.gamma(3.0, 14.0)) + 7            # days until a decision, mean ~49
        expected_close = opened + timedelta(days=int(cycle * rng.uniform(0.7, 1.1)))
        value = round(float(median_value * rng.lognormal(0, 0.45)), -1)
        category = focus if rng.random() < 0.6 else str(rng.choice(["Beverages", "Snacks", "Dairy", "Household", "Personal Care"]))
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


if __name__ == "__main__":
    main()
