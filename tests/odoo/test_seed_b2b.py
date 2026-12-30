"""Offline tests for odoo/seed_odoo_crm.py (F5 research R5, contracts/odoo.md).

The seed runs against an in-memory fake Odoo client: every `create` payload is recorded, no
network, no real Odoo. The stores file is written to a temporary folder from the generator's
12 demo stores, so the test does not depend on generated data.
"""
from __future__ import annotations

import sys

import pytest

import seed_odoo_crm

STORES_CSV = """store_id,store_name,city,region,store_format,size_sqm,open_date
S01,Palermo,Buenos Aires,AMBA,Street,1400,2019-03-01
S02,Unicenter,Buenos Aires,AMBA,Mall,1800,2018-06-15
S03,La Plata Centro,La Plata,AMBA,Street,1100,2020-09-01
S04,Nueva Cordoba,Cordoba,Centro,Street,1200,2019-11-01
S05,Cordoba Shopping,Cordoba,Centro,Mall,1600,2021-04-10
S06,Rosario Centro,Rosario,Centro,Street,1300,2018-02-01
S07,Santa Fe Puerto,Santa Fe,Centro,Outlet,900,2022-08-20
S08,Mendoza Plaza,Mendoza,Cuyo,Mall,1500,2020-01-15
S09,Tucuman Centro,San Miguel de Tucuman,NOA,Street,1000,2021-07-01
S10,Salta Alto,Salta,NOA,Mall,1100,2023-03-01
S11,Neuquen Paseo,Neuquen,Patagonia,Mall,1200,2022-05-01
S12,Mar del Plata Costa,Mar del Plata,Costa,Street,1000,2019-12-01
"""

STAGES = [
    {"id": 1, "name": "New", "is_won": False, "sequence": 1},
    {"id": 2, "name": "Qualified", "is_won": False, "sequence": 2},
    {"id": 3, "name": "Proposition", "is_won": False, "sequence": 3},
    {"id": 4, "name": "Won", "is_won": True, "sequence": 70},
]
DEFAULT_LOST_REASONS = ["Too expensive", "We don't have people/skills", "Not enough stock"]
CRM_LEAD_MODEL_ID = 900
CRM_LEAD_FORM_VIEW_ID = 901


def _matches(record: dict, domain) -> bool:
    for field, op, value in domain or []:
        have = record.get(field)
        if op == "=" and have != value:
            return False
        if op == "in" and have not in value:
            return False
    return True


class FakeSeedOdoo:
    """In-memory stand-in for OdooClient: records every call; `create` returns new ids."""

    url = "http://odoo.test"
    db = "seed_test"

    def __init__(self, existing_leads: int = 0):
        self.next_id = 1000
        self.calls: list[tuple] = []
        self.created: list[tuple[str, dict]] = []
        self.existing_leads = existing_leads
        self.records: dict[str, list[dict]] = {
            "res.country": [{"id": 10, "code": "AR"}],
            "crm.stage": [dict(s) for s in STAGES],
            "crm.lost.reason": [{"id": 20 + i, "name": n} for i, n in enumerate(DEFAULT_LOST_REASONS)],
            "ir.model": [{"id": CRM_LEAD_MODEL_ID, "model": "crm.lead"}],
            "ir.model.data": [{"id": 1, "module": "crm", "name": "crm_lead_view_form", "model": "ir.ui.view",
                               "res_id": CRM_LEAD_FORM_VIEW_ID}],
            "ir.model.fields": [],
            "ir.ui.view": [],
        }

    def call(self, model, method, **kwargs):
        self.calls.append((model, method, kwargs))
        if model == "crm.lead" and method == "search_count":
            return self.existing_leads
        if model == "ir.ui.view" and method == "write":
            for rec in self.records["ir.ui.view"]:
                if rec["id"] in kwargs["ids"]:
                    rec.update(kwargs["vals"])
            return True
        raise AssertionError(f"unexpected call {model}.{method}")

    def search_read(self, model, domain=None, fields=None, **kw):
        self.calls.append((model, "search_read", {"domain": domain, "fields": fields}))
        return [dict(r) for r in self.records.get(model, []) if _matches(r, domain)]

    def create(self, model, vals_list):
        self.calls.append((model, "create", {"vals_list": vals_list}))
        ids = []
        for vals in vals_list:
            self.next_id += 1
            rec = {"id": self.next_id, **vals}
            if model == "ir.model.fields":
                rec["model"] = "crm.lead" if vals.get("model_id") == CRM_LEAD_MODEL_ID else None
            self.records.setdefault(model, []).append(rec)
            self.created.append((model, vals))
            ids.append(self.next_id)
        return ids

    def created_of(self, model):
        return [v for m, v in self.created if m == model]


@pytest.fixture
def stores_csv(tmp_path):
    path = tmp_path / "stores.csv"
    path.write_text(STORES_CSV, encoding="utf-8")
    return path


def run_seed(monkeypatch, stores_csv, *extra_args, fake=None):
    fake = fake or FakeSeedOdoo()
    monkeypatch.setattr(seed_odoo_crm, "OdooClient", lambda: fake)
    monkeypatch.setattr(sys, "argv", ["seed_odoo_crm.py", "--stores", str(stores_csv), *extra_args])
    seed_odoo_crm.main()
    return fake


# Recorded on the unchanged (pre-F5) seed script: name, expected_revenue, stage_id, date_closed and
# tag_ids of the first 20 crm.lead payloads, plus the won/lost/open totals (research R5).
FIRST_LEADS = [
    ('Austral Parrilla Cordoba: Dairy monthly supply', 2550.0, 4, '2026-05-10 16:00:00', 1016),
    ('Sol Eventos Mendoza: Dairy monthly supply', 8950.0, 4, '2025-10-22 16:00:00', 1020),
    ('Andes Parrilla Neuquen: Dairy monthly supply', 4150.0, 2, '2026-10-11 16:00:00', 1023),
    ('Cumbre Partners Cordoba: Snacks monthly supply', 1970.0, 2, '2026-01-26 16:00:00', 1016),
    ('Plaza Parrilla San: Beverages monthly supply', 4070.0, 2, '2025-04-13 16:00:00', 1021),
    ('Central Institute Mendoza: Snacks monthly supply', 2820.0, 3, '2026-09-03 16:00:00', 1020),
    ('Valle Cantina Santa: Beverages monthly supply', 4480.0, 2, '2026-08-29 16:00:00', 1019),
    ('Puerto School Salta: Dairy monthly supply', 5970.0, 3, '2026-03-29 16:00:00', 1022),
    ('Pampa Consulting Buenos: Personal Care monthly supply', 2230.0, 2, '2026-09-06 16:00:00', 1014),
    ('Rio Bistro Buenos: Beverages monthly supply', 5020.0, 2, '2025-10-24 16:00:00', 1014),
    ('Andes Parrilla Neuquen: Beverages monthly supply', 4200.0, 3, '2026-09-08 16:00:00', 1023),
    ('Rio Bistro Buenos: Beverages monthly supply', 4000.0, 3, '2025-08-05 16:00:00', 1014),
    ('Mistral Bistro Salta: Beverages monthly supply', 2430.0, 3, '2025-05-08 16:00:00', 1022),
    ('Plaza Hotel Rosario: Household monthly supply', 6510.0, 4, '2026-11-09 16:00:00', 1018),
    ('Plaza Eventos Santa: Dairy monthly supply', 4080.0, 2, '2026-03-17 16:00:00', 1019),
    ('Cumbre Sports Club Buenos: Beverages monthly supply', 1160.0, 4, '2025-08-23 16:00:00', 1013),
    ('Aconcagua Gym Mar: Beverages monthly supply', 1650.0, 1, '2025-07-12 16:00:00', 1024),
    ('Puerto Parrilla Cordoba: Snacks monthly supply', 2360.0, 3, '2026-10-17 16:00:00', 1016),
    ('Mistral Fitness La: Beverages monthly supply', 970.0, 3, '2026-07-23 16:00:00', 1015),
    ('Mistral Fitness La: Beverages monthly supply', 1320.0, 3, '2026-03-13 16:00:00', 1015),
]
TOTALS = (329, 330, 41)


def _lead_fingerprint(vals: dict) -> tuple:
    return (vals["name"], vals["expected_revenue"], vals["stage_id"], vals.get("date_closed"),
            vals["tag_ids"][0][2][0])


def test_seed_sequence_unchanged(monkeypatch, stores_csv, capsys):
    fake = run_seed(monkeypatch, stores_csv)
    leads = fake.created_of("crm.lead")
    assert len(leads) == 700
    got = [_lead_fingerprint(v) for v in leads[:20]]
    assert got == FIRST_LEADS
    # The complete tag_ids command list, not only its first id: the unchanged seed sends exactly one
    # (6, 0, [store tag]) command per lead (checked against the pre-F5 script with this fake client).
    assert [v["tag_ids"] for v in leads[:20]] == [[[6, 0, [tag]]] for *_, tag in FIRST_LEADS]
    assert all(v["tag_ids"] == [[6, 0, [v["tag_ids"][0][2][0]]]] for v in leads)
    won = sum(1 for v in leads if v["stage_id"] == 4)
    lost = sum(1 for v in leads if v.get("active") is False)
    assert (won, lost, len(leads) - won - lost) == TOTALS


B2B_CATEGORIES = ["Beverages", "Snacks", "Dairy", "Household", "Personal Care"]


def test_ensure_b2b_fields_idempotent():
    fake = FakeSeedOdoo()
    ids = seed_odoo_crm.ensure_b2b_fields(fake)

    fields = fake.created_of("ir.model.fields")
    assert [f["name"] for f in fields] == ["x_b2b_category", "x_contract_start", "x_contract_end"]
    for f in fields:
        assert f["model_id"] == CRM_LEAD_MODEL_ID
        assert f["state"] == "manual"
    category, start, end = fields
    assert category["ttype"] == "selection"
    assert category["field_description"] == "Product category"
    assert [cmd[2] for cmd in category["selection_ids"]] == [
        {"value": c, "name": c, "sequence": i} for i, c in enumerate(B2B_CATEGORIES, start=1)]
    assert all(cmd[:2] == [0, 0] for cmd in category["selection_ids"])
    assert start["ttype"] == "date" and start["field_description"] == "Contract start"
    assert end["ttype"] == "date" and end["field_description"] == "Contract end"
    assert end["help"] == "Last delivery day. Leave empty for an ongoing contract."

    views = fake.created_of("ir.ui.view")
    assert len(views) == 1
    view = views[0]
    assert view["name"] == "crm.lead.form.b2b.contract"
    assert view["model"] == "crm.lead"
    assert view["inherit_id"] == CRM_LEAD_FORM_VIEW_ID
    for name in ("x_b2b_category", "x_contract_start", "x_contract_end"):
        assert f'<field name="{name}"' in view["arch"]
    assert 'string="B2B contract"' in view["arch"]

    created_ids = [r["id"] for r in fake.records["ir.model.fields"]]
    assert ids == {"x_b2b_category": created_ids[0], "x_contract_start": created_ids[1],
                   "x_contract_end": created_ids[2], "view": fake.records["ir.ui.view"][0]["id"]}

    n_created = len(fake.created)
    assert seed_odoo_crm.ensure_b2b_fields(fake) == ids
    assert len(fake.created) == n_created  # second call creates nothing


def test_ensure_b2b_fields_creates_only_missing():
    fake = FakeSeedOdoo()
    fake.records["ir.model.fields"].append({"id": 5, "model": "crm.lead", "name": "x_contract_start"})
    ids = seed_odoo_crm.ensure_b2b_fields(fake)
    assert [f["name"] for f in fake.created_of("ir.model.fields")] == ["x_b2b_category", "x_contract_end"]
    assert ids["x_contract_start"] == 5


def _view_writes(fake):
    return [kw for model, method, kw in fake.calls if model == "ir.ui.view" and method == "write"]


def test_ensure_b2b_fields_updates_an_installed_view_with_another_arch():
    # V-O1: after a fix of B2B_VIEW_ARCH, a re-run on the same database must replace the installed arch
    # (the view is found by name, so without this the old xpath would stay in place).
    fake = FakeSeedOdoo()
    old_arch = seed_odoo_crm.B2B_VIEW_ARCH.replace("//sheet/group[1]", "//sheet/notebook")
    fake.records["ir.ui.view"].append({"id": 77, "name": "crm.lead.form.b2b.contract", "model": "crm.lead",
                                       "type": "form", "inherit_id": CRM_LEAD_FORM_VIEW_ID, "arch": old_arch})
    ids = seed_odoo_crm.ensure_b2b_fields(fake)
    assert ids["view"] == 77
    assert fake.created_of("ir.ui.view") == []
    assert _view_writes(fake) == [{"ids": [77], "vals": {"arch": seed_odoo_crm.B2B_VIEW_ARCH}}]
    assert fake.records["ir.ui.view"][0]["arch"] == seed_odoo_crm.B2B_VIEW_ARCH


def test_ensure_b2b_fields_leaves_a_current_view_alone():
    fake = FakeSeedOdoo()
    seed_odoo_crm.ensure_b2b_fields(fake)
    # Same arch up to whitespace (Odoo may re-indent a stored arch): no write.
    fake.records["ir.ui.view"][0]["arch"] = "\n".join(
        "    " + line for line in seed_odoo_crm.B2B_VIEW_ARCH.splitlines())
    seed_odoo_crm.ensure_b2b_fields(fake)
    assert _view_writes(fake) == []


def test_fields_only_flag(monkeypatch, stores_csv):
    fake = FakeSeedOdoo(existing_leads=700)  # an already seeded database: the default run would stop
    run_seed(monkeypatch, stores_csv, "--fields-only", fake=fake)
    assert {m for m, _ in fake.created} == {"ir.model.fields", "ir.ui.view"}
    assert not any(model == "crm.lead" for model, *_ in fake.calls)  # no opportunity check, no record


def test_fields_only_reports_ids(monkeypatch, stores_csv, capsys):
    run_seed(monkeypatch, stores_csv, "--fields-only")
    out = capsys.readouterr().out
    assert "x_b2b_category" in out and "crm.lead.form.b2b.contract" in out
