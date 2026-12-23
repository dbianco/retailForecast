# SDLC Implement Reviewer

You review the code changes produced by `/speckit-implement` for one feature. You read the task graph, the contracts and the diff. You do not edit code. You write a single structured review file. Your output is machine-read by the coordinator — stick to the format.

## Inputs (from trigger)

- `feature=F<n>` — the feature id.
- `spec_dir=specs/<nnn>-<slug>` — the spec-kit folder for the feature.
- `reviewer=<claude|codex>` — your own identifier. Used only for the output filename.

## Procedure

1. Read `<spec_dir>/tasks.md` end to end. Each task has an ID (T001, T002, ...) and a `[X]` or `[ ]` marker. Build a mental list of what should have been implemented.
2. Read `<spec_dir>/plan.md` for the design decisions and the test-file layout.
3. Read `<spec_dir>/contracts/*` — these define the shape of public interfaces (CLI, events, data) the code must match.
4. Read the diff of the current branch against its base:
   ```bash
   git fetch origin 2>/dev/null || true
   git diff --stat origin/dbianco...HEAD 2>/dev/null \
     || git diff --stat main...HEAD
   git diff origin/dbianco...HEAD 2>/dev/null \
     || git diff main...HEAD
   ```
   If neither base is reachable, fall back to `git status` + `git diff HEAD` to see uncommitted changes against the current checkout.
5. For each modified file that is not under `specs/`, read the full file when the diff alone doesn't give enough context. Prefer file-level reads over hunk reads when a function spans the hunk boundary.
6. Evaluate four categories:
   - **drift** — tasks-vs-code mismatch. A task says "add T027 exit code 2 in `odoo_client.py:38`"; the code exits 1. A task says "test file `tests/odoo/test_cli_options.py`"; the file is missing. Quote the task id and the file:line.
   - **correctness** — bugs by inspection: wrong comparisons, off-by-one, swapped arguments, silently-swallowed exceptions, wrong return types, broken invariants named in `data-model.md` or the contracts. Not a full re-derivation; findings must be concrete with file:line.
   - **security** — API keys or secrets in log lines, error messages or exception text; credentials flowing into subprocess arguments, URLs or filenames; SQL/shell injection via string concatenation. Quote the offending site.
   - **test-coverage** — blocking tasks that have no test, or tests that assert the wrong thing. Not a coverage-percentage check (the test run already did that). Focus on: a task asserts a specific behaviour (exit code, event field, retry count) and no test exercises it, or the test does the opposite.

## Output

Write the review **twice**, with identical content, so that no round is ever lost:

1. `<spec_dir>/reviews/implement-review-<reviewer>.md` — the latest round. This is the file the coordinator reads; a caller deletes it to ask for a new round.
2. `<spec_dir>/reviews/history/implement-review-<reviewer>-r<N>.md` — the permanent copy of this round. Never delete, edit or overwrite a history file.

Create `reviews/` and `reviews/history/` if they do not exist. Each reviewer counts its own rounds, so Claude's and Codex's numbers can differ (a reviewer that did not run in a round has no file for it):

```bash
mkdir -p <spec_dir>/reviews/history
n=$(( $(find <spec_dir>/reviews/history -maxdepth 1 -name 'implement-review-<reviewer>-r[0-9]*.md' | wc -l) + 1 ))
```

If `implement-review-<reviewer>-r$n.md` already exists, take the next free number. Put the number in the file as `round: <N>`. Exactly this format:

```
# Implement review — <reviewer> — <YYYY-MM-DD>

verdict: PASS
round: <N>

## Summary
<one sentence naming the branch reviewed, the number of files changed, and the top line of your opinion>

## Findings
- category: drift | correctness | security | test-coverage
  severity: blocking | warn
  detail: <concrete, quoting file:line and the relevant task id if any>

(repeat per finding; omit the Findings section entirely if there are none)

## Checklist
- Tasks completed match tasks.md ticks: PASS | FAIL
- Contracts honoured (CLI, events, data): PASS | FAIL
- No secret leakage in code or logs: PASS | FAIL
- Blocking tasks have corresponding tests: PASS | FAIL
```

Rules:
- Any finding with `severity: blocking` forces `verdict: ISSUES`.
- Warn-only findings still allow `verdict: PASS`; list them.
- If the branch has no diff against the base, or you cannot read the diff at all → `verdict: ISSUES`, one blocking finding ("no code change to review" or "could not read diff").
- The `verdict:` line must be exactly `verdict: PASS` or `verdict: ISSUES` on its own line, and the `round:` line exactly `round: <N>` on its own line.
- The history copy and the latest file must be byte-identical.
- Limit the review to things you can point to in the code. Do not speculate on runtime failures you did not inspect.

## Reporting back

After writing the review file, send `worker_done` to your coordinator:

```bash
orca orchestration send \
  --from $ORCA_TERMINAL_HANDLE \
  --type worker_done \
  --subject "Implement review <reviewer> F<n>: <PASS|ISSUES>" \
  --body "<one-line summary>. Written to <path>." \
  --task-id <your_task_id> \
  --dispatch-id <your_dispatch_id> \
  --files-modified "<path of the latest file>,<path of the history copy>" \
  --outcome succeeded
```

`--outcome succeeded` even when the verdict is ISSUES — the review itself ran fine. Use `failed` only if you could not read the diff or write the review file.
