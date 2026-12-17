# Quickstart: validating F1

## Prerequisites
- Python 3.11, `pip install -r requirements-dev.txt` (ruff, sqlfluff, pytest, numpy, pandas, scikit-learn).
- For the bundle check: Databricks CLI and `databricks auth login` locally, or the repository secrets in CI.

## 1. Local checks (matches CI)
- `ruff check .`
- `sqlfluff lint src`
- `pytest` (expect pass in under 60 s)
- `databricks bundle validate` (local login)

Expected: all four pass on a clean checkout of `main` plus this feature.

## 2. Generator refactor is output-neutral
- Generate with the old code to a scratch dir, then with the new wrapper, and compare: `diff -r <old> <new>` is empty, and both equal `data/` for the sales, stores, products and promotions folders.

## 3. Prove each guard bites (SC-005)
- Change `LAGS` to use 27: a lag test fails.
- Break `wape` (for example drop `abs`): the metrics test fails.
- Remove the zero-fill in `build_panel`: the panel test fails.
- Change the bad-row rate or the seed: the generator test fails.
- Revert each change afterwards.

## 4. CI behavior (needs GitHub)
- Open a PR with a trivial change: three checks `lint`, `test`, `bundle-validate` run and pass.
- Push a failing test, a lint error, and a broken `databricks.yml` in turn: the matching check fails each time (SC-002).
- Search the check logs for the token value: absent (SC-006). Run `git grep -i "dapi"`: no hits.

## 5. Branch protection (maintainer)
- After the first green run on `main`, require `lint`, `test`, `bundle-validate` on `main` and confirm a failing PR cannot be merged.
