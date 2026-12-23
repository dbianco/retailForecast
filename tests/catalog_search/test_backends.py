"""F15: the three backends over fakes; none needs a Databricks package."""
import subprocess
import sys

import pytest

from backends import IndexBackend, LocalBackend, VectorBackend, map_error
from catalog_search_lib import embed
from search_service import BackendExpired, BackendUnavailable, search


def test_local_backend_ranks_the_sample_products_and_labels_itself():
    backend = LocalBackend()
    assert backend.label == "offline demo (word overlap, not semantic)"
    outcome = search(backend, "whole milk dairy", "offline")
    assert outcome.status == "ok" and len(outcome.results) == 10
    assert outcome.results[0].category == "Dairy" and "Milk" in outcome.results[0].product_name


class FakeCursor:
    def __init__(self, rows, log):
        self.rows, self.log = rows, log

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, parameters=None):
        self.log.append((sql, parameters))

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, rows, log):
        self.rows, self.log = rows, log

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return FakeCursor(self.rows, self.log)


def stored(pid, name, category, text, model="embed-model"):
    return (pid, name, category, None, text, list(embed(text)) if text else None, model)


def test_vector_backend_ranks_stored_vectors_and_skips_null_embeddings():
    rows = [stored("P1", "Whole Milk 1L", "Dairy", "Whole Milk 1L Dairy"), stored("P2", "Cola", "Beverages", "Cola Beverages"),
            ("P3", "Broken", "Snacks", None, "Broken Snacks", None, "embed-model")]
    log = []
    backend = VectorBackend(lambda: FakeConnection(rows, log), "workspace", "retail_demo",
                            embed_text=lambda text, model: embed(text))
    result = backend.query("milk dairy", 10)
    assert [r["product_id"] for r in result.rows] == ["P1", "P2"] and result.skipped == 1
    assert "dim_product_embedding" in log[0][0] and "milk" not in log[0][0]


def test_vector_backend_embeds_the_query_with_the_stored_model():
    seen = []
    rows = [stored("P1", "Milk", "Dairy", "Milk Dairy", model="bge-large")]
    backend = VectorBackend(lambda: FakeConnection(rows, []), "workspace", "retail_demo",
                            embed_text=lambda text, model: seen.append(model) or embed(text))
    backend.query("milk", 10)
    assert seen == ["bge-large"]


def test_vector_backend_refuses_mixed_models_and_an_empty_table():
    mixed = [stored("P1", "A", "B", "A B", model="m1"), stored("P2", "C", "D", "C D", model="m2")]
    for rows in (mixed, []):
        backend = VectorBackend(lambda rows=rows: FakeConnection(rows, []), "workspace", "retail_demo",
                                embed_text=lambda t, m: embed(t))
        with pytest.raises(BackendUnavailable):
            backend.query("milk", 10)


def test_vector_backend_rejects_bad_names_and_maps_errors():
    with pytest.raises(ValueError):
        VectorBackend(lambda: None, "work space", "retail_demo")

    def boom():
        raise RuntimeError("401 Unauthorized for milk")

    with pytest.raises(BackendExpired) as excinfo:
        VectorBackend(boom, "workspace", "retail_demo").query("milk", 10)
    assert "milk" not in str(excinfo.value)


class FakeIndex:
    def __init__(self, status, answer=None, error=None):
        self.status, self.answer, self.error, self.calls = status, answer, error, []

    def describe(self):
        return {"status": self.status}

    def similarity_search(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.answer


ANSWER = {"manifest": {"columns": [{"name": n} for n in ("product_id", "product_name", "category", "search_text", "score")]},
          "result": {"data_array": [["P1", "Milk", "Dairy", "Milk Dairy", 0.81], ["P2", "Yogurt", "Dairy", "Yogurt Dairy", 0.5]]}}


def test_index_backend_maps_rows():
    index = FakeIndex({"ready": True, "detailed_state": "ONLINE_NO_PENDING_UPDATE"}, ANSWER)
    result = IndexBackend(index).query("milk", 10)
    assert result.state == "ready" and [r["product_id"] for r in result.rows] == ["P1", "P2"] and result.rows[0]["score"] == 0.81
    assert index.calls[0]["query_text"] == "milk" and index.calls[0]["num_results"] == 10


@pytest.mark.parametrize("status, state", [
    ({"ready": False, "detailed_state": "PROVISIONING_INITIAL_SNAPSHOT"}, "provisioning"),
    ({"ready": False, "detailed_state": "ONLINE_UPDATING_PIPELINE_RESOURCES"}, "syncing"),
    ({"ready": False, "detailed_state": "OFFLINE_FAILED"}, "failed"),
])
def test_index_backend_reports_states_without_querying(status, state):
    index = FakeIndex(status, ANSWER)
    result = IndexBackend(index).query("milk", 10)
    assert result.state == state and result.rows == [] and index.calls == []


def test_index_backend_maps_errors():
    ready = {"ready": True}
    with pytest.raises(BackendUnavailable):
        IndexBackend(FakeIndex(ready, error=RuntimeError("boom"))).query("milk", 10)
    assert isinstance(map_error(RuntimeError("Invalid access token")), BackendExpired)


def test_no_backend_imports_databricks_at_module_load():
    code = ("import sys; sys.path[:0] = ['apps/catalog_search', 'src']; import backends, search_service, settings; "
            "assert not [m for m in sys.modules if m == 'databricks' or m.startswith('databricks.')]")
    subprocess.run([sys.executable, "-c", code], check=True)


def test_vector_backend_counts_every_product_as_skipped_when_no_vector_exists():
    rows = [("P1", "Milk", "Dairy", None, "Milk Dairy", None, "embed-model"),
            ("P2", "Cola", "Beverages", None, "Cola", None, "embed-model")]
    backend = VectorBackend(lambda: FakeConnection(rows, []), "workspace", "retail_demo", embed_text=lambda t, m: embed(t))
    result = backend.query("milk", 10)
    assert result.rows == [] and result.skipped == 2
