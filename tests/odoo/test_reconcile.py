"""F3 tests for odoo_extract.py --reconcile and --approve-snapshot (specs/003-detect-odoo-deletes).

Offline: the `responses`-backed FakeOdoo and the FakeUploader of conftest.py. Test names carry the
quickstart.md §3 scenario ids, so `pytest -k <id>` finds them.
"""
from __future__ import annotations

import errno
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

import odoo_extract

VOLUME = "/Volumes/workspace/retail_demo/raw"
SNAP = "crm_lead_ids_20261224T060000Z"


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def stderr_events(capsys):
    captured = capsys.readouterr()
    assert captured.out == ""
    return [json.loads(line) for line in captured.err.splitlines()]


def by_event(events, name):
    return [e for e in events if e["event"] == name]


def snapshot_files(out, model=None):
    base = out / "odoo_reconcile" / "snapshots"
    pattern = f"{model.replace('.', '_')}/*" if model else "*/*"
    return sorted(base.glob(pattern)) if base.exists() else []


def all_files(out):
    return sorted(p for p in out.rglob("*") if p.is_file()) if out.exists() else []


@pytest.fixture
def no_state(monkeypatch):
    """Reconcile and approve modes must never open the watermark state file (FR-006, SC-007)."""
    def boom(*_a, **_k):
        raise AssertionError("state file used in reconcile/approve mode")
    monkeypatch.setattr(odoo_extract, "load_state", boom)
    monkeypatch.setattr(odoo_extract, "save_state", boom)


# --- Foundational: argument rules (T010) -----------------------------------------------------------


@pytest.mark.parametrize("argv", [
    ["--reconcile", "--full"],
    ["--reconcile", "--approve-snapshot", SNAP, "--volume", VOLUME],
    ["--approve-snapshot", SNAP],
    ["--approve-snapshot", "crm_lead_ids_2026-12-24", "--volume", VOLUME],
    ["--approve-snapshot", "sale_order_ids_20261224T060000Z", "--volume", VOLUME],
    ["--reason", "why"],
    ["--reconcile", "--reason", "why"],
])
def test_cli_rules(argv, odoo, uploader, paths, capsys):
    with pytest.raises(SystemExit) as ei:
        odoo_extract.main(["--out", str(paths.out), *argv])
    assert ei.value.code == 2
    assert odoo.requests == []
    assert uploader.uploads == [] and uploader.volumes == []
    assert all_files(paths.out) == []
    assert "error" in capsys.readouterr().err


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("mode", ["reconcile", "approve"])
def test_reconcile_and_approve_never_open_state(existing, mode, odoo, uploader, paths, no_state, capsys):
    if existing:
        paths.state.write_text('{"crm.lead": "2026-12-01 00:00:00"}', encoding="utf-8")
    before = paths.state.read_bytes() if existing else None
    argv = ["--reconcile"] if mode == "reconcile" else ["--approve-snapshot", SNAP]
    code = odoo_extract.main(["--out", str(paths.out), "--state", str(paths.state), "--volume", VOLUME, *argv])
    assert code == 0
    if existing:
        assert paths.state.read_bytes() == before
    else:
        assert not paths.state.exists()


# --- helpers for reconcile runs ---------------------------------------------------------------------

FIXED_NOW = datetime(2026, 12, 24, 6, 0, 0, tzinfo=timezone.utc)
STAMP = "20261224T060000Z"


class _FixedDatetime(datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_NOW if tz is not None else FIXED_NOW.replace(tzinfo=None)


@pytest.fixture
def fixed_now(monkeypatch):
    monkeypatch.setattr(odoo_extract, "datetime", _FixedDatetime)
    return FIXED_NOW


@pytest.fixture
def reconcile(paths, odoo):
    """reconcile(*extra) -> exit code of `--reconcile --out <tmp> --state <tmp>` plus extra arguments."""
    def run(*extra):
        return odoo_extract.main(["--reconcile", "--out", str(paths.out), "--state", str(paths.state), *extra])
    return run


def seed_default(odoo):
    odoo.seed_ids("crm.lead", [5, 3, 1, 2, 4], archived=[2, 4])
    odoo.seed_ids("res.partner", [10, 11, 12, 13], archived=[11], companies=[10, 11, 12])


SNAPSHOT_RESULT_FIELDS = {"model", "snapshot_id", "started_at", "expected_count", "ids", "file", "upload",
                          "duration_s", "status"}
STARTED_AT = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")


# --- User Story 1: snapshot files (T015) --------------------------------------------------------------


def test_fr005_snapshot_file_format(odoo, reconcile, paths, capsys):
    seed_default(odoo)
    assert reconcile() == 0
    files = snapshot_files(paths.out)
    assert [f.parent.name for f in files] == ["crm_lead", "res_partner"]
    stamps = {f.stem.split("_ids_")[1] for f in files}
    assert len(stamps) == 1 and re.fullmatch(r"\d{8}T\d{6}Z", stamps.pop())
    expected_ids = {"crm_lead": [1, 2, 3, 4, 5], "res_partner": [10, 11, 12]}
    for f in files:
        assert f.read_bytes().endswith(b"\n") and b"\r\n" not in f.read_bytes()
        rows = read_jsonl(f)
        assert [r["row_type"] for r in rows] == ["id"] * (len(rows) - 1) + ["end"]
        assert [r["id"] for r in rows[:-1]] == expected_ids[f.parent.name]
        assert rows[-1]["id"] is None
        meta = {(r["snapshot_id"], r["model"], r["started_at"], r["expected_count"], r["actual_count"],
                 r["_extracted_at"]) for r in rows}
        assert len(meta) == 1
        sid, model, started_at, expected, actual, _ = meta.pop()
        assert sid == f.stem
        assert model == {"crm_lead": "crm.lead", "res_partner": "res.partner"}[f.parent.name]
        assert STARTED_AT.match(started_at)
        assert expected == actual == len(expected_ids[f.parent.name])
        assert set(rows[0]) == {"row_type", "snapshot_id", "model", "started_at", "expected_count",
                                "actual_count", "id", "_extracted_at"}
    assert not [p for p in all_files(paths.out) if p.name.endswith(".tmp")]


def test_fr005_empty_scope_end_row_only(odoo, reconcile, paths):
    assert reconcile() == 0
    for f in snapshot_files(paths.out):
        rows = read_jsonl(f)
        assert len(rows) == 1
        assert rows[0]["row_type"] == "end" and rows[0]["id"] is None
        assert rows[0]["expected_count"] == rows[0]["actual_count"] == 0


def test_fr002_archived_ids_included(odoo, reconcile, paths):
    seed_default(odoo)
    assert reconcile() == 0
    lead_ids = [r["id"] for r in read_jsonl(snapshot_files(paths.out, "crm.lead")[0]) if r["row_type"] == "id"]
    partner_ids = [r["id"] for r in read_jsonl(snapshot_files(paths.out, "res.partner")[0]) if r["row_type"] == "id"]
    assert {2, 4} <= set(lead_ids) and 11 in partner_ids and 13 not in partner_ids
    assert odoo.requests
    for model, method, body in odoo.requests:
        assert method in {"search_count", "search"}
        assert body["context"] == {"active_test": False}
        assert body["domain"] == odoo_extract.MODELS[model][0]
        if method == "search":
            assert body["order"] == "id asc"


def test_us1_paging(odoo, reconcile, paths, monkeypatch):
    monkeypatch.setattr(odoo_extract, "ID_PAGE", 2)
    odoo.seed_ids("crm.lead", [1, 2, 3, 4, 5])
    assert reconcile() == 0
    searches = odoo.calls("crm.lead", "search")
    assert [b["offset"] for _, _, b in searches] == [0, 2, 4]
    assert all(b["limit"] == 2 for _, _, b in searches)
    rows = read_jsonl(snapshot_files(paths.out, "crm.lead")[0])
    assert [r["id"] for r in rows if r["row_type"] == "id"] == [1, 2, 3, 4, 5]


def test_reconcile_upload_paths(odoo, uploader, reconcile, paths):
    seed_default(odoo)
    assert reconcile("--volume", VOLUME) == 0
    files = snapshot_files(paths.out)
    assert uploader.volumes == [VOLUME]
    assert uploader.overwrite == [False]  # a published snapshot is never overwritten in the volume either
    assert [(p, rel) for p, rel in uploader.uploads] == [
        (f, f"odoo_reconcile/snapshots/{f.parent.name}/{f.name}") for f in files]
    assert not any(rel.startswith("odoo/") for _, rel in uploader.uploads)
    # crm.lead is uploaded before any res.partner request (FR-008, contracts/snapshot-files.md)
    lead_requests = len(odoo.calls("crm.lead"))
    assert uploader.odoo_requests_at_upload[0] == lead_requests
    assert all(m == "crm.lead" for m, _, _ in odoo.requests[:lead_requests])
    assert not (paths.out / "odoo").exists()


# --- User Story 2: nothing doubtful is published (T021, T022) ---------------------------------------


def _result(events, model):
    return next(e for e in by_event(events, "snapshot_result") if e["model"] == model)


def test_us2_1_failed_page_publishes_nothing(odoo, uploader, reconcile, paths, monkeypatch, capsys):
    monkeypatch.setattr(odoo_extract, "ID_PAGE", 2)
    odoo.seed_ids("crm.lead", [1, 2, 3, 4, 5])
    odoo.seed_ids("res.partner", [10])
    odoo.queue("crm.lead", "search", [1, 2], 503, 503, 503, 503, 503)
    assert reconcile("--volume", VOLUME) == 1
    assert all_files(paths.out) == []  # no final-named and no temporary file
    assert uploader.uploads == []
    assert odoo.calls("res.partner") == []
    events = stderr_events(capsys)
    result = _result(events, "crm.lead")
    assert result["status"] == "failed" and result["level"] == "ERROR"
    assert result["file"] is None and result["upload"] == "not_attempted"
    assert result["ids"] == 2 and result["expected_count"] == 5
    assert "OdooRetryExhausted" in result["error"]
    assert [e["model"] for e in by_event(events, "snapshot_result")] == ["crm.lead"]


def test_fr004_count_mismatch(odoo, uploader, reconcile, paths, capsys):
    odoo.seed_ids("crm.lead", range(1, 701))
    odoo.queue("crm.lead", "search_count", (200, 701))
    assert reconcile("--volume", VOLUME) == 1
    assert all_files(paths.out) == [] and uploader.uploads == []
    result = _result(stderr_events(capsys), "crm.lead")
    assert result["error"] == "SnapshotIncomplete: crm.lead read 700 of 701 ids"
    assert result["ids"] == 700 and result["expected_count"] == 701


def test_fr004_duplicate_ids(odoo, uploader, reconcile, paths, capsys):
    odoo.queue("crm.lead", "search_count", (200, 5))
    odoo.queue("crm.lead", "search", [1, 2, 2, 3, 4])
    assert reconcile("--volume", VOLUME) == 1
    assert all_files(paths.out) == [] and uploader.uploads == []
    result = _result(stderr_events(capsys), "crm.lead")
    assert result["error"].startswith("SnapshotIncomplete: crm.lead read 5 of 5 ids, 1 duplicate")


def test_fr004_snapshot_incomplete_raised_by_read_ids(odoo, make_client):
    odoo.queue("crm.lead", "search_count", (200, 3))
    odoo.queue("crm.lead", "search", [1, 2])
    with pytest.raises(odoo_extract.SnapshotIncomplete, match="crm.lead read 2 of 3 ids"):
        odoo_extract.read_ids(make_client(), "crm.lead")


@pytest.mark.parametrize("answer", [-1, "7", True, {"ids": [1]}])
def test_fr004_malformed_answers_fail(odoo, make_client, answer):
    method = "search_count" if not isinstance(answer, dict) else "search"
    if method == "search":
        odoo.queue("crm.lead", "search_count", (200, 1))
    odoo.queue("crm.lead", method, (200, answer))
    with pytest.raises(odoo_extract.SnapshotIncomplete):
        odoo_extract.read_ids(make_client(), "crm.lead")


def test_never_overwrite_existing_snapshot(odoo, uploader, reconcile, paths, fixed_now, capsys):
    odoo.seed_ids("crm.lead", [1, 2])
    existing = paths.out / "odoo_reconcile" / "snapshots" / "crm_lead" / f"crm_lead_ids_{STAMP}.jsonl"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"published earlier\n")
    assert reconcile("--volume", VOLUME) == 1
    assert existing.read_bytes() == b"published earlier\n"
    assert all_files(paths.out) == [existing]
    assert uploader.uploads == []
    result = _result(stderr_events(capsys), "crm.lead")
    assert "FileExistsError" in result["error"] and result["file"] is None


def test_never_overwrite_file_appearing_during_write(odoo, uploader, reconcile, paths, fixed_now, monkeypatch):
    """A final-named file that appears while the temporary file is written is not replaced either."""
    odoo.seed_ids("crm.lead", [1])
    target = paths.out / "odoo_reconcile" / "snapshots" / "crm_lead" / f"crm_lead_ids_{STAMP}.jsonl"
    real_fsync = odoo_extract.os.fsync

    def fsync_then_race(fd):
        real_fsync(fd)
        target.write_bytes(b"other writer\n")
    monkeypatch.setattr(odoo_extract.os, "fsync", fsync_then_race)
    assert reconcile("--volume", VOLUME) == 1
    assert target.read_bytes() == b"other writer\n"
    assert all_files(paths.out) == [target]


def test_never_overwrite_file_appearing_after_check(odoo, uploader, reconcile, paths, fixed_now, monkeypatch):
    """Every existence check loses the race: the other writer's file appears just after each check looked.
    Publication itself must still refuse to replace it (no check-then-rename window)."""
    odoo.seed_ids("crm.lead", [1])
    target = paths.out / "odoo_reconcile" / "snapshots" / "crm_lead" / f"crm_lead_ids_{STAMP}.jsonl"
    real_exists = Path.exists

    def exists_then_race(self, *a, **k):
        if self != target:
            return real_exists(self, *a, **k)
        if not real_exists(self):
            target.write_bytes(b"other writer\n")
        return False
    monkeypatch.setattr(odoo_extract.Path, "exists", exists_then_race)
    assert reconcile("--volume", VOLUME) == 1
    monkeypatch.undo()
    assert target.read_bytes() == b"other writer\n"
    assert all_files(paths.out) == [target]
    assert uploader.uploads == []


def test_concurrent_writers_use_separate_temp_files(tmp_path, monkeypatch):
    """Two writers of the same snapshot name: a second writer that fails mid-write cannot truncate or delete the
    first writer's temporary file, and the first one publishes exactly its own rows."""
    real_fsync = odoo_extract.os.fsync
    calls = []

    def fsync(fd):
        calls.append(fd)
        if len(calls) == 1:  # writer A has written its rows; writer B starts on the same name and fails
            real_fsync(fd)
            with pytest.raises(OSError, match="writer B disk full"):
                odoo_extract.write_snapshot([9], tmp_path, "crm.lead", STAMP, "2026-12-24 06:00:00", 1, "B")
            return None
        raise OSError("writer B disk full")
    monkeypatch.setattr(odoo_extract.os, "fsync", fsync)
    path = odoo_extract.write_snapshot([1, 2, 3], tmp_path, "crm.lead", STAMP, "2026-12-24 06:00:00", 3, "A")
    rows = read_jsonl(path)
    assert [r["id"] for r in rows] == [1, 2, 3, None]
    assert {r["_extracted_at"] for r in rows} == {"A"}
    assert all_files(tmp_path) == [path]


def test_second_writer_of_same_name_fails(tmp_path):
    first = odoo_extract.write_snapshot([1], tmp_path, "crm.lead", STAMP, "2026-12-24 06:00:00", 1, "A")
    before = first.read_bytes()
    with pytest.raises(FileExistsError, match="never overwritten"):
        odoo_extract.write_snapshot([2], tmp_path, "crm.lead", STAMP, "2026-12-24 06:00:00", 1, "B")
    assert first.read_bytes() == before
    assert all_files(tmp_path) == [first]


def test_snapshot_upload_never_overwrites(monkeypatch, tmp_path):
    """make_uploader(volume, overwrite=False), used for snapshots, asks the Files API not to overwrite; the
    default (F2 record extracts) is unchanged (stand-in databricks.sdk module, no network)."""
    import sys
    import types

    calls = []

    class FakeFiles:
        def upload(self, path, fh, overwrite):
            calls.append((path, overwrite))

    class FakeWorkspaceClient:
        def __init__(self):
            self.files = FakeFiles()

    sdk = types.ModuleType("databricks.sdk")
    sdk.WorkspaceClient = FakeWorkspaceClient
    monkeypatch.setitem(sys.modules, "databricks", types.ModuleType("databricks"))
    monkeypatch.setitem(sys.modules, "databricks.sdk", sdk)
    local = tmp_path / "f.jsonl"
    local.write_bytes(b"{}\n")
    odoo_extract.make_uploader("/V", overwrite=False)(local, "odoo_reconcile/snapshots/crm_lead/s.jsonl")
    odoo_extract.make_uploader("/V")(local, "odoo/crm_tag/f.jsonl")
    assert calls == [("/V/odoo_reconcile/snapshots/crm_lead/s.jsonl", False), ("/V/odoo/crm_tag/f.jsonl", True)]


def test_f2_uploads_still_overwrite(odoo, uploader, run_extract):
    assert run_extract("--volume", VOLUME) == 0
    assert uploader.overwrite == [True]


class _NoLinkWinError(OSError):
    """os.link on a Windows volume without hard links (FAT/exFAT, some SMB shares): ERROR_NOT_SUPPORTED."""
    winerror = 50


@pytest.mark.parametrize("error", [OSError(errno.EPERM, "Operation not permitted"),
                                   OSError(errno.ENOTSUP, "Operation not supported"), _NoLinkWinError("unsupported")],
                         ids=["EPERM", "ENOTSUP", "winerror50"])
def test_publish_without_hard_links(tmp_path, monkeypatch, error):
    """Claude round-2 warn 1: on a file system without hard links, the snapshot is published by exclusive
    create of the final name, with the same bytes as the hard-link path and no temporary file left."""
    normal = odoo_extract.write_snapshot([3, 1, 2], tmp_path / "a", "crm.lead", STAMP, "2026-12-24 06:00:00", 3, "x")

    def no_link(*_a):
        raise error
    monkeypatch.setattr(odoo_extract.os, "link", no_link)
    path = odoo_extract.write_snapshot([3, 1, 2], tmp_path / "b", "crm.lead", STAMP, "2026-12-24 06:00:00", 3, "x")
    assert path.read_bytes() == normal.read_bytes()
    assert all_files(tmp_path / "b") == [path]
    with pytest.raises(FileExistsError, match="never overwritten"):
        odoo_extract.write_snapshot([9], tmp_path / "b", "crm.lead", STAMP, "2026-12-24 06:00:00", 1, "y")
    assert path.read_bytes() == normal.read_bytes()


def test_publish_without_hard_links_never_overwrites_racing_file(tmp_path, monkeypatch):
    """The fallback's exclusive create also refuses a final-named file that appeared after the existence check."""
    target = tmp_path / odoo_extract.snapshot_rel_path("crm.lead", STAMP)

    def no_link_and_race(*_a):
        target.write_bytes(b"other writer\n")
        raise OSError(errno.EPERM, "Operation not permitted")
    monkeypatch.setattr(odoo_extract.os, "link", no_link_and_race)
    with pytest.raises(FileExistsError, match="never overwritten"):
        odoo_extract.write_snapshot([1], tmp_path, "crm.lead", STAMP, "2026-12-24 06:00:00", 1, "x")
    assert target.read_bytes() == b"other writer\n"
    assert all_files(tmp_path) == [target]


def test_publish_without_hard_links_removes_partial_file(tmp_path, monkeypatch):
    """A fallback copy that fails removes this writer's own partial final file and its temporary file."""
    real_fsync = odoo_extract.os.fsync
    calls = []

    def fsync(fd):
        calls.append(fd)
        if len(calls) == 2:  # the fsync of the final file
            raise OSError("disk full")
        real_fsync(fd)
    def no_link(*_a):
        raise OSError(errno.ENOSYS, "Function not implemented")
    monkeypatch.setattr(odoo_extract.os, "fsync", fsync)
    monkeypatch.setattr(odoo_extract.os, "link", no_link)
    with pytest.raises(OSError, match="disk full"):
        odoo_extract.write_snapshot([1, 2], tmp_path, "crm.lead", STAMP, "2026-12-24 06:00:00", 2, "x")
    assert all_files(tmp_path) == []


def test_write_snapshot_removes_temp_on_failure(tmp_path, monkeypatch):
    def broken_link(*_a):
        raise OSError("disk full")
    monkeypatch.setattr(odoo_extract.os, "link", broken_link)
    with pytest.raises(OSError, match="disk full"):
        odoo_extract.write_snapshot([1, 2], tmp_path, "crm.lead", STAMP, "2026-12-24 06:00:00", 2, "x")
    assert all_files(tmp_path) == []


def test_write_snapshot_temp_cleanup_failure_still_raises(tmp_path, monkeypatch):
    def broken_link(*_a):
        raise OSError("disk full")

    def broken_unlink(self, *a, **k):
        raise OSError("locked")
    monkeypatch.setattr(odoo_extract.os, "link", broken_link)
    monkeypatch.setattr(odoo_extract.Path, "unlink", broken_unlink)
    with pytest.raises(OSError, match="disk full"):
        odoo_extract.write_snapshot([1], tmp_path, "crm.lead", STAMP, "2026-12-24 06:00:00", 1, "x")


def test_edge_earlier_model_stays_published(odoo, uploader, reconcile, paths, capsys):
    seed_default(odoo)
    uploader.fail_on = "res.partner"
    assert reconcile("--volume", VOLUME) == 1
    lead_file = snapshot_files(paths.out, "crm.lead")[0]
    assert lead_file.exists()
    assert [rel for _, rel in uploader.uploads] == [f"odoo_reconcile/snapshots/crm_lead/{lead_file.name}"]
    events = stderr_events(capsys)
    assert _result(events, "crm.lead")["upload"] == "uploaded"
    partner = _result(events, "res.partner")
    assert partner["status"] == "failed" and partner["upload"] == "failed"
    summary = events[-1]
    assert summary["event"] == "run_summary" and summary["result"] == "failed"
    assert summary["snapshots_published"] == 1 and summary["files_uploaded"] == 1


def test_fr007_retry_and_auth(odoo, uploader, reconcile, paths, capsys, sleeps, fake_key):
    seed_default(odoo)
    odoo.queue("crm.lead", "search", 503)
    assert reconcile("--volume", VOLUME) == 0
    events = stderr_events(capsys)
    (retry,) = by_event(events, "odoo_retry")
    assert retry["model"] == "crm.lead" and retry["operation"] == "search" and retry["reason"] == "http_503"
    assert len(sleeps.waits) == 1

    odoo.requests.clear()
    odoo.queue("crm.lead", "search_count", 401)
    assert reconcile("--volume", VOLUME) == 1
    assert len(odoo.requests) == 1 and len(sleeps.waits) == 1  # no retry on 401
    captured = capsys.readouterr()
    assert "OdooAuthError" in captured.err
    assert fake_key not in captured.err


def test_reconcile_missing_config_exit_1(odoo, uploader, reconcile, paths, capsys, monkeypatch):
    """contracts/cli.md: missing or invalid Odoo configuration in reconcile mode exits 1 (tasks-review warning)."""
    monkeypatch.delenv("ODOO_API_KEY")
    assert reconcile("--volume", VOLUME) == 1
    events = stderr_events(capsys)
    assert [e["event"] for e in events] == ["run_start", "run_summary"]  # contracts/log-events.md: run_start once
    assert events[0]["mode"] == "reconcile" and events[0]["retry"] is None and events[0]["models"] == 2
    assert events[1]["mode"] == "reconcile" and events[1]["result"] == "failed"
    assert "Set ODOO_API_KEY" in events[1]["error"]
    monkeypatch.setenv("ODOO_API_KEY", "k")
    monkeypatch.setenv("ODOO_RETRY_ATTEMPTS", "zero")
    assert reconcile("--volume", VOLUME) == 1
    events = stderr_events(capsys)
    assert [e["event"] for e in events] == ["run_start", "run_summary"]
    assert events[0]["retry"] is None
    assert "OdooConfigError" in events[-1]["error"]
    assert odoo.requests == [] and uploader.uploads == [] and all_files(paths.out) == []


def test_reconcile_interrupt_writes_summary(odoo, uploader, reconcile, paths, capsys):
    """contracts/cli.md exit 130: the summary is written, then KeyboardInterrupt is re-raised (tasks-review warning)."""
    seed_default(odoo)
    uploader.fail_on = "crm.lead"
    uploader.exception = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        reconcile("--volume", VOLUME)
    events = stderr_events(capsys)
    assert events[-1]["event"] == "run_summary" and events[-1]["result"] == "interrupted"
    assert events[-1]["mode"] == "reconcile" and "KeyboardInterrupt" in events[-1]["error"]
    result = _result(events, "crm.lead")
    assert result["status"] == "failed" and result["upload"] == "failed"
    assert odoo.calls("res.partner") == []


def test_fr016_approve_helper(odoo, uploader, paths, monkeypatch, capsys):
    monkeypatch.delenv("ODOO_API_KEY")
    for var in [v for v in os.environ if v.startswith("ODOO_")]:
        monkeypatch.delenv(var)

    def no_client(*_a, **_k):
        raise AssertionError("approve mode must not build an Odoo client")
    monkeypatch.setattr(odoo_extract, "OdooClient", no_client)
    monkeypatch.setattr(odoo_extract.getpass, "getuser", lambda: "tester")
    code = odoo_extract.main(["--approve-snapshot", SNAP, "--volume", VOLUME, "--reason", "x",
                              "--out", str(paths.out)])
    assert code == 0
    path = paths.out / "odoo_reconcile" / "approvals" / f"approve_{SNAP}.jsonl"
    (row,) = read_jsonl(path)
    assert set(row) == {"snapshot_id", "model", "approved_at", "approved_by", "reason"}
    assert row["snapshot_id"] == SNAP and row["model"] == "crm.lead"
    assert row["approved_by"] == "tester" and row["reason"] == "x"
    assert STARTED_AT.match(row["approved_at"])
    assert uploader.volumes == [VOLUME]
    assert uploader.uploads == [(path, f"odoo_reconcile/approvals/approve_{SNAP}.jsonl")]
    assert odoo.requests == []
    events = stderr_events(capsys)
    (approval,) = by_event(events, "approval_result")
    assert approval["status"] == "ok" and approval["upload"] == "uploaded" and approval["model"] == "crm.lead"


def test_fr016_approve_res_partner_and_unknown_user(odoo, uploader, paths, monkeypatch):
    def no_user():
        raise OSError("no login name")
    monkeypatch.setattr(odoo_extract.getpass, "getuser", no_user)
    sid = "res_partner_ids_20261224T060000Z"
    assert odoo_extract.main(["--approve-snapshot", sid, "--volume", VOLUME, "--out", str(paths.out)]) == 0
    (row,) = read_jsonl(paths.out / "odoo_reconcile" / "approvals" / f"approve_{sid}.jsonl")
    assert row["model"] == "res.partner" and row["approved_by"] == "unknown" and row["reason"] is None


def test_fr016_approve_upload_fails(odoo, uploader, paths, capsys):
    uploader.fail_on = "approvals"
    assert odoo_extract.main(["--approve-snapshot", SNAP, "--volume", VOLUME, "--out", str(paths.out)]) == 1
    events = stderr_events(capsys)
    (approval,) = by_event(events, "approval_result")
    assert approval["status"] == "failed" and approval["upload"] == "failed" and approval["level"] == "ERROR"
    assert approval["error"] == "RuntimeError: simulated upload failure"
    assert events[-1]["event"] == "run_summary" and events[-1]["result"] == "failed"
    assert events[-1]["error"] == approval["error"]  # as F2: one "<Type>: <message>", not wrapped again
    assert events[-1]["files_uploaded"] == 0


def test_fr016_approve_interrupted(odoo, uploader, paths, capsys):
    uploader.fail_on = "approvals"
    uploader.exception = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        odoo_extract.main(["--approve-snapshot", SNAP, "--volume", VOLUME, "--out", str(paths.out)])
    events = stderr_events(capsys)
    assert by_event(events, "approval_result")[0]["status"] == "failed"
    assert events[-1]["result"] == "interrupted"


class _Clock(datetime):
    now_value = FIXED_NOW

    @classmethod
    def now(cls, tz=None):
        return cls.now_value


def test_approval_file_never_overwritten(odoo, uploader, paths, monkeypatch, capsys):
    """Codex and Claude round-2 findings: approving the same snapshot again keeps the first approval file and its
    approved_at, locally and in the volume (uploads use overwrite=False), so a full refresh orders approvals as
    the first run did (FR-020)."""
    monkeypatch.setattr(odoo_extract, "datetime", _Clock)
    path = paths.out / "odoo_reconcile" / "approvals" / f"approve_{SNAP}.jsonl"
    rel = f"odoo_reconcile/approvals/approve_{SNAP}.jsonl"
    argv = ["--approve-snapshot", SNAP, "--volume", VOLUME, "--out", str(paths.out)]
    assert odoo_extract.main([*argv, "--reason", "first"]) == 0
    first = path.read_bytes()
    assert read_jsonl(path)[0]["approved_at"] == "2026-12-24 06:00:00"
    monkeypatch.setattr(_Clock, "now_value", datetime(2026, 12, 27, 8, 0, 0, tzinfo=timezone.utc))
    assert odoo_extract.main([*argv, "--reason", "again"]) == 0  # e.g. a retry after a failed upload
    assert path.read_bytes() == first
    assert uploader.overwrite == [False, False]
    assert uploader.uploads == [(path, rel), (path, rel)]
    results = by_event(stderr_events(capsys), "approval_result")
    assert [(r["approved_at"], r["existing"], r["status"]) for r in results] == [
        ("2026-12-24 06:00:00", False, "ok"), ("2026-12-24 06:00:00", True, "ok")]
    assert all_files(paths.out) == [path]


# --- User Story 4: operations (T037, T038) ------------------------------------------------------------


def test_us4_1_sc003_request_budget(odoo, uploader, reconcile, paths, fake_clock, capsys):
    odoo.seed_ids("crm.lead", range(1, 701), archived=range(1, 701, 7))
    odoo.seed_ids("res.partner", range(1001, 1151))
    assert reconcile("--volume", VOLUME) == 0
    assert len(uploader.uploads) == 2
    assert all(rel.startswith("odoo_reconcile/snapshots/") for _, rel in uploader.uploads)
    assert len(odoo.requests) == 4
    assert [(m, meth) for m, meth, _ in odoo.requests] == [
        ("crm.lead", "search_count"), ("crm.lead", "search"), ("res.partner", "search_count"), ("res.partner", "search")]
    events = stderr_events(capsys)
    assert [e["ids"] for e in by_event(events, "snapshot_result")] == [700, 150]
    summary = events[-1]
    assert summary["event"] == "run_summary" and summary["duration_s"] < 30
    assert summary["duration_s"] == pytest.approx(8.0)  # 4 requests x 2 s


@pytest.mark.parametrize("volume", [True, False])
@pytest.mark.parametrize("fail", [False, True])
def test_us4_2_sc007_state_bytes_unchanged(odoo, uploader, reconcile, paths, volume, fail, no_state):
    seed_default(odoo)
    paths.state.write_bytes(b'{"crm.lead": "2026-12-01 00:00:00"}\r\n')
    before = paths.state.read_bytes()
    if fail:
        odoo.queue("res.partner", "search_count", 401)
    code = reconcile(*(["--volume", VOLUME] if volume else []))
    assert code == (1 if fail else 0)
    assert paths.state.read_bytes() == before


def test_us4_3_no_volume_local_only(odoo, uploader, reconcile, paths, capsys):
    seed_default(odoo)
    assert reconcile() == 0
    assert uploader.volumes == [] and uploader.uploads == []
    events = stderr_events(capsys)
    assert {e["upload"] for e in by_event(events, "snapshot_result")} == {"skipped_no_volume"}
    assert events[-1]["snapshots_published"] == 2 and events[-1]["files_uploaded"] == 0
    assert len(snapshot_files(paths.out)) == 2


def test_fr009_sc008_log_events(odoo, uploader, reconcile, paths, capsys, monkeypatch):
    seed_default(odoo)
    assert reconcile("--volume", VOLUME) == 0
    events = stderr_events(capsys)  # every line is valid JSON
    start = events[0]
    assert start["event"] == "run_start" and start["mode"] == "reconcile"
    assert "state_path" not in start and "snapshot_id" not in start
    assert start["models"] == 2 and start["volume"] == VOLUME and start["retry"]["attempts"] == 5
    results = by_event(events, "snapshot_result")
    assert [r["model"] for r in results] == ["crm.lead", "res.partner"]
    for r in results:
        assert set(r) - {"ts", "level", "logger", "event"} == SNAPSHOT_RESULT_FIELDS
        assert r["level"] == "INFO" and r["status"] == "ok" and r["upload"] == "uploaded"
        assert r["ids"] == r["expected_count"] and STARTED_AT.match(r["started_at"])
        assert r["snapshot_id"] == Path(r["file"]).stem
        assert isinstance(r["duration_s"], float)
    summary = events[-1]
    assert summary["event"] == "run_summary" and summary["level"] == "INFO"
    assert {k: summary[k] for k in ("mode", "result", "models_processed", "models_total", "records_total",
                                    "files_uploaded", "snapshots_published")} == {
        "mode": "reconcile", "result": "succeeded", "models_processed": 2, "models_total": 2,
        "records_total": 8, "files_uploaded": 2, "snapshots_published": 2}
    assert "error" not in summary

    # a failed model: ERROR line with the redacted error
    odoo.queue("crm.lead", "search_count", (200, 7))
    assert reconcile("--volume", VOLUME) == 1
    events = stderr_events(capsys)
    (failed,) = by_event(events, "snapshot_result")
    assert failed["level"] == "ERROR" and failed["status"] == "failed"
    assert set(failed) - {"ts", "level", "logger", "event"} == SNAPSHOT_RESULT_FIELDS | {"error"}
    assert events[-1]["level"] == "ERROR" and events[-1]["snapshots_published"] == 0

    # an approve run
    assert odoo_extract.main(["--approve-snapshot", SNAP, "--volume", VOLUME, "--out", str(paths.out)]) == 0
    events = stderr_events(capsys)
    assert [e["event"] for e in events] == ["run_start", "approval_result", "run_summary"]
    assert events[0]["mode"] == "approve" and events[0]["snapshot_id"] == SNAP and events[0]["volume"] == VOLUME
    assert not {"state_path", "models", "retry"} & set(events[0])
    assert set(events[1]) - {"ts", "level", "logger", "event"} == {"snapshot_id", "model", "file", "approved_at",
                                                                  "existing", "upload", "status"}
    assert STARTED_AT.match(events[1]["approved_at"]) and events[1]["existing"] is False
    assert events[2]["mode"] == "approve" and events[2]["files_uploaded"] == 1
    assert events[2]["models_processed"] == events[2]["models_total"] == events[2]["records_total"] == 0
    assert "snapshots_published" not in events[2]


F2_RUN_START_FIELDS = {"mode", "volume", "state_path", "models", "retry"}
F2_RUN_SUMMARY_FIELDS = {"result", "models_processed", "models_total", "records_total", "files_uploaded", "duration_s"}


@pytest.mark.parametrize("full", [False, True])
def test_fr010_incremental_unchanged(odoo, run_extract, capsys, full):
    """Incremental and full runs emit exactly the F2 fields: no snapshot fields, no mode in run_summary."""
    assert run_extract(*(["--full"] if full else [])) == 0
    events = stderr_events(capsys)
    common = {"ts", "level", "logger", "event"}
    assert set(events[0]) - common == F2_RUN_START_FIELDS
    assert events[0]["mode"] == ("full" if full else "incremental")
    assert set(events[-1]) - common == F2_RUN_SUMMARY_FIELDS
    assert not by_event(events, "snapshot_result") and not by_event(events, "approval_result")
