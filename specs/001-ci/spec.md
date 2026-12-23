# F1 — Automated checks for retail changes

Developers need a reproducible way to detect data regressions before merging. Reviewers should see separate lint, test and bundle results. This change does not deploy resources or change business logic.

## Verification plan
- Use a 120-day, two-store, three-product panel. Check missing historical sales, future nulls, the 28-day cutoff and signed bias versus absolute error.
- Run the generator twice under independent temporary paths. Compare all 26 CSVs byte for byte, row counts and the 167 missing stores plus 168 negative quantities.
- Run Python 3.11 with the pinned dependencies. Keep the test step under one minute and measure the whole workflow against the five-minute target on GitHub.
- Run the following from the repository root in a clean virtual environment.

~~~sh
python -m pip install -r requirements-test.txt -r requirements-lint.txt
ruff check .
sqlfluff lint src
python -m pytest -q
databricks bundle validate
~~~

## Pull request checklist
- [ ] Compare feature/F1-nsandrin-ci to nsandrin-clean. Run lint and test on push and again on pull request.
- [ ] A maintainer must configure the protected databricks-validate environment with trusted reviewers, DATABRICKS_HOST and least-privilege DATABRICKS_TOKEN. Confirm the target workspace supports token authentication. If unavailable on Free Edition, use a compatible workspace. Never commit credentials.
- [ ] Run bundle-validate on the trusted internal pull request. It fails on missing settings. Fork and Dependabot runs skip it and require separate validation on a trusted branch.
- [ ] Require lint, test and bundle-validate on main through repository settings. Confirm a failing check prevents merging and record elapsed time. A green local run does not verify branch protection.
- [ ] Obtain human review before integration. Automated specification and implementation reviews have not been recorded on this branch.
