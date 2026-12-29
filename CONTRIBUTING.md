# Contributing

This file is the short version for someone starting on the project. The full version, with every local check and the CI
details, is `CONTRIBUTING.md` on the `dbianco` branch.

## Which branch is for what

- **`main`** holds the SDLC bot (`.sdlc-bot/`), the strategic plan (`docs/plan.md`), the onboarding documents
  (`docs/workflow.md`, this file, `README.md`) and the Spec Kit constitution. Nothing else is merged here.
- **`dbianco`** is the integration branch for all feature work. Every feature is built on a branch named
  `feature/F<n>-<short-name>` that starts from `origin/dbianco` and is merged back into `dbianco` by pull request.
- Features are never merged into `main`. Changes to the bot, the plan or the onboarding documents go to `main`, and
  `main` is then merged into `dbianco` so the two do not drift.

How a feature goes from an entry in `docs/plan.md` to a merged pull request is in [`docs/workflow.md`](docs/workflow.md);
the bot that runs the document and implementation stages is in [`.sdlc-bot/README.md`](.sdlc-bot/README.md). Before your
first feature, run the Spec Kit setup described there (`specify init --here --force ...`, once per checkout and per
`git worktree`).

## Who merges

`main` is protected by the ruleset `protect-main`: no deletion, no force push, and a pull request with one approval and a
code owner review (`.github/CODEOWNERS`) is required. The repository owner merges. Open the pull request, describe what you
checked and what you did not, and wait for the merge; do not merge your own.

## Checks before you push

CI runs on pull requests to `dbianco` (`lint`, `test`, `odoo`, `adapter`, `bundle-validate`). On a checkout of `dbianco`, run
the same checks locally:

```bash
pip install -r requirements-dev.txt
ruff check .
sqlfluff lint src
pytest
databricks bundle validate     # needs `databricks auth login`
```

For a change to a document or to the bot, run the tests that tie text to code (`pytest tests/test_spec_status.py` and the
ones next to the file you changed): they fail when a hand-kept text and the code disagree.

## Rules that are easy to miss

- **Never pick a Databricks profile for someone else**, and never use `DEFAULT` for a gate or a deploy unless its owner
  chose it. Steps that change a workspace need that person's go-ahead.
- **A gate you did not run is `NOT RUN`**, with what it needs, never `PASS`. See `specs/<nnn>-<slug>/gates.md`.
- **Never edit `data/`**: it holds deliberately bad rows that the pipeline's expectations drop.
- **Source code, comments, log messages and test names are in English.** Spanish is for domain data and project documents.
- **No secrets in the repository**, in a log or in a request to an outside service. `.claude/` stays ignored.

## Workspace token for `bundle-validate` (owner, one time)

The `bundle-validate` job authenticates to a Databricks workspace with two secrets of the GitHub Environment
`databricks-validate`, and each run waits for the owner's approval. Nothing is deployed: the job only runs
`databricks bundle validate`.

1. Settings, Environments, New environment, named exactly `databricks-validate`, with yourself as required reviewer.
2. In the workspace, create a personal access token with a short lifetime (for example 90 days) and the comment `github-ci`.
   It needs the `sql` scope: without it the job fails with HTTP 403 while resolving the SQL warehouse (this is what kept
   the job red from 2026-12-17 to 2026-12-23).
3. Add the environment secrets `DATABRICKS_HOST` and `DATABRICKS_TOKEN`, and delete any repository-level secret with the same
   names, because a repository secret is readable by every workflow.
4. Rotate before the token expires: create the new token, update the secret, then revoke the old one.

An expired or under-scoped token fails the step "Check workspace credentials", not "Validate bundle", so an authentication
problem can be told from an error in the bundle.
