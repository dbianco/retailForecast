"""Self-test of the staged F8 validators on SYNTHETIC fixtures.

Everything this module builds is a SYNTHETIC TEST FIXTURE, generated in a pytest temporary
directory at run time. It is NOT a dashboard export, is never written into src/dashboards/ of
the repository, and must never be used as the definition file. Its only purpose is to prove,
offline, that each rule in ../test_dashboard_definition.py accepts a well-formed input and
rejects the matching deliberate break (quickstart section 1).

Not on the default pytest path (testpaths = tests). Run it explicitly:
    python -m pytest -q specs/007-dashboard-as-code/operator/selftest
"""

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

OPERATOR = Path(__file__).resolve().parents[1]
REPO = OPERATOR.parents[2]
SYNTHETIC_MARKER = "SYNTHETIC TEST FIXTURE - not a dashboard export, never use as the definition"


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, OPERATOR / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rules = _load("f8_rules_under_test", "test_dashboard_definition.py")
tool = _load("f8_tool_under_test", "dashboard_tool.py")

# A synthetic SQL file with the same layout features as src/03_dashboard_queries.sql:
# a preamble, headers with trailing "(uses the metric view)", separators and a banner block.
_SYNTHETIC_QUERIES = {
    name: f"SELECT col_{i}, COUNT(*) AS n\nFROM workspace.retail_demo.synthetic_table_{i}\nGROUP BY col_{i};"
    for i, name in enumerate(rules.EXPECTED_NAMES, start=1)
}


def synthetic_sql():
    parts = ["-- SYNTHETIC SQL FIXTURE for the validator self-test.", "-- Catalog and schema: workspace.retail_demo", ""]
    for i, name in enumerate(rules.EXPECTED_NAMES, start=1):
        if i == 7:
            parts += ["-- " + "=" * 75, "-- Synthetic banner block", "-- " + "=" * 75, ""]
        suffix = "  (uses the metric view)" if i in (2, 3) else ""
        parts += ["-- " + "-" * 75, f"-- Dataset {i}: {name}{suffix}", "-- Widget: synthetic", "-- " + "-" * 75]
        parts += [_SYNTHETIC_QUERIES[name], ""]
    return "\n".join(parts)


def synthetic_definition():
    datasets, pages = [], []
    for i, name in enumerate(rules.EXPECTED_NAMES, start=1):
        query = _SYNTHETIC_QUERIES[name].replace("workspace.retail_demo.", "").rstrip(";")
        lines = query.split("\n")
        datasets.append({
            "name": f"syn{i:02d}",
            "displayName": name,
            "queryLines": [line + "\n" for line in lines[:-1]] + [lines[-1]],
        })
    for title, members in (("Retail sales", range(1, 5)), ("Forecast", range(5, 7)), ("B2B", range(7, 11))):
        layout = [{
            "widget": {"name": f"w{i:02d}", "queries": [{"name": "main_query", "query": {"datasetName": f"syn{i:02d}"}}]},
            "position": {"x": 0, "y": i, "width": 2, "height": 2},
        } for i in members]
        pages.append({"name": title.lower().replace(" ", "_"), "displayName": title, "layout": layout})
    return {"_synthetic_fixture": SYNTHETIC_MARKER, "datasets": datasets, "pages": pages}


def canonical(definition):
    return json.dumps(definition, indent=2, ensure_ascii=False) + "\n"


def write_lf(path, text):
    """Write text as UTF-8 bytes with LF line endings (Path.write_text would write CRLF on Windows)."""
    Path(path).write_bytes(text.encode("utf-8"))


# A SYNTHETIC pre-insertion databricks.yml with the shape C-B4 reads (pipeline catalog/schema and
# the demand_forecast base_parameters). The absence and insertion cases use it instead of the
# repository file, so the self-test still runs after landing step L2 has added the entry.
SYNTHETIC_PRE_INSERTION_BUNDLE = """\
# SYNTHETIC TEST FIXTURE - pre-insertion databricks.yml shape, not the repository file
bundle:
  name: synthetic-bundle

resources:
  pipelines:
    retail_pipeline:
      name: synthetic-pipeline
      catalog: workspace
      schema: retail_demo
      serverless: true
      libraries:
        - file:
            path: ./src/pipeline/synthetic_pipeline.sql

  jobs:
    retail_daily:
      name: synthetic-daily
      tasks:
        - task_key: refresh_pipeline
          pipeline_task:
            pipeline_id: ${resources.pipelines.retail_pipeline.id}
        - task_key: demand_forecast
          depends_on:
            - task_key: refresh_pipeline
          notebook_task:
            notebook_path: ./src/synthetic_notebook.py
            base_parameters:
              catalog: workspace
              schema: retail_demo

targets:
  dev:
    mode: development
    default: true
"""


def synthetic_bundle():
    """The synthetic pre-insertion bundle plus the staged snippet, merged in memory."""
    return tool.apply_bundle(SYNTHETIC_PRE_INSERTION_BUNDLE, tool.SNIPPET.read_text(encoding="utf-8"))


def all_cd_problems(definition, text=None, sql=None):
    text = canonical(definition) if text is None else text
    queries = rules.split_sql(synthetic_sql() if sql is None else sql)
    return {
        "C-D1": rules.check_cd1(definition),
        "C-D2": rules.check_cd2(definition),
        "C-D3": rules.check_cd3(definition, queries),
        "C-D4": rules.check_cd4(definition),
        "C-D5": rules.check_cd5(definition),
        "C-D6": rules.check_cd6(definition),
        "C-D7": rules.check_cd7(text),
        "C-D8": rules.check_cd8(text),
    }


def failing(problems):
    return {rule for rule, found in problems.items() if found}


# --- splitter and normaliser ---------------------------------------------------------------


def test_splitter_takes_first_token_and_ignores_banners():
    queries = rules.split_sql(synthetic_sql())
    assert tuple(queries) == rules.EXPECTED_NAMES
    assert "Synthetic banner block" not in rules.normalise(queries["b2b_open_pipeline"])
    assert rules.normalise(queries["b2b_open_pipeline"]).startswith("SELECT col_7")


def test_splitter_rejects_duplicate_names():
    with pytest.raises(AssertionError):
        rules.split_sql("-- Dataset 1: a\nSELECT 1;\n-- Dataset 2: a\nSELECT 2;\n")


def test_normalise_steps():
    raw = "SELECT a  -- comment\n FROM workspace.retail_demo.t\n\tWHERE b = 1 ;\n"
    assert rules.normalise(raw) == "SELECT a FROM t WHERE b = 1"


# --- the well-formed synthetic fixture passes every C-D rule -------------------------------


def test_well_formed_synthetic_fixture_passes():
    assert failing(all_cd_problems(synthetic_definition())) == set()


# --- each deliberate break fails exactly its rule (quickstart section 1) -------------------


def _break(mutate):
    definition = synthetic_definition()
    text = mutate(definition)
    return failing(all_cd_problems(definition, text=text))


def test_rename_a_dataset_fails_cd2():
    def mutate(d):
        d["datasets"][9]["displayName"] = "b2b_lost_reason"
    assert "C-D2" in _break(mutate)


def test_change_a_query_only_in_json_fails_cd3():
    def mutate(d):
        d["datasets"][9]["queryLines"][-1] += " LIMIT 3"
    assert _break(mutate) == {"C-D3"}


def test_same_change_in_both_files_passes_cd3():
    definition = synthetic_definition()
    definition["datasets"][9]["queryLines"][-1] += " LIMIT 3"
    sql = synthetic_sql().replace("GROUP BY col_10;", "GROUP BY col_10 LIMIT 3;")
    assert failing(all_cd_problems(definition, sql=sql)) == set()


@pytest.mark.parametrize("query_lines", [
    None,
    "SELECT col_10, COUNT(*) AS n\nFROM synthetic_table_10\nGROUP BY col_10",
    ["SELECT col_10, COUNT(*) AS n\n", 7, "GROUP BY col_10"],
])
def test_query_lines_must_be_an_array_of_strings_cd3(query_lines):
    """C-D3 compares "".join(queryLines) only; a matching fallback `query` does not count."""
    def mutate(d):
        d["datasets"][9]["query"] = "SELECT col_10, COUNT(*) AS n\nFROM synthetic_table_10\nGROUP BY col_10"
        d["datasets"][9]["queryLines"] = query_lines
    assert _break(mutate) == {"C-D3"}


def test_fixed_location_fails_cd4():
    def mutate(d):
        d["datasets"][0]["queryLines"][1] = "FROM workspace.retail_demo.synthetic_table_1\n"
    assert _break(mutate) == {"C-D4"}


def test_other_three_part_name_fails_cd4():
    def mutate(d):
        d["datasets"][0]["queryLines"][1] = "FROM main.other.synthetic_table_1\n"
    assert "C-D4" in _break(mutate)


@pytest.mark.parametrize("from_clause", [
    "FROM other . demo . sales\n",
    "FROM other .demo. sales\n",
    "FROM other.\n  demo.sales\n",
    "FROM `other`.`demo`.`sales`\n",
    "FROM `other` . `demo` . `sales`\n",
    "FROM `my-catalog`.`my.schema`.`sales table`\n",
    "FROM other.`demo-x`.sales\n",
    "FROM OTHER.Demo.SALES\n",
    "FROM `workspace` . `retail_demo` . synthetic_table_1\n",
    "FROM workspace . retail_demo . synthetic_table_1\n",
])
def test_spaced_or_quoted_three_part_name_fails_cd4(from_clause):
    """C-D4: whitespace around the dots and quoted identifiers do not hide a three-part name."""
    def mutate(d):
        d["datasets"][0]["queryLines"][1] = from_clause
    assert "C-D4" in _break(mutate)


@pytest.mark.parametrize("query", [
    "SELECT t.col FROM synthetic_table_1 AS t",
    "SELECT ROUND(t.col, 2), 1.5 AS x FROM synthetic_table_1 AS t",
    "SELECT a.b.c(1) FROM synthetic_table_1",
    "SELECT `t`.`col` FROM synthetic_table_1 AS t",
])
def test_two_part_names_and_function_calls_are_not_three_part_names(query):
    assert rules.find_three_part_names(query) == []


def test_repository_sql_has_no_three_part_name_after_removing_the_fixed_location():
    """No false positive on the real query text (read only): every query is two-part at most."""
    queries = rules.split_sql(rules.SQL_FILE.read_text(encoding="utf-8"))
    assert queries
    for query in queries.values():
        code = rules.strip_line_comments(query).replace(rules.FIXED_LOCATION + ".", "")
        assert rules.find_three_part_names(code) == []


@pytest.mark.parametrize("raw, expected", [
    ("SELECT '--' FROM t -- note\n;", "SELECT '--' FROM t"),
    ("SELECT \"x--y\" AS b, `c--d` FROM t -- note", "SELECT \"x--y\" AS b, `c--d` FROM t"),
    ("SELECT 'it''s -- here' AS a FROM t -- note", "SELECT 'it''s -- here' AS a FROM t"),
    ("SELECT 'a\\'--b' AS a FROM t -- note", "SELECT 'a\\'--b' AS a FROM t"),
    ("SELECT `a``--b` FROM t -- note", "SELECT `a``--b` FROM t"),
    ("SELECT 1 -- 'quote in a comment\nFROM t", "SELECT 1 FROM t"),
])
def test_normalise_keeps_double_dash_inside_quotes(raw, expected):
    """C-D3: `--` inside a string literal or a quoted identifier is not a comment."""
    assert rules.normalise(raw) == expected


def test_double_dash_in_a_string_does_not_hide_a_three_part_name_cd4():
    def mutate(d):
        d["datasets"][0]["queryLines"] = ["SELECT '--' FROM other.demo.sales"]
    assert "C-D4" in _break(mutate)
    assert rules.check_cd4({"datasets": [{"queryLines": ["SELECT '--' FROM other.demo.sales"]}]})
    assert rules.check_cd4({"datasets": [{"query": "SELECT \"--\", `x--` FROM other.demo.sales"}]})


def test_double_dash_in_a_string_does_not_hide_drift_cd3():
    sql = synthetic_sql().replace(_SYNTHETIC_QUERIES["b2b_lost_reasons"], "SELECT '--' FROM local_sales;")
    definition = synthetic_definition()
    definition["datasets"][9]["queryLines"] = ["SELECT '--' FROM other_table"]
    assert failing(all_cd_problems(definition, sql=sql)) == {"C-D3"}
    definition["datasets"][9]["queryLines"] = ["SELECT '--' FROM local_sales"]
    assert failing(all_cd_problems(definition, sql=sql)) == set()


@pytest.mark.parametrize("planned", rules.FORBIDDEN_PLANNED)
def test_planned_object_fails_cd4(planned):
    def mutate(d):
        d["datasets"][4]["queryLines"][0] = f"SELECT col_5, {planned}, COUNT(*) AS n\n"
    assert "C-D4" in _break(mutate)


@pytest.mark.parametrize("key", ["catalog", "schema"])
def test_location_key_fails_cd5(key):
    def mutate(d):
        d["datasets"][2][key] = "x"
    assert _break(mutate) == {"C-D5"}


def test_fourth_page_fails_cd6():
    def mutate(d):
        d["pages"].append({"name": "extra", "displayName": "Extra", "layout": []})
    assert _break(mutate) == {"C-D6"}


def test_unused_dataset_fails_cd6():
    def mutate(d):
        d["pages"][2]["layout"].pop()
    assert _break(mutate) == {"C-D6"}


def test_widget_reference_to_an_unknown_id_fails_cd6():
    def mutate(d):
        d["pages"][0]["layout"][0]["widget"]["queries"][0]["query"]["datasetName"] = "unknown_id"
    assert _break(mutate) == {"C-D6"}


def test_widget_reference_by_display_name_alone_is_not_usage():
    """Widgets reference datasets by internal `name` (tasks-review warning 2): a displayName does not resolve."""
    def mutate(d):
        d["pages"][0]["layout"][0]["widget"]["queries"][0]["query"]["datasetName"] = "kpis_last_30_days"
    assert _break(mutate) == {"C-D6"}


def test_extra_widget_naming_a_display_name_fails_cd6_even_when_every_dataset_is_used():
    def mutate(d):
        d["pages"][0]["layout"].append({
            "widget": {"name": "w99", "queries": [{"name": "main_query", "query": {"datasetName": "store_scorecard"}}]},
            "position": {"x": 2, "y": 0, "width": 2, "height": 2},
        })
    assert _break(mutate) == {"C-D6"}


def test_dataset_name_outside_widget_queries_is_not_usage_cd6():
    """Only widget queries count as usage: a page-level datasetName with no widget using it fails C-D6."""
    def mutate(d):
        d["pages"][0]["layout"].pop(0)
        d["pages"][0]["datasetName"] = "syn01"
    assert _break(mutate) == {"C-D6"}
    definition = synthetic_definition()
    definition["pages"][0]["layout"].pop(0)
    definition["pages"][0]["datasetName"] = "syn01"
    assert any("not used by any widget" in problem for problem in rules.check_cd6(definition))


@pytest.mark.parametrize("where", ["page", "layout item", "widget spec"])
def test_dataset_name_in_other_page_places_is_not_usage_cd6(where):
    def mutate(d):
        page = d["pages"][0]
        item = page["layout"].pop(0)
        if where == "page":
            page["filters"] = [{"datasetName": "syn01"}]
        elif where == "layout item":
            page["layout"][0]["datasetName"] = "syn01"
        else:
            page["layout"][0]["widget"]["spec"] = {"encodings": {"datasetName": "syn01"}}
        assert item["widget"]["queries"][0]["query"]["datasetName"] == "syn01"
    assert _break(mutate) == {"C-D6"}


def test_duplicate_internal_dataset_names_fail_cd6():
    def mutate(d):
        d["datasets"][1]["name"] = "syn01"
        d["pages"][0]["layout"][1]["widget"]["queries"][0]["query"]["datasetName"] = "syn01"
    assert _break(mutate) == {"C-D6"}


def test_missing_internal_dataset_name_fails_cd6():
    def mutate(d):
        del d["datasets"][3]["name"]
    assert _break(mutate) == {"C-D6"}


_SYNTHETIC_ENVIRONMENT_VALUES = [
    "see https://example.invalid/x",
    "see HTTPS://EXAMPLE.INVALID/X",
    "owner someone@example.invalid",
    "/Users/someone/draft",
    "dapi0123abcd",
    "DAPI0123ABCD",
    "runs on 0123456789abcdef",
    "runs on 0123456789ABCDEF",
]


@pytest.mark.parametrize("value", _SYNTHETIC_ENVIRONMENT_VALUES)
def test_environment_value_fails_cd7(value):
    def mutate(d):
        d["pages"][0]["displayName"] = value
    assert _break(mutate) == {"C-D7"}


@pytest.mark.parametrize("key", ["warehouse_id", "warehouseId", "WAREHOUSE_ID"])
def test_warehouse_key_fails_cd7(key):
    def mutate(d):
        d[key] = "x"
    assert _break(mutate) == {"C-D7"}


# --- diagnostics never repeat a rejected value (C-D7, C-B3 and the names in C-D2/C-D3/C-D6) ---

_SECRETISH = ["someone@example.invalid", "dapi0123abcd", "https://example.invalid/x", "0123456789abcdef",
              "/Users/someone"]


@pytest.mark.parametrize("value", _SYNTHETIC_ENVIRONMENT_VALUES)
def test_cd7_problems_name_the_rule_but_not_the_value(value):
    definition = synthetic_definition()
    definition["pages"][0]["displayName"] = value
    problems = rules.check_cd7(canonical(definition))
    assert problems
    for problem in problems:
        assert value not in problem
        assert not any(part in problem.lower() for part in value.lower().split() if len(part) > 6)


def test_cd2_cd3_cd4_cd6_problems_do_not_repeat_unexpected_names():
    definition = synthetic_definition()
    definition["datasets"][0]["displayName"] = "someone@example.invalid"
    definition["datasets"][1]["queryLines"] = ["SELECT 1 FROM other.demo.dapi0123abcd"]
    definition["pages"][0]["layout"][2]["widget"]["queries"][0]["query"]["datasetName"] = "https://example.invalid/x"
    problems = all_cd_problems(definition, text=canonical(definition))
    assert {"C-D2", "C-D3", "C-D4", "C-D6"} <= failing(problems)
    for rule in ("C-D2", "C-D3", "C-D4", "C-D6"):
        for problem in problems[rule]:
            assert not any(value in problem for value in _SECRETISH), (rule, problem)
            assert "other.demo" not in problem


def test_cb3_problem_gives_the_line_number_not_the_line():
    merged = synthetic_bundle().replace("${var.warehouse_id}", "0123456789ABCDEF")
    problems = rules.check_cb3(merged)
    assert len(problems) == 2
    assert all("0123456789" not in problem.upper() for problem in problems)
    assert any("line " in problem for problem in problems)


def test_check_cli_output_does_not_print_rejected_values(tmp_path, capsys):
    root = _synthetic_repo(tmp_path)
    definition = root / "src" / "dashboards" / "retail_sales_and_demand.lvdash.json"
    broken = synthetic_definition()
    broken["pages"][0]["displayName"] = "owner someone@example.invalid via https://example.invalid/x dapi0123abcd"
    broken["datasets"][0]["displayName"] = "0123456789abcdef"
    write_lf(definition, canonical(broken))
    bundle = root / "databricks.yml"
    write_lf(bundle, bundle.read_text(encoding="utf-8").replace("${var.warehouse_id}", "fedcba9876543210"))
    code = tool.main(["check", str(definition), "--sql", str(root / "src" / "03_dashboard_queries.sql"),
                      "--bundle", str(bundle)])
    out = capsys.readouterr().out
    assert code == 1 and "C-D7: FAIL" in out and "C-B3: FAIL" in out
    for value in [*_SECRETISH, "fedcba9876543210"]:
        assert value not in out


def test_normalise_cli_output_does_not_print_unvalidated_display_names(tmp_path, capsys):
    """E2 runs before C-D7: the list of removed keys names positions and contract names only."""
    raw = synthetic_definition()
    raw["datasets"][0]["displayName"] = "someone@example.invalid"
    raw["datasets"][0]["catalog"] = "x"
    raw["datasets"][1]["schema"] = "y"
    export = tmp_path / "synthetic_export.json"
    write_lf(export, json.dumps(raw))
    out = tmp_path / "synthetic_normalised.json"
    assert tool.main(["normalise", str(export), str(out), "--strip-location-keys"]) == 0
    printed = capsys.readouterr().out
    assert "someone@example.invalid" not in printed
    assert "dataset 1.catalog" in printed
    assert "monthly_revenue_by_category.schema" in printed


def test_cb4_problems_do_not_repeat_defaults_or_parameter_values():
    merged = synthetic_bundle().replace("    default: retail_demo", "    default: someone@example.invalid")
    merged = merged.replace("              schema: retail_demo", "              schema: dapi0123abcd")
    problems = rules.check_cb4(merged)
    assert problems
    for problem in problems:
        assert "someone@example.invalid" not in problem and "dapi0123abcd" not in problem
        assert "retail_demo" not in problem


def test_cd6_problem_locations_use_positions_not_json_keys():
    definition = synthetic_definition()
    definition["pages"][0]["someone@example.invalid"] = {"datasetName": "unknown_id"}
    definition["pages"][1]["layout"][0]["widget"]["https://example.invalid/x"] = {"datasetName": "unknown_id"}
    definition["pages"][2]["layout"][0]["widget"]["queries"][0]["query"]["datasetName"] = "dapi0123abcd"
    problems = rules.check_cd6(definition)
    assert problems
    for problem in problems:
        assert not any(value in problem for value in _SECRETISH), problem
    assert any(problem.startswith("page 3 widget 1 query 1:") for problem in problems)


def test_landing_simulation_diagnostics_do_not_print_sensitive_values(tmp_path):
    """The pytest output of the staged module (as tests/ at landing) never repeats rejected values."""
    root = _synthetic_repo(tmp_path)
    definition = synthetic_definition()
    definition["datasets"][0]["displayName"] = "someone@example.invalid"
    definition["datasets"][1]["catalog"] = "dapi0123abcd"
    definition["pages"][0]["displayName"] = "see https://example.invalid/x"
    definition["pages"][0]["/Users/someone"] = {"datasetName": "0123456789abcdef"}
    definition["pages"][2]["layout"][0]["widget"]["queries"][0]["query"]["datasetName"] = "0123456789abcdef"
    write_lf(root / "src" / "dashboards" / "retail_sales_and_demand.lvdash.json", canonical(definition))
    bundle = root / "databricks.yml"
    text = bundle.read_text(encoding="utf-8").replace("    default: retail_demo", "    default: someone@example.invalid")
    write_lf(bundle, text.replace("              schema: retail_demo", "              schema: dapi0123abcd"))
    result = _run_pytest(root)
    assert result.returncode == 1
    output = result.stdout + result.stderr
    for test in ("test_cd2_ten_datasets_named_per_contract", "test_cd5_no_catalog_or_schema_keys",
                 "test_cd6_three_pages_and_every_dataset_used", "test_cd7_no_environment_values",
                 "test_cb4_variable_defaults_match_pipeline_and_forecast"):
        assert test in output, test
    for value in _SECRETISH:
        assert value not in output, value


def test_reindent_fails_cd8():
    def mutate(d):
        return json.dumps(d, indent=4, ensure_ascii=False) + "\n"
    assert _break(mutate) == {"C-D8"}


def test_ascii_escaping_fails_cd8():
    def mutate(d):
        d["pages"][0]["displayName"] = "Ventas año"
        return json.dumps(d, indent=2, ensure_ascii=True) + "\n"
    assert _break(mutate) == {"C-D8"}


def test_missing_top_level_arrays_fail_cd1():
    assert rules.check_cd1({"datasets": []}) and rules.check_cd1([])


# --- loader: a missing file fails, it never skips ------------------------------------------


def test_missing_definition_raises(tmp_path):
    with pytest.raises(AssertionError, match="workspace export"):
        rules.load_definition(tmp_path / "absent.lvdash.json")


def test_crlf_file_fails_cd8(tmp_path):
    """C-D8 compares bytes: a CRLF file is not canonical, whether it came from json.tool on Windows or a checkout."""
    path = tmp_path / "synthetic_fixture.lvdash.json"
    path.write_bytes(canonical(synthetic_definition()).replace("\n", "\r\n").encode("utf-8"))
    text, _ = rules.load_definition(path)
    assert "\r\n" in text
    assert rules.check_cd8(text)


def test_lf_file_passes_cd8_from_disk(tmp_path):
    path = tmp_path / "synthetic_fixture.lvdash.json"
    path.write_bytes(canonical(synthetic_definition()).encode("utf-8"))
    text, _ = rules.load_definition(path)
    assert rules.check_cd8(text) == []
    assert rules.check_cd8(path.read_bytes()) == []


@pytest.mark.parametrize("damage", [
    lambda b: b.replace(b"\n", b"\r\n"),
    lambda b: b.replace(b"\n", b"\r\n", 1),
    lambda b: b"\xef\xbb\xbf" + b,
    lambda b: b + b"\n",
    lambda b: b[:-1],
])
def test_cd8_rejects_non_canonical_bytes(damage):
    data = canonical(synthetic_definition()).encode("utf-8")
    assert rules.check_cd8(data) == []
    assert rules.check_cd8(damage(data))


# --- normalise tool ------------------------------------------------------------------------


def test_normalise_tool_writes_canonical_lf_and_strips_location_keys(tmp_path):
    raw = synthetic_definition()
    raw["datasets"][0]["catalog"] = "x"
    raw["datasets"][1]["schema"] = "y"
    raw["pages"][0]["displayName"] = "Ventas año"
    export = tmp_path / "synthetic_export.json"
    export.write_text(json.dumps(raw, indent=4, ensure_ascii=True), encoding="utf-8")
    out = tmp_path / "synthetic_normalised.json"
    removed = tool.normalise(export, out, strip_location_keys=True)
    assert removed == ["kpis_last_30_days.catalog", "monthly_revenue_by_category.schema"]
    data = out.read_bytes()
    assert b"\r\n" not in data and data.endswith(b"}\n")
    text = data.decode("utf-8")
    assert "año" in text
    assert failing(all_cd_problems(json.loads(text), text=text)) == set()


def test_normalise_tool_keeps_location_keys_without_flag(tmp_path):
    raw = synthetic_definition()
    raw["datasets"][0]["catalog"] = "x"
    export = tmp_path / "synthetic_export.json"
    export.write_text(json.dumps(raw), encoding="utf-8")
    out = tmp_path / "synthetic_normalised.json"
    assert tool.normalise(export, out) == []
    assert "C-D5" in failing(all_cd_problems(json.loads(out.read_text(encoding="utf-8"))))


# --- bundle snippet and C-B checks ---------------------------------------------------------


def test_apply_bundle_only_inserts_lines():
    original = SYNTHETIC_PRE_INSERTION_BUNDLE
    merged = synthetic_bundle()
    variables, dashboards = tool.snippet_sections(tool.SNIPPET.read_text(encoding="utf-8"))
    remaining = merged.splitlines()
    for line in variables + dashboards:
        remaining.remove(line)
    assert [line for line in remaining if line.strip()] == [line for line in original.splitlines() if line.strip()]
    assert merged.index("variables:") < merged.index("resources:") < merged.index("  dashboards:") < merged.index("targets:")


def test_apply_bundle_refuses_a_second_application():
    with pytest.raises(AssertionError):
        tool.apply_bundle(synthetic_bundle(), tool.SNIPPET.read_text(encoding="utf-8"))


def test_cb2_to_cb4_hold_on_merged_bundle():
    merged = synthetic_bundle()
    assert rules.check_cb2(merged) == []
    assert rules.check_cb3(merged) == []
    assert rules.check_cb4(merged) == []


def test_cb1_needs_entry_and_file(tmp_path):
    merged = synthetic_bundle()
    assert rules.check_cb1(merged, root=tmp_path) == [f"{rules.DEFINITION_REL} does not exist"]
    (tmp_path / "src" / "dashboards").mkdir(parents=True)
    (tmp_path / "src" / "dashboards" / "retail_sales_and_demand.lvdash.json").write_text("{}", encoding="utf-8")
    assert rules.check_cb1(merged, root=tmp_path) == []
    assert rules.check_cb1(SYNTHETIC_PRE_INSERTION_BUNDLE, root=tmp_path)


def test_cb_rules_fail_on_a_bundle_without_entry():
    original = SYNTHETIC_PRE_INSERTION_BUNDLE
    assert rules.check_cb2(original) and rules.check_cb3(original) and rules.check_cb4(original)


def test_apply_bundle_on_the_repository_bundle_before_or_after_landing_step_l2():
    """Read only. Before L2 the snippet only inserts lines; after L2 a second application is refused."""
    original = (REPO / "databricks.yml").read_text(encoding="utf-8")
    snippet = tool.SNIPPET.read_text(encoding="utf-8")
    if any(line.startswith("  dashboards:") for line in original.splitlines()):
        with pytest.raises(AssertionError):
            tool.apply_bundle(original, snippet)
        merged = original
    else:
        merged = tool.apply_bundle(original, snippet)
        variables, dashboards = tool.snippet_sections(snippet)
        remaining = merged.splitlines()
        for line in variables + dashboards:
            remaining.remove(line)
        assert [line for line in remaining if line.strip()] == [line for line in original.splitlines() if line.strip()]
    assert rules.check_cb2(merged) == [] and rules.check_cb3(merged) == [] and rules.check_cb4(merged) == []


def test_changed_schema_default_fails_cb4():
    merged = synthetic_bundle().replace("    default: retail_demo", "    default: retail_demo_x")
    assert rules.check_cb4(merged)


def test_changed_pipeline_schema_fails_cb4():
    merged = synthetic_bundle().replace("      schema: retail_demo\n      serverless", "      schema: other\n      serverless")
    assert rules.check_cb4(merged)


def test_literal_hex_id_fails_cb3():
    merged = synthetic_bundle().replace("${var.warehouse_id}", "0123456789abcdef")
    assert len(rules.check_cb3(merged)) == 2


def test_misplaced_dataset_schema_fails_cb2():
    """C-B2 reads the dashboard's own keys: a dataset_schema under an unrelated child does not count."""
    merged = synthetic_bundle().replace(
        "      dataset_schema: ${var.schema}", "      unrelated_child:\n        dataset_schema: ${var.schema}")
    assert rules.check_cb2(merged)


def test_dashboards_nested_under_jobs_fail_cb1_and_cb2(tmp_path):
    _, dashboards = tool.snippet_sections(tool.SNIPPET.read_text(encoding="utf-8"))
    merged = synthetic_bundle()
    block = "\n".join(dashboards)
    assert block in merged
    merged = merged.replace(block, "\n".join("  " + line for line in dashboards))
    assert rules.check_cb1(merged, root=tmp_path) and rules.check_cb2(merged)


def test_misplaced_pipeline_catalog_fails_cb4():
    merged = synthetic_bundle().replace(
        "      catalog: workspace\n      schema: retail_demo\n      serverless",
        "      unrelated_child:\n        catalog: workspace\n      schema: retail_demo\n      serverless")
    assert rules.check_cb4(merged)


def test_base_parameters_outside_notebook_task_fail_cb4():
    merged = synthetic_bundle().replace(
        "            base_parameters:\n              catalog: workspace\n              schema: retail_demo\n",
        "            unrelated_child:\n              base_parameters:\n                catalog: workspace\n"
        "                schema: retail_demo\n")
    assert rules.check_cb4(merged)


def test_misplaced_lookup_fails_cb3():
    merged = synthetic_bundle().replace(
        "    lookup:\n      warehouse:", "    unrelated_child:\n      lookup:\n        warehouse:")
    assert rules.check_cb3(merged)


def test_yaml_helpers_read_immediate_children_only():
    lines = ["a:", "  b:", "    c: 1", "  d:", "    e:", "      f: 2", "  - g: 3", "    h: 4"]
    assert rules.yaml_value(rules.yaml_block(lines, "a", "b"), "c") == "1"
    assert rules.yaml_value(rules.yaml_block(lines, "a"), "f") is None
    assert rules.yaml_block(lines, "a", "f") == []
    assert rules.yaml_value(rules.yaml_block(lines, "a", "d", "e"), "f") == "2"


def test_wrong_location_variable_fails_cb2():
    merged = synthetic_bundle().replace("dataset_schema: ${var.schema}", "dataset_schema: retail_demo")
    assert rules.check_cb2(merged)


# --- landing simulation: the staged module run as tests/ in a synthetic repository copy ----


def _synthetic_repo(tmp_path, with_definition=True, with_entry=True):
    root = tmp_path / "synthetic_repo"
    (root / "src" / "dashboards").mkdir(parents=True)
    (root / "tests").mkdir()
    write_lf(root / "src" / "03_dashboard_queries.sql", synthetic_sql())
    bundle = synthetic_bundle() if with_entry else SYNTHETIC_PRE_INSERTION_BUNDLE
    write_lf(root / "databricks.yml", bundle)
    if with_definition:
        write_lf(root / "src" / "dashboards" / "retail_sales_and_demand.lvdash.json", canonical(synthetic_definition()))
    (root / "tests" / "test_dashboard_definition.py").write_bytes((OPERATOR / "test_dashboard_definition.py").read_bytes())
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    return root


def _run_pytest(root):
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", "-c", str(root / "pytest.ini"),
         "--rootdir", str(root), str(root / "tests")],
        capture_output=True, text=True, cwd=root, timeout=120,
    )


def test_landing_simulation_passes(tmp_path):
    result = _run_pytest(_synthetic_repo(tmp_path))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "13 passed" in result.stdout and "skipped" not in result.stdout


def test_landing_simulation_without_file_fails_not_skips(tmp_path):
    result = _run_pytest(_synthetic_repo(tmp_path, with_definition=False, with_entry=False))
    assert result.returncode == 1
    assert "skipped" not in result.stdout
    assert "12 failed, 1 passed" in result.stdout


def test_landing_simulation_entry_without_file_fails_cb1(tmp_path):
    result = _run_pytest(_synthetic_repo(tmp_path, with_definition=False, with_entry=True))
    assert result.returncode == 1
    assert f"{rules.DEFINITION_REL} does not exist" in result.stdout
    assert "9 failed, 4 passed" in result.stdout


def test_operator_check_cli_on_synthetic_files(tmp_path):
    root = _synthetic_repo(tmp_path)
    definition = root / "src" / "dashboards" / "retail_sales_and_demand.lvdash.json"
    ok = tool.check(definition, root / "src" / "03_dashboard_queries.sql", root / "databricks.yml")
    assert all(not problems for problems in ok.values())
    broken = copy.deepcopy(synthetic_definition())
    broken["datasets"][3]["schema"] = "x"
    write_lf(definition, canonical(broken))
    bad = tool.check(definition, root / "src" / "03_dashboard_queries.sql")
    assert [rule for rule, problems in bad.items() if problems] == ["C-D5"]
