"""Operator tool for F8: normalise a real dashboard export and run the offline checks on it.

Standard library only. The rules themselves live in test_dashboard_definition.py next to this
file (the staged test module), so the tool and the tests can never disagree.

  normalise EXPORT OUT [--strip-location-keys]
      Checklist steps E2/E3. Writes EXPORT in the canonical layout (contract C-D8): 2-space
      indentation, export key order, non-ASCII kept, LF line endings, one trailing newline.
      This equals `python -m json.tool --indent 2 --no-ensure-ascii` on Linux and macOS; on
      Windows json.tool writes CRLF, which fails C-D8 (it compares bytes), so use this command
      on every platform. With --strip-location-keys it
      also removes per-dataset `catalog`/`schema` keys (C-D5) and lists what it removed. It never
      edits query text: remaining qualifiers are reported by `check` and fixed in the editor.

  check DEFINITION [--sql SQL_FILE] [--bundle databricks.yml]
      Checklist step E3, before the landing files are prepared. Runs C-D1 to C-D8 on DEFINITION
      against SQL_FILE (default: the repository's src/03_dashboard_queries.sql) and, when
      --bundle is given, C-B2 to C-B4 on that bundle text (C-B1 needs the file in place and is
      covered by the test module). Exit code 0 only if every rule holds. Problems are printed
      with the rule and a location only, never the rejected value.

  split SQL_FILE
      Prints the dataset names the C-D3 splitter finds in SQL_FILE, in order.

  apply-bundle BUNDLE_IN BUNDLE_OUT
      Landing step only. Writes BUNDLE_IN plus the two sections of
      databricks-dashboard-resource.yml (variables after `bundle:`, dashboards at the end of
      `resources:`). Every original line is kept byte for byte (C-B5); only lines are inserted.

This tool only reads and rewrites files the operator passes in. It never contacts a workspace.
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _rules():
    spec = importlib.util.spec_from_file_location("f8_dashboard_rules", HERE / "test_dashboard_definition.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def normalise(export, out, strip_location_keys=False):
    definition = json.loads(Path(export).read_text(encoding="utf-8"))
    expected_names = _rules().EXPECTED_NAMES
    removed = []
    if strip_location_keys:
        for index, dataset in enumerate(definition.get("datasets", [])):
            # This runs before C-D7: name a dataset by its contract displayName or by its position,
            # never by an unvalidated value from the export.
            name = dataset.get("displayName")
            label = name if name in expected_names else f"dataset {index + 1}"
            for key in ("catalog", "schema"):
                if key in dataset:
                    removed.append(f"{label}.{key}")
                    del dataset[key]
    text = json.dumps(definition, indent=2, ensure_ascii=False) + "\n"
    with open(out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    return removed


SNIPPET = HERE / "databricks-dashboard-resource.yml"
_SECTION_MARKERS = ("# --- section 1:", "# --- section 2:")


def snippet_sections(snippet_text):
    """Return (variables lines, dashboards lines) from the staged snippet, without trailing blanks."""
    sections, current = {}, None
    for line in snippet_text.splitlines():
        marker = next((m for m in _SECTION_MARKERS if line.startswith(m)), None)
        if marker:
            current = marker
            sections[current] = []
        elif current:
            sections[current].append(line)
    out = []
    for marker in _SECTION_MARKERS:
        lines = sections.get(marker, [])
        while lines and not lines[-1].strip():
            lines.pop()
        assert lines, f"snippet section {marker!r} is missing"
        out.append(lines)
    return out[0], out[1]


def _top_level(line):
    return bool(line.strip()) and not line.startswith((" ", "#")) and line.rstrip("\r\n").endswith(":")


def apply_bundle(bundle_text, snippet_text):
    """Insert the two snippet sections; the original lines are kept unchanged and in order."""
    variables, dashboards = snippet_sections(snippet_text)
    lines = bundle_text.splitlines(keepends=True)
    eol = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
    assert not any(line.startswith("variables:") for line in lines), "databricks.yml already has variables:"
    assert not any(line.startswith("  dashboards:") for line in lines), "databricks.yml already has dashboards:"
    tops = [i for i, line in enumerate(lines) if _top_level(line)]
    names = [lines[i].split(":", 1)[0] for i in tops]
    for required in ("bundle", "resources"):
        assert required in names, f"databricks.yml has no top-level {required}:"
    after_bundle = tops[names.index("bundle") + 1]
    resources_pos = names.index("resources")
    resources_end = tops[resources_pos + 1] if resources_pos + 1 < len(tops) else len(lines)
    last = resources_end - 1
    while last > tops[resources_pos] and not lines[last].strip():
        last -= 1
    dash_block = [eol] + [line + eol for line in dashboards]
    var_block = [line + eol for line in variables] + [eol]
    result = lines[:after_bundle] + var_block + lines[after_bundle:last + 1] + dash_block + lines[last + 1:]
    return "".join(result)


def check(definition_path, sql_path=None, bundle_path=None):
    rules = _rules()
    text, definition = rules.load_definition(definition_path)
    sql_text = Path(sql_path or rules.SQL_FILE).read_text(encoding="utf-8")
    results = {
        "C-D1": rules.check_cd1(definition),
        "C-D2": rules.check_cd2(definition),
        "C-D3": rules.check_cd3(definition, rules.split_sql(sql_text)),
        "C-D4": rules.check_cd4(definition),
        "C-D5": rules.check_cd5(definition),
        "C-D6": rules.check_cd6(definition),
        "C-D7": rules.check_cd7(text),
        "C-D8": rules.check_cd8(text),
    }
    if bundle_path:
        bundle_text = Path(bundle_path).read_text(encoding="utf-8")
        results["C-B2"] = rules.check_cb2(bundle_text)
        results["C-B3"] = rules.check_cb3(bundle_text)
        results["C-B4"] = rules.check_cb4(bundle_text)
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p_norm = sub.add_parser("normalise")
    p_norm.add_argument("export")
    p_norm.add_argument("out")
    p_norm.add_argument("--strip-location-keys", action="store_true")
    p_check = sub.add_parser("check")
    p_check.add_argument("definition")
    p_check.add_argument("--sql")
    p_check.add_argument("--bundle")
    p_split = sub.add_parser("split")
    p_split.add_argument("sql")
    p_apply = sub.add_parser("apply-bundle")
    p_apply.add_argument("bundle_in")
    p_apply.add_argument("bundle_out")
    args = parser.parse_args(argv)

    if args.command == "apply-bundle":
        with open(args.bundle_in, encoding="utf-8", newline="") as handle:
            bundle_text = handle.read()
        merged = apply_bundle(bundle_text, SNIPPET.read_text(encoding="utf-8"))
        with open(args.bundle_out, "w", encoding="utf-8", newline="") as handle:
            handle.write(merged)
        print(f"wrote {args.bundle_out} with the variables and dashboards sections inserted")
        return 0

    if args.command == "normalise":
        removed = normalise(args.export, args.out, args.strip_location_keys)
        print(f"wrote {args.out} in canonical layout")
        for item in removed:
            print(f"removed {item}")
        return 0
    if args.command == "split":
        rules = _rules()
        for name in rules.split_sql(Path(args.sql).read_text(encoding="utf-8")):
            print(name)
        return 0
    results = check(args.definition, args.sql, args.bundle)
    failed = False
    for rule, problems in results.items():
        print(f"{rule}: {'ok' if not problems else 'FAIL'}")
        for problem in problems:
            print(f"  - {problem}")
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
