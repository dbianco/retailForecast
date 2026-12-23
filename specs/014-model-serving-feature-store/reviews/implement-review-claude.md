# Implement review — claude — 2026-12-22

verdict: PASS

## Summary
Reviewed the uncommitted work on `feature/F14-model-serving-feature-store` (no commits beyond `main`; 11 modified and 13 new files outside `specs/`, `.specify/` and `uv.lock`): it matches the tasks and contracts with no blocking defect found by inspection, leaving three warnings (`ruff check .` and `sqlfluff lint src` clean, pytest 884 passed, 61 skipped, coverage 93.07%, which does not measure F14 code; nothing was run in a workspace and the Python 3.9 run was not repeated).

## Findings
- category: correctness
  severity: warn
  detail: T001, gate S6. `scripts/f14_smoke_test.py:266-272` (`s6`) asserts that `PUBLIC` has no `USAGE` on Postgres schema `feature_store`, but no step of the smoke test revokes it: the `connect` mode (`scripts/f14_smoke_test.py:121-126`) only publishes and reads. Production revokes it itself (`src/08b_publish_online_features.py:130-147`, `close_public`), so S6 can FAIL where the real publish step would succeed, and the revoke by the publisher role (the part that can be refused when it does not own the schema) is never tried by the smoke test. S6 also does not check the other R9 limits of the publisher that `research.md` R11 names.

- category: test-coverage
  severity: warn
  detail: T017-T019. The behaviour inside the notebooks has no test: the ownership check before any work, no `feature_deploy_log` row after a failed update, verification or probe (`src/08b_publish_online_features.py:261-291`), the publish log written only after the readback and the `PUBLIC` check (`src/08b_publish_online_features.py:167-171`), `close_public` itself, and the NaN-to-NULL `INSERT OVERWRITE` statement (`src/08_build_feature_table.py:49-55`). Only the helpers in `serving_lib.py` are tested. `gates.md` already records this for `08b`; it does not mention the `08` statement, which could run in the DuckDB harness.

- category: drift
  severity: warn
  detail: An untracked `uv.lock` (3 lines, `requires-python = ">=3.11"`) is in the repository root. No task or plan entry asks for it, the project installs from `requirements*.txt`, and T003 and `tasks.md` keep Python 3.9 compatibility. Leave it out of the F14 commit.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
