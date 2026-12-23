"""The workspace resources of F12, checked without Spark or a workspace: wiring only, nothing here has run there."""
from __future__ import annotations

import runpy
import sys
import types
from pathlib import Path

import yaml

import stream_ingest_lib as ingest

ROOT = Path(__file__).resolve().parent.parent
PIPELINE = ROOT / "src" / "pipeline" / "retail_stream_pipeline.py"
BUNDLE = yaml.safe_load((ROOT / "stream" / "databricks.yml").read_text())


def test_the_pipeline_uses_the_shared_source_and_transformation(monkeypatch):
    declared, calls, asked = {}, [], []

    def table(**kwargs):
        declared.update(kwargs)
        return lambda function: declared.setdefault("function", function)

    dp = types.ModuleType("pyspark.pipelines")
    dp.table = table
    dp.expect = lambda name, rule: lambda function: declared.setdefault("expect", (name, rule)) and function
    pyspark = types.ModuleType("pyspark")
    pyspark.pipelines = dp
    monkeypatch.setitem(sys.modules, "pyspark", pyspark)
    monkeypatch.setitem(sys.modules, "pyspark.pipelines", dp)
    monkeypatch.setattr(ingest, "read_kafka", lambda spark, settings, prefix: calls.append(prefix) or "source")
    monkeypatch.setattr(ingest, "to_bronze", lambda source, settings: (source, settings.authenticated))

    def secret(scope, key):
        asked.append((scope, key))
        return "https://registry.example.com" if key == "schema_registry_url" else "value"

    dbutils = types.SimpleNamespace(secrets=types.SimpleNamespace(get=secret))
    runpy.run_path(str(PIPELINE), init_globals={"dbutils": dbutils, "spark": object()})

    assert declared["function"]() == ("source", True)
    assert calls == [ingest.WORKSPACE_JAAS_PREFIX]
    assert {scope for scope, _ in asked} == {"retail_stream"} and len(asked) == 6
    assert declared["name"] == "bronze_sales_stream"
    assert declared["table_properties"] == {"pipelines.reset.allowed": "false"}
    assert declared["expect"] == ("decoded", "decode_error IS NULL")


def test_the_stream_pipeline_is_continuous_serverless_and_runs_as_the_service_principal():
    pipeline = BUNDLE["resources"]["pipelines"]["retail_stream_pipeline"]

    assert pipeline["continuous"] is True and pipeline["serverless"] is True
    assert pipeline["run_as"] == {"service_principal_name": "${var.stream_service_principal}"}
    assert "default" not in BUNDLE["variables"]["stream_service_principal"]
    assert [lib["notebook"]["path"] for lib in pipeline["libraries"]] == ["../src/pipeline/retail_stream_pipeline.py"]


def test_the_pipeline_dependency_is_the_pinned_client():
    dependencies = BUNDLE["resources"]["pipelines"]["retail_stream_pipeline"]["environment"]["dependencies"]

    for name in ("requirements-stream.txt", "requirements-test.txt"):
        assert dependencies[0] in (ROOT / name).read_text().splitlines(), name


def test_the_daily_bundle_knows_nothing_of_the_stream():
    text = (ROOT / "databricks.yml").read_text()

    for name in ("retail_stream", "01c_stream", "bronze_sales_stream", "stream_service_principal"):
        assert name not in text, name
