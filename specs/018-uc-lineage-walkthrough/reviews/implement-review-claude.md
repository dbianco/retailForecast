# Implement review — claude — 2026-12-23

verdict: PASS

## Summary
Reviewed the uncommitted working tree of `feature/F17-uc-lineage-walkthrough` (2 modified files, plus the untracked notebook, two documents, three test files and the spec folder): no blocking problem, the three notebook queries and the smoke test query match the contracts, and `ruff`, `sqlfluff lint src` and `pytest --cov --cov-fail-under=80` pass (1279 passed, 63 skipped, coverage 93.34%, Python 3.12); no workspace step was run.

## Findings
- category: test-coverage
  severity: warn
  detail: T006 / FR-016. `tests/lineage/test_lineage_expected.py:31` scans only `.py`, `.sql`, `.json`, `.yml` and `.yaml`, so a consumer written in Java under `adapters/` (a scanned folder), or a shell script or `.ipynb`, that names a traced object is not reported. FR-016 says a not yet classified "code file" fails the check, and plan.md Design 6 says "every code file". The suffixes are the ones T006 lists, and neither the module docstring (lines 6-7) nor the spec states this limit. A search of the `.java`, `.kts`, `.sh` and `.ipynb` files in the scanned folders other than `src/` found no such name today.
- category: drift
  severity: warn
  detail: T009 / T011 / FR-013. `README.md` ("Real dependencies the record is expected to miss") and `docs/lineage/README.md` (recipe section 3, step 5) say "through the forecast, part of `gold_stock_cover` and `gold_forecast_approved`". This can be read as only part of `gold_forecast_approved` being missing, while spec "Expected traces" and `data-model.md` list the whole table as expected absent and only `gold_stock_cover` as partly so. The notebook words it correctly in two separate bullets (`src/10_lineage_walkthrough.sql`, last markdown cell).
- category: test-coverage
  severity: warn
  detail: T002 asks to check that no file of this feature passes `DEFAULT` as a profile; `test_no_file_uses_the_default_profile` (`tests/lineage/test_lineage_documents.py:68-72`) checks only the guide, the notebook and the contract document, not the new `README.md` section. No use of `DEFAULT` was seen in that section.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
