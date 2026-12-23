"""Health score write-back (F10): a fake statement API stands in for the warehouse, a fake Odoo that evaluates the partner
domain and applies the tag commands stands in for the server. No network and no Databricks SDK."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from conftest import FAKE_API_KEY, FakeResponse

import odoo_writeback
from odoo_client import RetryPolicy

HIGH, MEDIUM, LOW, HOTEL = 2, 3, 4, 5
TAGS = [{"id": HIGH, "name": "Health: high"}, {"id": MEDIUM, "name": "Health: medium"}, {"id": LOW, "name": "Health: low"},
        {"id": HOTEL, "name": "Hotel"}]


# ---- fakes ----

class FakeStatements:
    """``WorkspaceClient.statement_execution``: answers the group check and the score query."""

    def __init__(self, scores, member="true", chunk_size=2, state="SUCCEEDED", truncated=False, total=None, pending=0,
                 drop_last_chunk=False, error=None):
        self.scores = list(scores.items()) if isinstance(scores, dict) else list(scores)
        self.member, self.chunk_size, self.state, self.truncated = member, chunk_size, state, truncated
        self.total, self.pending, self.drop_last_chunk, self.error = total, pending, drop_last_chunk, error
        self.statements = []
        self.cancelled = []

    def execute_statement(self, statement, warehouse_id, **kwargs):
        if self.error:
            raise self.error
        self.statements.append(statement)
        if "is_account_group_member" in statement:
            self.chunks = [[[self.member]]]
        else:
            rows = [[str(i), level] for i, level in self.scores]
            self.chunks = [rows[i:i + self.chunk_size] for i in range(0, len(rows), self.chunk_size)]
        return self._response("PENDING" if self.pending else self.state)

    def get_statement(self, statement_id):
        self.pending -= 1
        return self._response("PENDING" if self.pending > 0 else self.state)

    def get_statement_result_chunk_n(self, statement_id, chunk_index):
        return self._chunk(chunk_index)

    def cancel_execution(self, statement_id):
        self.cancelled.append(statement_id)

    def _chunk(self, index):
        last = len(self.chunks) - (2 if self.drop_last_chunk else 1)
        return SimpleNamespace(data_array=self.chunks[index], next_chunk_index=index + 1 if index < last else None)

    def _response(self, state):
        done = state == "SUCCEEDED"
        rows = sum(len(c) for c in self.chunks)
        manifest = SimpleNamespace(total_row_count=rows if self.total is None else self.total,
                                   total_chunk_count=len(self.chunks), truncated=self.truncated)
        return SimpleNamespace(
            statement_id="st-1",
            status=SimpleNamespace(state=state, error=None if done else SimpleNamespace(message="boom")),
            manifest=manifest if done else None,
            result=self._chunk(0) if done and self.chunks else None,
        )


class FakePartners:
    """``res.partner`` and ``res.partner.category`` over JSON-2. ``write_failures[id]`` is served instead of a write."""

    def __init__(self, partners, tags=TAGS):
        self.partners = {p["id"]: {"is_company": True, "active": True, **p, "category_id": list(p.get("category_id", []))}
                         for p in partners}
        self.tags = list(tags)
        self.writes = []
        self.write_failures = {}
        self.read_failure = None

    def __call__(self, url, body):
        model, method = url.partition("/json/2/")[2].split("/")
        if method == "write":
            return self._write(body)
        assert method == "search_read", method
        if self.read_failure:
            return self.read_failure
        records = self.tags if model == "res.partner.category" else list(self.partners.values())
        found = [r for r in records if evaluate(r, body["domain"])]
        fields = ["id", *body["fields"]]
        return FakeResponse(200, [{f: (list(r[f]) if isinstance(r[f], list) else r[f]) for f in fields} for r in found])

    def _write(self, body):
        ids, vals = body["ids"], body["vals"]
        if ids[0] in self.write_failures:
            return self.write_failures[ids[0]]
        self.writes.append((ids, vals))
        assert list(vals) == ["category_id"]
        for partner_id in ids:
            tags = self.partners[partner_id]["category_id"]
            for command, tag in vals["category_id"]:
                if command == 3 and tag in tags:
                    tags.remove(tag)
                elif command == 4 and tag not in tags:
                    tags.append(tag)
                else:
                    assert command in (3, 4), command
        return FakeResponse(200, True)

    def tags_of(self, partner_id):
        return sorted(self.partners[partner_id]["category_id"])


def evaluate(record, domain):
    """Odoo prefix-notation domain with implicit AND; a list field matches ``in`` when any of its values is listed."""
    def leaf(field, op, value):
        actual = record[field]
        assert op in ("=", "in"), op
        if op == "=":
            return actual == value
        return any(a in value for a in actual) if isinstance(actual, list) else actual in value

    def parse(i):
        token = domain[i]
        if token in ("|", "&"):
            left, i = parse(i + 1)
            right, i = parse(i)
            return (left or right) if token == "|" else (left and right), i
        return leaf(*token), i + 1

    i, results = 0, []
    while i < len(domain):
        result, i = parse(i)
        results.append(result)
    return all(results)


# ---- helpers ----

@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.setattr("odoo_client._load_dotenv", lambda: None)
    monkeypatch.setenv("ODOO_WRITEBACK_API_KEY", FAKE_API_KEY)
    monkeypatch.delenv("ODOO_API_KEY", raising=False)
    monkeypatch.delenv("DATABRICKS_WAREHOUSE_ID", raising=False)


@pytest.fixture
def run(make_client, capsys):
    """Run the CLI against the fakes and return (exit code, events)."""
    def invoke(odoo, statements, *options):
        client, _ = make_client(responder=odoo, policy=RetryPolicy(max_attempts=2, jitter=0))
        code = odoo_writeback.main(["--warehouse-id", "wh", *options], client=client, statements=statements, sleep=lambda s: None)
        output = capsys.readouterr().err
        assert FAKE_API_KEY not in output
        return code, [json.loads(line) for line in output.splitlines() if line.startswith("{")]

    return invoke


def named(events, name):
    return [e for e in events if e["event"] == name]


def finished(events):
    (event,) = named(events, "run_finished")
    return {k: event[k] for k in ("updated", "unchanged", "skipped", "failed", "exit_code")}


def company(partner_id, *tags, **extra):
    return {"id": partner_id, "category_id": list(tags), **extra}


def scenario():
    """One company per row of the change plan of data-model.md, plus the neighbours that must not be touched."""
    odoo = FakePartners([
        company(1, HOTEL),                              # no health tag yet
        company(2, HOTEL, MEDIUM),                      # level changed
        company(3, LOW, HOTEL),                         # already right
        company(4, HIGH, LOW),                          # two health tags
        company(5, HIGH),                               # wrong tag
        company(6, HOTEL, HIGH),                        # no score any more
        company(7, HOTEL),                              # no score, no health tag
        company(8, HIGH, is_company=False),             # individual contact: never cleaned
        company(9, active=False),                       # archived and scored
    ])
    scores = {1: "high", 2: "low", 3: "low", 4: "low", 5: "medium", 9: "high", 99: "low"}  # 99 no longer exists in Odoo
    return odoo, scores


# ---- change plan ----

def test_every_scored_company_ends_with_its_tag_and_nothing_else_changes(run):
    odoo, scores = scenario()
    code, events = run(odoo, FakeStatements(scores))
    assert code == 0
    assert {i: odoo.tags_of(i) for i in odoo.partners} == {
        1: [HIGH, HOTEL], 2: [LOW, HOTEL], 3: [LOW, HOTEL], 4: [LOW], 5: [MEDIUM], 6: [HOTEL], 7: [HOTEL], 8: [HIGH], 9: [HIGH],
    }
    assert sorted(ids[0] for ids, _ in odoo.writes) == [1, 2, 4, 5, 6, 9]
    assert finished(events) == {"updated": 6, "unchanged": 1, "skipped": 1, "failed": 0, "exit_code": 0}
    assert [(e["customer_id"], e["reason"]) for e in named(events, "skipped")] == [(99, "not found in Odoo")]


def test_commands_only_name_health_tags(run):
    odoo, scores = scenario()
    run(odoo, FakeStatements(scores))
    commands = {ids[0]: vals["category_id"] for ids, vals in odoo.writes}
    assert commands[2] == [[3, MEDIUM], [4, LOW]] and commands[4] == [[3, HIGH]] and commands[6] == [[3, HIGH]]


def test_updated_events_say_what_changed(run):
    odoo, scores = scenario()
    _, events = run(odoo, FakeStatements(scores))
    updated = {e["customer_id"]: (e["health_level"], e["removed_tag_ids"], e["added_tag_id"]) for e in named(events, "updated")}
    assert {e["level"] for e in named(events, "updated")} == {"info"}  # the log severity is not overwritten
    assert updated[1] == ("high", [], HIGH) and updated[2] == ("low", [MEDIUM], LOW) and updated[6] == (None, [HIGH], None)


def test_run_events_and_mode(run):
    odoo, scores = scenario()
    _, events = run(odoo, FakeStatements(scores))
    started = events[0]
    assert (started["event"], started["mode"], started["url"], started["db"]) == ("run_started", "live", "http://odoo.test", "db")
    assert events[-1]["event"] == "run_finished" and "duration_s" in events[-1]


def test_a_second_run_sends_no_write(run):
    odoo, scores = scenario()
    run(odoo, FakeStatements(scores))
    odoo.writes.clear()
    code, events = run(odoo, FakeStatements(scores))
    assert code == 0 and odoo.writes == []
    assert finished(events)["updated"] == 0 and finished(events)["unchanged"] == 6


def test_duplicate_tag_names_use_the_lowest_id_and_clear_the_others(run):
    duplicate = {"id": 30, "name": "Health: high"}
    odoo = FakePartners([company(1, duplicate["id"]), company(2, HIGH, duplicate["id"])], tags=[duplicate, *TAGS])
    code, _ = run(odoo, FakeStatements({1: "high", 2: "high"}))
    assert code == 0 and odoo.tags_of(1) == [HIGH] and odoo.tags_of(2) == [HIGH]


def test_an_interrupted_run_is_completed_by_the_next(run):
    odoo, scores = scenario()
    odoo.write_failures = {i: FakeResponse(503) for i in (4, 5, 6)}
    code, _ = run(odoo, FakeStatements(scores))
    assert code == 1
    odoo.write_failures = {}
    odoo.writes.clear()
    code, _ = run(odoo, FakeStatements(scores))
    assert code == 0 and sorted(ids[0] for ids, _ in odoo.writes) == [4, 5, 6]
    assert odoo.tags_of(4) == [LOW]


# ---- preconditions: nothing is written ----

def assert_aborted(result, odoo, code=1, reason=""):
    exit_code, events = result
    assert exit_code == code and odoo.writes == []
    (event,) = named(events, "run_aborted")
    assert reason in event["reason"]
    assert finished(events)["exit_code"] == code


def test_a_missing_tag_stops_the_run_and_is_named(run):
    odoo = FakePartners([company(1)], tags=[t for t in TAGS if t["id"] != MEDIUM])
    assert_aborted(run(odoo, FakeStatements({1: "high"})), odoo, reason="Health: medium")


@pytest.mark.parametrize("statements, reason", [
    (FakeStatements({}), "empty"),
    (FakeStatements({1: "high"}, state="FAILED"), "boom"),
    (FakeStatements({1: "high"}, truncated=True), "truncated"),
    (FakeStatements({1: "high", 2: "low", 3: "low"}, drop_last_chunk=True), "partial"),
    (FakeStatements({1: "high"}, total=2), "partial"),
    (FakeStatements([(1, "high"), (1, "low")]), "duplicate"),
    (FakeStatements({1: "excellent"}), "excellent"),
    (FakeStatements({1: "high"}, member="false"), "retail-hq"),
    (FakeStatements({1: "high"}, error=RuntimeError("warehouse gone")), "warehouse gone"),
], ids=["empty", "failed", "truncated", "missing-chunk", "short", "duplicate-ids", "unknown-level", "not-hq", "error"])
def test_an_unusable_score_read_stops_the_run(run, statements, reason):
    odoo = FakePartners([company(1, HIGH), company(2, LOW)])
    assert_aborted(run(odoo, statements), odoo, reason=reason)


def test_a_cold_warehouse_is_waited_for(run):
    odoo = FakePartners([company(1)])
    code, _ = run(odoo, FakeStatements({1: "high"}, pending=3))
    assert code == 0 and odoo.tags_of(1) == [HIGH]


def test_a_statement_that_never_finishes_is_cancelled(run, monkeypatch):
    monkeypatch.setattr(odoo_writeback, "STATEMENT_TIMEOUT_S", 0)
    statements = FakeStatements({1: "high"}, pending=10)
    odoo = FakePartners([company(1)])
    assert_aborted(run(odoo, statements), odoo, reason="did not finish")
    assert statements.cancelled == ["st-1"]


@pytest.mark.parametrize("options", [(), ("--access-mode", "enforced")])
def test_the_enforced_mode_refuses_an_identity_outside_hq(run, options):
    odoo, statements = FakePartners([{"id": 1}]), FakeStatements({1: "high"}, member="false")
    code, *_ = run(odoo, statements, *options)
    assert code == 1 and not odoo.writes
    assert "is_account_group_member('retail-hq')" in statements.statements[0]


@pytest.mark.parametrize("dry_run", [(), ("--dry-run",)])
def test_the_open_mode_reads_without_the_membership_query(run, dry_run):
    odoo, statements = FakePartners([{"id": 1}]), FakeStatements({1: "high"}, member="false")
    code, *_ = run(odoo, statements, "--access-mode", "open", *dry_run)
    assert code == 0 and bool(odoo.writes) is not bool(dry_run)
    assert len(statements.statements) == 1 and "gold_customer_health" in statements.statements[0]


def test_an_unknown_access_mode_is_refused(make_client):
    with pytest.raises(SystemExit) as stopped:
        odoo_writeback.main(["--warehouse-id", "w", "--access-mode", "Open"], client=None)
    assert stopped.value.code == 2


def test_the_score_table_is_read_from_the_given_catalog_and_schema(run):
    odoo, statements = FakePartners([company(1)]), FakeStatements({1: "high"})
    run(odoo, statements, "--catalog", "main", "--schema", "demo_2")
    assert "is_account_group_member('retail-hq')" in statements.statements[0]
    assert "FROM main.demo_2.gold_customer_health" in statements.statements[1]


@pytest.mark.parametrize("option", ["--catalog", "--schema"])
def test_names_that_are_not_identifiers_are_refused(run, option):
    with pytest.raises(SystemExit) as info:
        run(FakePartners([]), FakeStatements({}), option, "a; DROP TABLE b")
    assert info.value.code == 2


def test_a_warehouse_id_is_required(make_client):
    client, _ = make_client()
    with pytest.raises(SystemExit) as info:
        odoo_writeback.main([], client=client, statements=FakeStatements({}))
    assert info.value.code == 2


def test_the_warehouse_id_can_come_from_the_environment(make_client, monkeypatch):
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "wh-env")
    client, _ = make_client(responder=FakePartners([company(1)]))
    assert odoo_writeback.main([], client=client, statements=FakeStatements({1: "high"})) == 0


# ---- dry run and failures ----

def test_dry_run_writes_nothing_and_lists_what_the_live_run_updates(run):
    odoo, scores = scenario()
    code, events = run(odoo, FakeStatements(scores), "--dry-run")
    assert code == 0 and odoo.writes == [] and named(events, "updated") == []
    assert events[0]["mode"] == "dry_run"
    planned = [e["customer_id"] for e in named(events, "would_update")]
    assert finished(events)["updated"] == len(planned) == 6
    _, live = run(odoo, FakeStatements(scores))
    assert [e["customer_id"] for e in named(live, "updated")] == planned


@pytest.mark.parametrize("failure, status", [
    (FakeResponse(403, text="access rule"), 403), (FakeResponse(400, {"message": f"bad {FAKE_API_KEY}"}), 400),
    (FakeResponse(503), None),
])
def test_one_rejected_company_fails_and_the_others_proceed(run, failure, status):
    odoo, scores = scenario()
    odoo.write_failures = {2: failure}
    code, events = run(odoo, FakeStatements(scores))
    assert code == 1
    (event,) = named(events, "failed")
    assert (event["customer_id"], event["status"]) == (2, status) and event["error"]
    assert finished(events) == {"updated": 5, "unchanged": 1, "skipped": 1, "failed": 1, "exit_code": 1}


def test_a_401_during_the_writes_stops_the_run(run):
    odoo, scores = scenario()
    odoo.write_failures = {2: FakeResponse(401, text="expired")}
    code, events = run(odoo, FakeStatements(scores))
    assert code == 2 and [ids[0] for ids, _ in odoo.writes] == [1]
    assert len(named(events, "run_aborted")) == 1 and finished(events)["exit_code"] == 2


def test_rejected_401_on_the_reads_exits_2_as_credentials(run):
    odoo = FakePartners([company(1)])
    odoo.read_failure = FakeResponse(401, text="denied")
    assert_aborted(run(odoo, FakeStatements({1: "high"})), odoo, code=2, reason="credentials")


def test_refused_403_on_the_reads_exits_2_carrying_odoo_detail(run):
    odoo = FakePartners([company(1)])
    odoo.read_failure = FakeResponse(403, text="access rule prevents read")
    assert_aborted(run(odoo, FakeStatements({1: "high"})), odoo, code=2, reason="access rule")


def test_an_odoo_read_error_stops_the_run(run):
    odoo = FakePartners([company(1)])
    odoo.read_failure = FakeResponse(500)
    assert_aborted(run(odoo, FakeStatements({1: "high"})), odoo)


class Unauthenticated(Exception):
    """Stands in for ``databricks.sdk.errors.Unauthenticated``."""


def test_rejected_databricks_credentials_exit_2(run):
    odoo = FakePartners([company(1)])
    assert_aborted(run(odoo, FakeStatements({}, error=Unauthenticated("token expired"))), odoo, code=2)


def test_missing_databricks_credentials_exit_2(run, monkeypatch):
    def no_credentials():
        raise ValueError("default auth: cannot configure default credentials")

    monkeypatch.setattr(odoo_writeback, "connect_statements", no_credentials)
    odoo = FakePartners([company(1)])
    assert_aborted(run(odoo, None), odoo, code=2, reason="Databricks")


@pytest.mark.parametrize("admin_key", [None, "admin-key"])
def test_without_the_writeback_key_no_client_is_built(monkeypatch, capsys, admin_key):
    """``ODOO_API_KEY`` alone is not accepted (FR-018)."""
    monkeypatch.delenv("ODOO_WRITEBACK_API_KEY")
    if admin_key:
        monkeypatch.setenv("ODOO_API_KEY", admin_key)
    monkeypatch.setattr(odoo_writeback, "OdooClient", lambda *a, **k: pytest.fail("client built"))
    statements = FakeStatements({1: "high"})
    assert odoo_writeback.main(["--warehouse-id", "wh"], statements=statements) == 2
    assert statements.statements == []
    assert "ODOO_WRITEBACK_API_KEY" in capsys.readouterr().err


def test_the_client_uses_the_writeback_key_and_the_given_database(monkeypatch):
    monkeypatch.setenv("ODOO_API_KEY", "admin-key")
    built = {}

    def build(**kwargs):
        built.update(kwargs)
        raise SystemExit(0)

    monkeypatch.setattr(odoo_writeback, "OdooClient", build)
    with pytest.raises(SystemExit):
        odoo_writeback.main(["--warehouse-id", "wh", "--db", "retail_crm_test"], statements=FakeStatements({}))
    assert built == {"api_key": FAKE_API_KEY, "db": "retail_crm_test"}
