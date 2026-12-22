"""The res.partner extract requests the business email, which the pipeline masks for users outside HQ (F7)."""
from odoo_extract import extract_model


class RecordingOdoo:
    def __init__(self):
        self.requested = None

    def fields_get(self, model):
        return {}

    def search_read(self, model, domain, fields, order, limit):
        self.requested = fields
        return []


def test_partner_extract_requests_email_and_no_other_contact_data():
    odoo = RecordingOdoo()
    list(extract_model(odoo, "res.partner", None))
    assert "email" in odoo.requested
    assert not {"phone", "mobile", "street", "vat"} & set(odoo.requested)
