"""Offline checks for the F8 dashboard definition (contracts C-D1 to C-D8 and C-B1 to C-B4).

STAGED FILE. It lives in specs/007-dashboard-as-code/operator/ until the operator has a real
workspace export. At landing it is copied to tests/test_dashboard_definition.py in the same
change as src/dashboards/retail_sales_and_demand.lvdash.json and the databricks.yml dashboard
entry (landing-order invariant in tasks.md). It never skips: a missing definition file or a
missing bundle entry fails the tests with a clear message.

Standard library only (research R10). The helpers take paths and texts as arguments, so the
operator tool specs/007-dashboard-as-code/operator/dashboard_tool.py (`check`) can run every rule
on any exported file.

Problem messages name the rule and a location (dataset number, line number, page and widget
position) and never repeat a rejected value, so a failing run does not copy e-mail addresses,
tokens, URLs or warehouse ids into logs.
"""

import json
import re
from pathlib import Path


def _find_root(start):
    """Return the repository root: the first parent holding databricks.yml and the SQL file."""
    for parent in [start, *start.parents]:
        if (parent / "databricks.yml").is_file() and (parent / "src" / "03_dashboard_queries.sql").is_file():
            return parent
    raise AssertionError(f"repository root not found above {start}")


ROOT = _find_root(Path(__file__).resolve().parent)
DEFINITION = ROOT / "src" / "dashboards" / "retail_sales_and_demand.lvdash.json"
SQL_FILE = ROOT / "src" / "03_dashboard_queries.sql"
BUNDLE = ROOT / "databricks.yml"
DEFINITION_REL = "./src/dashboards/retail_sales_and_demand.lvdash.json"

# Contract C-D2, in dataset order (data-model.md DashboardDefinition.datasets[]).
EXPECTED_NAMES = (
    "kpis_last_30_days",
    "monthly_revenue_by_category",
    "store_scorecard",
    "promo_lift_by_category",
    "actual_and_forecast_weekly",
    "forecast_watchlist",
    "b2b_open_pipeline",
    "retail_vs_b2b_by_quarter",
    "b2b_win_rate",
    "b2b_lost_reasons",
)

# data-model.md Part B: planned F4 to F6 names the definition must not read (contract C-D4).
FORBIDDEN_PLANNED = (
    "forecast_p10",
    "forecast_p90",
    "model_set_run_id",
    "demand_type",
    "silver_inventory",
    "gold_stock_cover",
    "stock_cover_watchlist",
)

FIXED_LOCATION = "workspace.retail_demo"
EXPECTED_PAGES = 3
WAREHOUSE_LOOKUP_NAME = "Serverless Starter Warehouse"

_DATASET_HEADER = re.compile(r"^-- Dataset (\d+): (\S+)")
_WHITESPACE = re.compile(r"\s+")
# One identifier: plain, or back-quoted with any characters (a doubled `` is a literal backtick).
_IDENT = r"(?:[A-Za-z_]\w*|`(?:[^`]|``)+`)"
_DOT = r"\s*\.\s*"
# Three identifiers joined by dots, with optional whitespace around each dot; not part of a
# longer dotted chain and not a function call such as a.b.c(...).
_THREE_PART = re.compile(rf"(?<![\w.`]){_IDENT}{_DOT}{_IDENT}{_DOT}{_IDENT}(?![\w`])(?!\s*[.(])")
_FIXED_LOCATION_ANYFORM = re.compile(r"`?workspace`?\s*\.\s*`?retail_demo`?", re.IGNORECASE)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_TOKEN = re.compile(r"dapi[0-9a-f]", re.IGNORECASE)
_HEX16 = re.compile(r"(?<![0-9A-Za-z])[0-9A-Fa-f]{16}(?![0-9A-Za-z])")
# C-D7 forbidden content: (rule label, pattern). Labels never include the matched value.
_CD7_RULES = (
    ("a `warehouse_id`/`warehouseId` key or value", re.compile(r"warehouse_?id", re.IGNORECASE)),
    ("an https:// URL", re.compile(r"https://", re.IGNORECASE)),
    ("a /Users/ path", re.compile(r"/Users/", re.IGNORECASE)),
    ("an e-mail address", _EMAIL),
    ("a token pattern (dapi...)", _TOKEN),
    ("a literal 16-hex id (C-B3)", _HEX16),
)


# ---------------------------------------------------------------------------
# Helpers (T004 to T006)
# ---------------------------------------------------------------------------


def load_definition(path=DEFINITION):
    """Return (text, parsed JSON). Fails, never skips, when the file is missing (landing order)."""
    path = Path(path)
    assert path.is_file(), (
        f"Dashboard definition {path} is missing. It must come from a workspace export "
        "(checklist stage E) and land together with this test module and the databricks.yml entry."
    )
    # No newline translation: the text is exactly the file's bytes decoded as UTF-8, so C-D8 sees
    # a CRLF file as CRLF. The landing change adds a .gitattributes rule (eol=lf) for the file.
    text = path.read_bytes().decode("utf-8")
    return text, json.loads(text)


def split_sql(text):
    """Split the SQL file on its `-- Dataset N: <name>` headers into {name: query text}.

    The name is the first token after the colon, so "(uses the metric view)" is ignored.
    Banner (`-- ====`) and separator (`-- ----`) lines are comments and fall away in normalise().
    """
    queries = {}
    current = None
    for line in text.splitlines():
        match = _DATASET_HEADER.match(line)
        if match:
            current = match.group(2)
            assert current not in queries, f"dataset {current} appears twice in the SQL file"
            queries[current] = []
            continue
        if current is not None:
            queries[current].append(line)
    return {name: "\n".join(lines) for name, lines in queries.items()}


def normalise(query):
    """C-D3 normalisation, applied to both sides."""
    query = query.replace(FIXED_LOCATION + ".", "")
    query = strip_line_comments(query)
    query = _WHITESPACE.sub(" ", query).strip()
    if query.endswith(";"):
        query = query[:-1].rstrip()
    return query


def strip_line_comments(query):
    """Remove `--` line comments; `--` inside '...', "..." or `...` is kept (quote-aware scan).

    Inside '...' and "..." a backslash escapes the next character and a doubled quote is a literal
    quote; inside `...` a doubled backtick is a literal backtick.
    """
    out = []
    index, length = 0, len(query)
    while index < length:
        char = query[index]
        if char in "'\"`":
            end = index + 1
            while end < length:
                if char != "`" and query[end] == "\\":
                    end += 2
                    continue
                if query[end] == char:
                    if end + 1 < length and query[end + 1] == char:
                        end += 2
                        continue
                    break
                end += 1
            out.append(query[index:end + 1])
            index = end + 1
        elif query.startswith("--", index):
            newline = query.find("\n", index)
            index = length if newline == -1 else newline
        else:
            out.append(char)
            index += 1
    return "".join(out)


def find_three_part_names(code):
    """Three-part names in code (comments already removed). Whitespace and backticks are allowed."""
    return [match.group(0) for match in _THREE_PART.finditer(code)]


def dataset_query(dataset):
    """"".join(queryLines) when queryLines is an array of strings (C-D3); otherwise None."""
    lines = dataset.get("queryLines") if isinstance(dataset, dict) else None
    if isinstance(lines, list) and all(isinstance(line, str) for line in lines):
        return "".join(lines)
    return None


def _all_query_texts(dataset):
    """Every query text a dataset carries (queryLines and any `query` string), for C-D4."""
    texts = [dataset_query(dataset)]
    if isinstance(dataset, dict) and isinstance(dataset.get("query"), str):
        texts.append(dataset["query"])
    return [text for text in texts if text]


def _datasets(definition):
    datasets = definition.get("datasets", []) if isinstance(definition, dict) else []
    return datasets if isinstance(datasets, list) else []


def _label(index, dataset):
    """`dataset N` plus its displayName only when that name is one of the contract names."""
    name = dataset.get("displayName") if isinstance(dataset, dict) else None
    return f"dataset {index + 1} ({name})" if name in EXPECTED_NAMES else f"dataset {index + 1}"


def _list_of(node, key):
    value = node.get(key) if isinstance(node, dict) else None
    return value if isinstance(value, list) else []


def _widget_query_refs(pages):
    """Yield (location, datasetName) for each pages[].layout[].widget.queries[].query.datasetName.

    Only widget queries are usage (C-D6); a `datasetName` anywhere else under pages is not counted.
    The location uses positions only, never JSON keys or values from the file.
    """
    for page_index, page in enumerate(pages):
        for item_index, item in enumerate(_list_of(page, "layout")):
            widget = item.get("widget") if isinstance(item, dict) else None
            for query_index, entry in enumerate(_list_of(widget, "queries")):
                query = entry.get("query") if isinstance(entry, dict) else None
                if isinstance(query, dict) and "datasetName" in query:
                    location = f"page {page_index + 1} widget {item_index + 1} query {query_index + 1}"
                    yield location, query["datasetName"]


def _line_numbers(text, pattern):
    return sorted({text.count("\n", 0, match.start()) + 1 for match in pattern.finditer(text)})


# ---------------------------------------------------------------------------
# Contract C-D: each check returns a list of problems (empty = rule holds)
# ---------------------------------------------------------------------------


def check_cd1(definition):
    if not isinstance(definition, dict):
        return ["top level is not a JSON object"]
    return [f"top-level `{key}` is missing or not an array" for key in ("datasets", "pages")
            if not isinstance(definition.get(key), list)]


def check_cd2(definition):
    datasets = _datasets(definition)
    names = [d.get("displayName") if isinstance(d, dict) else None for d in datasets]
    problems = []
    if len(names) != len(EXPECTED_NAMES):
        problems.append(f"expected {len(EXPECTED_NAMES)} datasets, found {len(names)}")
    missing = [name for name in EXPECTED_NAMES if name not in names]
    if missing:
        problems.append(f"contract dataset names missing: {missing}")
    unexpected = [index + 1 for index, name in enumerate(names) if name not in EXPECTED_NAMES]
    if unexpected:
        problems.append(f"datasets at positions {unexpected} have a displayName outside the contract list")
    repeated = sorted({name for name in names if name in EXPECTED_NAMES and names.count(name) > 1})
    if repeated:
        problems.append(f"contract dataset names used more than once: {repeated}")
    return problems


def check_cd3(definition, sql_queries):
    problems = []
    for index, dataset in enumerate(_datasets(definition)):
        label = _label(index, dataset)
        query = dataset_query(dataset)
        if query is None:
            problems.append(f"{label}: queryLines is missing or not an array of strings")
            continue
        name = dataset.get("displayName")
        if name not in sql_queries:
            problems.append(f"{label}: no matching `-- Dataset N: <displayName>` block in the SQL file")
            continue
        if normalise(query) != normalise(sql_queries[name]):
            problems.append(f"{label}: query differs from src/03_dashboard_queries.sql after normalisation")
    return problems


def check_cd4(definition):
    problems = []
    for index, dataset in enumerate(_datasets(definition)):
        label = _label(index, dataset)
        fixed = three_part = 0
        planned_found = set()
        for raw in _all_query_texts(dataset):
            code = strip_line_comments(raw)
            fixed += len(_FIXED_LOCATION_ANYFORM.findall(raw))
            three_part += len(find_three_part_names(code))
            planned_found.update(p for p in FORBIDDEN_PLANNED if re.search(rf"\b{p}\b", raw, re.IGNORECASE))
        if fixed:
            problems.append(f"{label}: contains the fixed location {FIXED_LOCATION} ({fixed}x)")
        if three_part:
            problems.append(f"{label}: contains {three_part} three-part name(s)")
        for planned in sorted(planned_found):
            problems.append(f"{label}: reads planned F4-F6 object {planned}")
    return problems


def check_cd5(definition):
    return [f"{_label(index, d)}: has a `{key}` key" for index, d in enumerate(_datasets(definition))
            for key in ("catalog", "schema") if isinstance(d, dict) and key in d]


def check_cd6(definition):
    pages = definition.get("pages", []) if isinstance(definition, dict) else []
    pages = pages if isinstance(pages, list) else []
    datasets = _datasets(definition)
    problems = []
    if len(pages) != EXPECTED_PAGES:
        problems.append(f"expected {EXPECTED_PAGES} pages, found {len(pages)}")
    # Widgets reference datasets by their internal `name` only (tasks-review warning 2). A
    # reference that is not a dataset `name` (for example a displayName) does not resolve.
    names = [d.get("name") if isinstance(d, dict) else None for d in datasets]
    for index, name in enumerate(names):
        if not isinstance(name, str) or not name:
            problems.append(f"{_label(index, datasets[index])}: has no internal `name`")
        elif names.count(name) > 1:
            problems.append(f"{_label(index, datasets[index])}: internal `name` is shared with another dataset")
    resolvable = {name for name in names if isinstance(name, str) and name and names.count(name) == 1}
    used = set()
    for location, ref in _widget_query_refs(pages):
        if isinstance(ref, str) and ref in resolvable:
            used.add(ref)
        else:
            problems.append(f"{location}: datasetName does not resolve to exactly one dataset `name`")
    for index, name in enumerate(names):
        if name in resolvable and name not in used:
            problems.append(f"{_label(index, datasets[index])}: not used by any widget")
    return problems


def check_cd7(text):
    problems = []
    for label, pattern in _CD7_RULES:
        lines = _line_numbers(text, pattern)
        if lines:
            problems.append(f"contains {label} on line(s) {lines}")
    return problems


def check_cd8(content):
    """C-D8 on the file's bytes (or on text decoded from them without newline translation)."""
    data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
    message = ["file is not in the canonical layout (run `dashboard_tool.py normalise`, LF line endings)"]
    try:
        canonical = json.dumps(json.loads(data.decode("utf-8")), indent=2, ensure_ascii=False) + "\n"
    except (UnicodeDecodeError, ValueError):
        return message
    return [] if data == canonical.encode("utf-8") else message


# ---------------------------------------------------------------------------
# Contract C-B: databricks.yml text checks, no YAML library
# ---------------------------------------------------------------------------


def _indent(line):
    return len(line) - len(line.lstrip(" "))


def _significant(line):
    stripped = line.strip()
    return bool(stripped) and not stripped.startswith("#")


def _key_indent(line):
    """Column of the key on a line; for a list item `- key:` the key starts after the dash."""
    match = re.match(r"^( *)(- )?", line)
    return len(match.group(1)) + (2 if match.group(2) else 0)


def _child_level(lines):
    """Key column of the immediate children in a block: the smallest key column among its lines."""
    levels = [_key_indent(line) for line in lines if _significant(line)]
    return min(levels) if levels else None


def yaml_block(lines, *keys):
    """Lines nested under the key path (indentation based). Empty list if a key is missing.

    Each key must be an immediate child at its level; the same key nested deeper (under an
    unrelated child) does not count.
    """
    block = list(lines)
    for key in keys:
        pattern = re.compile(rf"^(\s*)(- )?{re.escape(key)}:\s*(#.*)?$")
        level = _child_level(block)
        found = next((index for index, line in enumerate(block)
                      if pattern.match(line) and _key_indent(line) == level), None)
        if found is None:
            return []
        own = _indent(block[found])
        child = []
        for line in block[found + 1:]:
            if _significant(line) and _indent(line) <= own:
                break
            child.append(line)
        block = child
    return block


def yaml_value(lines, key):
    """The scalar of `key: value` among the immediate children of lines, quotes and comments removed."""
    pattern = re.compile(rf"^(\s*)(- )?{re.escape(key)}:\s*(.+?)\s*$")
    level = _child_level(lines)
    for line in lines:
        match = pattern.match(line)
        if match and _key_indent(line) == level and not match.group(3).startswith("#"):
            return re.sub(r"\s+#.*$", "", match.group(3)).strip().strip('"').strip("'")
    return None


def task_item(lines, task_key):
    """Lines of the list item in a `tasks:` block whose task_key equals task_key."""
    items, current = [], None
    for line in lines:
        if re.match(r"^\s*- ", line) and (current is None or _indent(line) <= _indent(current[0])):
            current = [line]
            items.append(current)
        elif current is not None:
            current.append(line)
    for item in items:
        if yaml_value(item, "task_key") == task_key:
            return item
    return []


def _dashboard(bundle_text):
    return yaml_block(bundle_text.splitlines(), "resources", "dashboards", "retail_sales_and_demand")


def check_cb1(bundle_text, root=ROOT):
    block = _dashboard(bundle_text)
    if not block:
        return ["databricks.yml has no resources.dashboards.retail_sales_and_demand entry"]
    problems = []
    file_path = yaml_value(block, "file_path")
    if file_path != DEFINITION_REL:
        problems.append(f"file_path is not {DEFINITION_REL!r}")
    if not (Path(root) / DEFINITION_REL).is_file():
        problems.append(f"{DEFINITION_REL} does not exist")
    return problems


def check_cb2(bundle_text):
    block = _dashboard(bundle_text)
    expected = {"dataset_catalog": "${var.catalog}", "dataset_schema": "${var.schema}"}
    return [f"{key} is not {value!r}" for key, value in expected.items() if yaml_value(block, key) != value]


def check_cb3(bundle_text):
    lines = bundle_text.splitlines()
    problems = []
    if yaml_value(_dashboard(bundle_text), "warehouse_id") != "${var.warehouse_id}":
        problems.append("dashboard warehouse_id is not ${var.warehouse_id}")
    lookup = yaml_block(lines, "variables", "warehouse_id", "lookup")
    if yaml_value(lookup, "warehouse") != WAREHOUSE_LOOKUP_NAME:
        problems.append(f"variables.warehouse_id default is not lookup warehouse {WAREHOUSE_LOOKUP_NAME!r}")
    for number, line in enumerate(lines, start=1):
        if _HEX16.search(line.split("#", 1)[0]):
            problems.append(f"literal 16-hex id in databricks.yml on line {number}")
    return problems


def check_cb4(bundle_text):
    lines = bundle_text.splitlines()
    pipeline = yaml_block(lines, "resources", "pipelines", "retail_pipeline")
    tasks = yaml_block(lines, "resources", "jobs", "retail_daily", "tasks")
    params = yaml_block(task_item(tasks, "demand_forecast"), "notebook_task", "base_parameters")
    problems = []
    for key in ("catalog", "schema"):
        default = yaml_value(yaml_block(lines, "variables", key), "default")
        others = {"pipeline": yaml_value(pipeline, key), "demand_forecast": yaml_value(params, key)}
        if default is None:
            problems.append(f"variables.{key} has no default")
        for where, value in others.items():
            if value != default:
                problems.append(f"variables.{key} default differs from the {where} {key} (values not shown)")
    return problems


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def _report(problems):
    return "\n".join(problems)


def test_sql_file_splits_into_the_ten_datasets():
    """Splitter self-test (T006): passes without the definition file."""
    names = tuple(split_sql(SQL_FILE.read_text(encoding="utf-8")))
    assert names == EXPECTED_NAMES


def test_cd1_parses_with_datasets_and_pages():
    """C-D1. data-model.md DashboardDefinition."""
    _, definition = load_definition()
    problems = check_cd1(definition)
    assert not problems, _report(problems)


def test_cd2_ten_datasets_named_per_contract():
    """C-D2. data-model.md DashboardDefinition.datasets[]."""
    _, definition = load_definition()
    problems = check_cd2(definition)
    assert not problems, _report(problems)


def test_cd3_queries_match_the_sql_file():
    """C-D3 drift guard. data-model.md DashboardDefinition.datasets[].queryLines."""
    _, definition = load_definition()
    problems = check_cd3(definition, split_sql(SQL_FILE.read_text(encoding="utf-8")))
    assert not problems, _report(problems)


def test_cd4_no_fixed_location_or_planned_objects():
    """C-D4. data-model.md DashboardDefinition.datasets[].queryLines."""
    _, definition = load_definition()
    problems = check_cd4(definition)
    assert not problems, _report(problems)


def test_cd5_no_catalog_or_schema_keys():
    """C-D5. data-model.md DashboardDefinition.datasets[].catalog and .schema."""
    _, definition = load_definition()
    problems = check_cd5(definition)
    assert not problems, _report(problems)


def test_cd6_three_pages_and_every_dataset_used():
    """C-D6 (count and usage; page grouping is operator step V1). data-model.md DashboardDefinition.pages[]."""
    _, definition = load_definition()
    problems = check_cd6(definition)
    assert not problems, _report(problems)


def test_cd7_no_environment_values():
    """C-D7. data-model.md DashboardDefinition forbidden content."""
    text, _ = load_definition()
    problems = check_cd7(text)
    assert not problems, _report(problems)


def test_cd8_canonical_layout():
    """C-D8. data-model.md DashboardDefinition layout."""
    text, _ = load_definition()
    problems = check_cd8(text)
    assert not problems, _report(problems)


def test_cb1_bundle_points_at_the_definition():
    """C-B1."""
    problems = check_cb1(BUNDLE.read_text(encoding="utf-8"))
    assert not problems, _report(problems)


def test_cb2_location_from_variables():
    """C-B2. data-model.md DeploymentVariables.catalog and .schema."""
    problems = check_cb2(BUNDLE.read_text(encoding="utf-8"))
    assert not problems, _report(problems)


def test_cb3_warehouse_from_lookup_variable():
    """C-B3. data-model.md DeploymentVariables.warehouse_id."""
    problems = check_cb3(BUNDLE.read_text(encoding="utf-8"))
    assert not problems, _report(problems)


def test_cb4_variable_defaults_match_pipeline_and_forecast():
    """C-B4. data-model.md DeploymentVariables.catalog and .schema."""
    problems = check_cb4(BUNDLE.read_text(encoding="utf-8"))
    assert not problems, _report(problems)
