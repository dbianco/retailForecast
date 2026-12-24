# Quickstart: validating F1

Prerequisites: Python 3.11, repo checked out, `pip install -r requirements-dev.txt`.

1. **Local style**: `ruff check .` and `sqlfluff lint src` exit 0 on `main` content.
2. **Local tests**: `pytest` passes in under 60 s (SC-004). Expected: forecast tests and generator tests all green.
3. **No behaviour change**: `python src/01_generate_data.py /tmp/gen_check` (use the session scratchpad), then `diff -r /tmp/gen_check data` shows no differences in stores, products, promotions and sales (the Odoo folder is not generated).
4. **Bad rows guard**: change a seed or the 0.001 rate locally; `pytest tests/test_datagen.py` fails.
5. **PR flow**: open a PR with a trivial change; `lint`, `test`, `bundle-validate` appear and pass (SC-001, SC-003).
6. **Failure reporting**: push a PR with a broken test and a ruff error; merge is blocked and logs show test name and file:line (US1, US2).
7. **Bundle**: break `databricks.yml` in a PR; `bundle-validate` fails with the reason (US4). Inspect logs and `git log -p` for the host and token: none present (SC-005).
8. **Fork PR**: from a fork, `bundle-validate` shows skipped, `lint` and `test` still run.
9. **Branch protection**: in repo settings, `main` requires `lint`, `test` (and `bundle-validate` if D5 allows).
