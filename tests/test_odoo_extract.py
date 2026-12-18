"""Tests for the Odoo extractor, run against an in-memory stand-in for the Odoo JSON-2 API."""
import json

import pytest

import odoo_extract as ex


class FakeOdoo:
    """Evaluates the subset of Odoo domains the extractor uses over a list of dict records."""

    def __init__(self, records, types=None, on_page=None):
        self.records = records
        self.types = types or {"write_date": "datetime", "partner_id": "many2one", "tag_ids": "many2many", "active": "boolean"}
        self.on_page = on_page  # called after each page: lets a test write to the "live table" between pages
        self.calls = []

    def fields_get(self, model):
        return {f: {"type": t} for f, t in self.types.items()}

    def search_read(self, model, domain=None, fields=None, order=None, limit=None, offset=0):
        self.calls.append({"domain": domain, "offset": offset})
        rows = [r for r in self.records if self._match(r, list(domain or []))]
        rows.sort(key=lambda r: (r["write_date"], r["id"]))
        page = [dict(r) for r in rows[offset:offset + limit]]
        if self.on_page:
            self.on_page()
        return page

    def _match(self, record, domain):
        node = self._parse(domain)
        return self._eval(record, node)

    def _parse(self, tokens):
        """Polish-notation domain -> nested tuples; implicit AND between top-level terms."""
        def one(i):
            t = tokens[i]
            if t in ("|", "&"):
                left, i = one(i + 1)
                right, i = one(i)
                return (t, left, right), i
            return ("leaf", t), i + 1

        nodes, i = [], 0
        while i < len(tokens):
            node, i = one(i)
            nodes.append(node)
        return ("&", *nodes) if nodes else ("true",)

    def _eval(self, record, node):
        kind = node[0]
        if kind == "true":
            return True
        if kind == "leaf":
            field, op, value = node[1]
            actual = record.get(field)
            return {
                "=": lambda: actual == value, ">": lambda: actual > value, ">=": lambda: actual >= value,
                "in": lambda: actual in value,
            }[op]()
        results = [self._eval(record, n) for n in node[1:]]
        return any(results) if kind == "|" else all(results)


def rec(i, write_date, **extra):
    return {"id": i, "write_date": write_date, "active": True, **extra}


def run(odoo, since=None, seen=(), page=2):
    return list(ex.extract_model(odoo, "crm.tag", since, seen, page=page))


# --- normalize ---------------------------------------------------------------------------------

TYPES = {"partner_id": "many2one", "tag_ids": "many2many", "city": "char", "active": "boolean", "n": "integer"}


def test_normalize_splits_many2one_into_id_and_name():
    assert ex.normalize({"partner_id": [7, "ACME"]}, TYPES) == {"partner_id": 7, "partner_id_name": "ACME"}


def test_normalize_empty_many2one_becomes_nulls():
    assert ex.normalize({"partner_id": False}, TYPES) == {"partner_id": None, "partner_id_name": None}


def test_normalize_keeps_x2many_lists_and_turns_false_into_empty_list():
    assert ex.normalize({"tag_ids": [1, 2]}, TYPES)["tag_ids"] == [1, 2]
    assert ex.normalize({"tag_ids": False}, TYPES)["tag_ids"] == []


def test_normalize_false_is_null_except_for_boolean_fields():
    out = ex.normalize({"city": False, "active": False, "n": 0}, TYPES)
    assert out == {"city": None, "active": False, "n": 0}


# --- extract_model -----------------------------------------------------------------------------

def test_extract_model_reads_every_page_in_order():
    odoo = FakeOdoo([rec(i, f"2026-01-01 10:00:0{i}") for i in range(1, 6)])
    assert [r["id"] for r in run(odoo)] == [1, 2, 3, 4, 5]


def test_extract_model_does_not_skip_rows_written_between_pages():
    """Offset paging would lose id 3 here: id 1 is rewritten after page 1 and moves to the end."""
    odoo = FakeOdoo([rec(1, "2026-01-01 10:00:01"), rec(2, "2026-01-01 10:00:02"),
                     rec(3, "2026-01-01 10:00:03"), rec(4, "2026-01-01 10:00:04")])

    def rewrite_id_1_once():
        odoo.on_page = None
        odoo.records[0]["write_date"] = "2026-01-01 10:00:09"

    odoo.on_page = rewrite_id_1_once
    ids = [r["id"] for r in run(odoo)]
    assert ids == [1, 2, 3, 4, 1]  # 3 and 4 are not lost; 1 comes again with its new write_date (the pipeline dedupes)


def test_extract_model_pages_with_keyset_not_offset():
    odoo = FakeOdoo([rec(i, "2026-01-01 10:00:00") for i in range(1, 6)])  # same write_date: id breaks ties
    assert [r["id"] for r in run(odoo)] == [1, 2, 3, 4, 5]
    assert all(call["offset"] == 0 for call in odoo.calls)


def test_extract_model_uses_inclusive_watermark_and_skips_ids_already_extracted():
    odoo = FakeOdoo([rec(1, "2026-01-01 10:00:00"), rec(2, "2026-01-01 10:00:00"), rec(3, "2026-01-01 10:00:05")])
    ids = [r["id"] for r in run(odoo, since="2026-01-01 10:00:00", seen={1})]
    assert ids == [2, 3]  # 2 shares the watermark second but was not extracted yet; 1 was


def test_extract_model_rewritten_record_at_the_watermark_is_extracted_again():
    odoo = FakeOdoo([rec(1, "2026-01-01 10:00:07")])
    assert [r["id"] for r in run(odoo, since="2026-01-01 10:00:00", seen={1})] == [1]


def test_extract_model_normalizes_records():
    odoo = FakeOdoo([rec(1, "2026-01-01 10:00:00", partner_id=[9, "ACME"], tag_ids=False)])
    (out,) = run(odoo)
    assert out["partner_id"] == 9 and out["partner_id_name"] == "ACME" and out["tag_ids"] == []


# --- watermark ---------------------------------------------------------------------------------

def test_read_state_accepts_legacy_string_and_new_dict():
    assert ex.read_state(None) == (None, set())
    assert ex.read_state("2026-01-01 10:00:00") == ("2026-01-01 10:00:00", set())
    assert ex.read_state({"write_date": "2026-01-01 10:00:00", "ids": [3, 1]}) == ("2026-01-01 10:00:00", {1, 3})


def test_watermark_tracks_max_write_date_and_ids_at_that_instant():
    mark = ex.Watermark()
    for r in [rec(1, "2026-01-01 10:00:00"), rec(2, "2026-01-01 10:00:05"), rec(3, "2026-01-01 10:00:05")]:
        mark.update(r)
    assert mark.entry() == {"write_date": "2026-01-01 10:00:05", "ids": [2, 3]}


def test_watermark_keeps_previous_ids_when_nothing_newer_arrives():
    mark = ex.Watermark("2026-01-01 10:00:05", {2})
    mark.update(rec(3, "2026-01-01 10:00:05"))
    mark.update(rec(1, "2026-01-01 10:00:01"))
    assert mark.entry() == {"write_date": "2026-01-01 10:00:05", "ids": [2, 3]}


def test_watermark_without_records_does_not_move_state():
    assert ex.Watermark().entry() is None
    assert ex.Watermark("2026-01-01 10:00:05", {2}).entry() == {"write_date": "2026-01-01 10:00:05", "ids": [2]}


def test_watermark_ignores_records_without_write_date():
    mark = ex.Watermark()
    mark.update({"id": 1, "write_date": None})
    assert mark.entry() is None


# --- main (end to end with the stub) -----------------------------------------------------------

@pytest.fixture
def stub_main(monkeypatch, tmp_path):
    def build(records):
        odoo = FakeOdoo(records)
        monkeypatch.setattr(ex, "OdooClient", lambda: odoo)
        monkeypatch.setattr(ex, "MODELS", {"crm.tag": ([], ["name", "write_date"])})
        return odoo

    def run_main(*extra):
        monkeypatch.setattr("sys.argv", ["odoo_extract", "--out", str(tmp_path / "out"),
                                         "--state", str(tmp_path / "state.json"), *extra])
        ex.main()

    return build, run_main, tmp_path


def test_main_writes_jsonl_and_state_then_second_run_finds_no_changes(stub_main):
    build, run_main, tmp = stub_main
    build([rec(1, "2026-01-01 10:00:00"), rec(2, "2026-01-01 10:00:05")])
    run_main()
    files = list((tmp / "out" / "odoo" / "crm_tag").glob("*.jsonl"))
    assert len(files) == 1
    rows = [json.loads(line) for line in files[0].read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in rows] == [1, 2] and all("_extracted_at" in r for r in rows)
    state = json.loads((tmp / "state.json").read_text(encoding="utf-8"))
    assert state["crm.tag"] == {"write_date": "2026-01-01 10:00:05", "ids": [2]}

    run_main()  # nothing changed: only record 2 sits at the watermark and it was already extracted
    assert len(list((tmp / "out" / "odoo" / "crm_tag").glob("*.jsonl"))) == 1
    assert json.loads((tmp / "state.json").read_text(encoding="utf-8")) == state


def test_main_full_ignores_the_watermark(stub_main):
    build, run_main, tmp = stub_main
    build([rec(1, "2026-01-01 10:00:00")])
    (tmp / "state.json").write_text(json.dumps({"crm.tag": {"write_date": "2026-01-01 10:00:00", "ids": [1]}}))
    run_main("--full")
    assert len(list((tmp / "out" / "odoo" / "crm_tag").glob("*.jsonl"))) == 1


def test_main_writes_non_ascii_names_as_utf8(stub_main):
    build, run_main, tmp = stub_main
    build([rec(1, "2026-01-01 10:00:00", name="S04 Nueva Córdoba")])
    run_main()
    (f,) = (tmp / "out" / "odoo" / "crm_tag").glob("*.jsonl")
    assert "Nueva Córdoba" in f.read_bytes().decode("utf-8")


def test_write_json_atomic_replaces_the_file_and_leaves_no_temp(tmp_path):
    target = tmp_path / "state.json"
    ex.write_json_atomic(target, {"a": 1})
    ex.write_json_atomic(target, {"a": 2})
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 2}
    assert [p.name for p in tmp_path.iterdir()] == ["state.json"]


def test_main_failure_leaves_the_previous_state_untouched(stub_main):
    build, run_main, tmp = stub_main
    odoo = build([rec(1, "2026-01-01 10:00:00")])
    (tmp / "state.json").write_text('{"old": true}', encoding="utf-8")
    odoo.fields_get = lambda model: (_ for _ in ()).throw(RuntimeError("odoo down"))
    with pytest.raises(RuntimeError):
        run_main()
    assert json.loads((tmp / "state.json").read_text(encoding="utf-8")) == {"old": True}


def test_extracted_models_carry_no_login_or_email():
    assert "res.users" not in ex.MODELS
    for model, (_domain, fields) in ex.MODELS.items():
        assert not {"login", "email"} & set(fields), model
