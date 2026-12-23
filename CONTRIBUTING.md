# Contributing

Every pull request into `main` runs three checks, defined in `.github/workflows/ci.yml`: `lint`, `test` and `bundle-validate`. Branch protection makes all three a merge gate. Run the same commands locally before you push.

## Local setup

Use Python 3.11.

```sh
python3.11 -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-lint.txt -r requirements-test.txt
ruff check .
sqlfluff lint src
python -m pytest -q
# optional, needs your own workspace login:
databricks bundle validate --target dev
```

Dependencies are pinned exactly, so exit code 0 locally means the matching CI check passes on the same commit. The tests never write to `data/`: the generator test writes to a pytest temporary directory.

## Checks run on every pull request

| Check | Command | Passes when | Timeout |
| --- | --- | --- | --- |
| `lint` | `ruff check .` then `sqlfluff lint src` (both always run) | No ruff findings (rules `E4, E7, E9, F`, minus the documented per-file ignores in `pyproject.toml`), and no sqlfluff parse errors or `LT01`/`LT02` findings in `src/**/*.sql` (Databricks dialect) | 5 min |
| `test` | `python -m pytest -q --durations=5` | All tests in `tests/` pass: 28-day look-back, WAPE and bias, panel zero-fill, generator row counts per file, the 335 bad rows and reproducibility | 5 min job, 1 min pytest |
| `bundle-validate` | `databricks bundle validate --target dev` | The bundle validates against the workspace in the secrets below. It never deploys or runs anything | 5 min |

Triggers:

- `pull_request` into `main` (opened, synchronize, reopened) is the merge gate.
- `push` to `main` and `nsandrin-clean` runs all three checks on direct pushes as well. `lint` and `test` never read secrets.
- `workflow_dispatch` is a manual re-run. Only users with write access can start it, so it counts as trusted.

A newer push to the same pull request cancels the older run.

The job names are the required status-check names. **Renaming a job is a breaking change**: update the branch protection rule below, `specs/001-ci-pipeline/contracts/ci-checks.md` and this file in the same pull request.

## Bundle validation secrets

`bundle-validate` needs two **repository secrets**. Create them under Settings → Secrets and variables → Actions → New repository secret:

| Secret | Value |
| --- | --- |
| `DATABRICKS_HOST` | Workspace URL, for example `https://<workspace>.cloud.databricks.com` |
| `DATABRICKS_TOKEN` | Personal access token of the identity described below |

Token guidance:

- Create the token for a **dedicated, non-admin identity**, not a person's admin account. `bundle validate` only reads workspace metadata. A PAT can't be limited to read-only, so least privilege comes from the identity: no admin rights, and `CAN_VIEW` on the bundle's workspace folder.
- Set a **90-day lifetime**. Rotate the token before it expires by creating a new one, updating the secret, and then revoking the old one. An expired or revoked token makes `bundle-validate` fail with the CLI's authentication error.
- The secrets reach only the bundle-validation steps, as step `env`. The workflow never echoes them, never uses `set -x`, and GitHub masks them in logs as `***`. Never commit a token or a `.databrickscfg` file.

**Databricks Free Edition.** The bundle uses only serverless compute, so it is compatible with Free Edition. Before you make `bundle-validate` required, confirm that you can create a token there: User Settings → Developer → Access tokens. If that option is missing, point both secrets at a full (trial or paid) workspace instead. The workflow stays the same. Record the outcome in the pull request that enables the check.

If either secret is missing, the check fails with:

```
Bundle validation credentials are missing: set repository secrets DATABRICKS_HOST and DATABRICKS_TOKEN
```

**Fork and bot pull requests fail on purpose.** GitHub doesn't give repository secrets to pull requests from forks or to bot-triggered runs such as Dependabot. A skipped required check would count as passing, so `bundle-validate` **fails** for them with:

> Bundle validation needs repository secrets, which are not available to pull requests from forks or bots. A maintainer must push this branch to the repository and open the PR from there.

The maintainer fix is to fetch the contributor's branch and push it to a branch in this repository, for example `git fetch <fork-url> <branch>:review/<name>` and then `git push origin review/<name>`. Then open a new pull request from that branch, or re-run the workflow with `workflow_dispatch`. `lint` and `test` still run on fork pull requests and report on their own.

This replaces the wording in `specs/001-ci-pipeline/spec.md` (Edge Cases and Assumptions), where fork and bot pull requests "skip it visibly". A visible failure is used instead so the gate can't be bypassed (FR-012, research R12).

## Branch protection on main

A maintainer applies this rule under Settings → Branches → Add branch protection rule, branch name pattern `main`:

- Require a pull request before merging, with at least **1 approval**.
- Require status checks to pass before merging: **`lint`**, **`test`**, **`bundle-validate`**.
- Require branches to be up to date before merging.
- Do not allow bypassing the above settings (include administrators).

With the rule in place, a pull request with any failing check can't be merged. Optionally, apply the same rule with the GitHub CLI (needs admin rights):

```sh
gh api -X PUT repos/{owner}/{repo}/branches/main/protection \
  -H "Accept: application/vnd.github+json" \
  --input - <<'EOF'
{
  "required_status_checks": { "strict": true, "contexts": ["lint", "test", "bundle-validate"] },
  "enforce_admins": true,
  "required_pull_request_reviews": { "required_approving_review_count": 1 },
  "restrictions": null
}
EOF
```
