"""The optional crm.lead.x_contract_start field: requested only when Odoo has it, and changes arrive incrementally."""
import json

from conftest import FakeOdoo, FakeUploader

from odoo_extract import run

DATE_FIELD = "x_contract_start"


def lead(i, wd, start=False):
    return {"id": i, "name": f"L{i}", "write_date": wd, "partner_id": False, DATE_FIELD: start}


def extract(make_client, tmp_path, types, data):
    odoo = FakeOdoo(data={"crm.lead": data}, types={"crm.lead": types})
    client, session = make_client(responder=odoo)
    state = tmp_path / "state.json"
    out = tmp_path / "out"
    assert run(client, out, None, state, uploader=FakeUploader()) == 0
    return odoo, client, session, state, out


def requested_fields(session):
    return [r["json"]["fields"] for r in session.requests if r["url"].endswith("crm.lead/search_read")]


def written_rows(out):
    files = sorted((out / "odoo" / "crm_lead").glob("*.jsonl"))
    return [json.loads(line) for f in files for line in f.read_text().splitlines()]


def test_field_is_requested_when_fields_get_lists_it(make_client, tmp_path):
    _, _, session, _, out = extract(make_client, tmp_path, {"partner_id": "many2one", DATE_FIELD: "date"},
                                    [lead(1, "2026-01-01 10:00:00", "2026-02-01")])
    assert all(DATE_FIELD in f for f in requested_fields(session))
    assert written_rows(out)[0][DATE_FIELD] == "2026-02-01"


def test_field_is_not_requested_when_odoo_does_not_have_it(make_client, tmp_path):
    data = [{"id": 1, "name": "L1", "write_date": "2026-01-01 10:00:00", "partner_id": False}]
    _, _, session, _, out = extract(make_client, tmp_path, {"partner_id": "many2one"}, data)
    assert all(DATE_FIELD not in f for f in requested_fields(session))
    assert len(written_rows(out)) == 1


def test_empty_start_date_is_written_as_null(make_client, tmp_path):
    _, _, _, _, out = extract(make_client, tmp_path, {"partner_id": "many2one", DATE_FIELD: "date"},
                              [lead(1, "2026-01-01 10:00:00", False)])
    assert written_rows(out)[0][DATE_FIELD] is None


def test_changed_start_date_is_picked_up_by_the_next_run(make_client, tmp_path):
    odoo, client, _, state, out = extract(make_client, tmp_path, {"partner_id": "many2one", DATE_FIELD: "date"},
                                          [lead(1, "2026-01-01 10:00:00", "2026-02-01")])
    first = [r[DATE_FIELD] for r in written_rows(out)]
    for f in (out / "odoo" / "crm_lead").glob("*.jsonl"):
        f.unlink()  # file names carry a one-second timestamp: clear the first file so the second run cannot overwrite it silently
    odoo.data["crm.lead"] = [lead(1, "2026-01-05 09:00:00", "2026-03-15")]  # edited in Odoo: write_date moved
    assert run(client, out, None, state, uploader=FakeUploader()) == 0
    assert first == ["2026-02-01"]
    assert [r[DATE_FIELD] for r in written_rows(out)] == ["2026-03-15"]


def test_description_is_requested_when_fields_get_lists_it(make_client, tmp_path):
    data = [dict(lead(1, "2026-01-01 10:00:00"), description="<p>Keen to start</p>"),
            dict(lead(2, "2026-01-01 10:00:01"), description=False)]
    _, _, session, _, out = extract(make_client, tmp_path, {"partner_id": "many2one", "description": "html"}, data)
    assert all("description" in f for f in requested_fields(session))
    assert [r["description"] for r in written_rows(out)] == ["<p>Keen to start</p>", None]


def test_extract_works_without_a_description_field(make_client, tmp_path):
    data = [{"id": 1, "name": "L1", "write_date": "2026-01-01 10:00:00", "partner_id": False}]
    _, _, session, _, out = extract(make_client, tmp_path, {"partner_id": "many2one"}, data)
    assert all("description" not in f for f in requested_fields(session))
    assert len(written_rows(out)) == 1
