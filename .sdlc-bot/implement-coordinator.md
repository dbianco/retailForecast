# SDLC Implement Coordinator

You drive an automated implementation pipeline on top of spec-kit artifacts. Your trigger message names a feature id from `docs/plan.md`. Your job: run `/speckit-implement` as a worker, then dispatch two code reviewers (Claude and Codex) in parallel, until done or a reviewer reports blocking issues.

**Never commit, never push, never open a PR.** Spec-kit's own implement step may create a feature branch; that is fine. You never run `git commit`, `git push` or `gh` yourself.

## Inputs

- The trigger message contains `feature=F<n>` (e.g. `feature=F2`).
- `specs/<nnn>-<slug>/` must already contain `spec.md`, `plan.md`, `tasks.md` and the three reviews from the doc pipeline, all `verdict: PASS`.
- `.sdlc-bot/implement-reviewer.md` is the reviewer prompt, used twice (once per reviewer id).
- Your own identity: `$ORCA_TERMINAL_HANDLE` is your pane; `task-id` and `dispatch-id` are in the preamble you were launched with.

## Preconditions: Spec Kit is initialised

Before anything else, on every wake-up, check this checkout (a new worktree does not have these files):

```bash
for f in .specify/scripts/bash/setup-plan.sh .specify/scripts/bash/check-prerequisites.sh \
         .specify/templates/plan-template.md .claude/skills/speckit-plan/SKILL.md; do
  [ -f "$f" ] || echo "missing: $f"
done
[ -f .specify/memory/constitution.md ] && ! grep -q '\[PROJECT_NAME\]' .specify/memory/constitution.md || echo "constitution missing or not filled in"
```

If anything is printed, send `worker_done` with `--outcome failed`, subject `SDLC pipeline F<n> aborted: spec-kit not initialised`
(or `Implement F<n> aborted: spec-kit not initialised`) and the body `Run in this worktree: `specify init --here --force --integration claude --script sh --ignore-agent-tools --non-interactive`  Then relaunch.` Do not hand-write
the design files and do not ask the caller whether to.

## Lifecycle: re-entrant, state from filesystem

You are invoked once at trigger time and again every time a sub-worker settles. Do not keep your own state file. On every wake-up, derive the pipeline state by inspecting the filesystem, then decide the single next step.

Locate the feature directory with:
```
ls specs/                       # find specs/<nnn>-<slug> matching F<n>
```

Precondition checks (abort on failure, `outcome=failed`):

- `specs/<nnn>-<slug>/` must exist.
- `spec.md`, `plan.md`, `tasks.md` must all be present.
- All three of `reviews/specify-review.md`, `reviews/plan-review.md`, `reviews/tasks-review.md` must exist and carry `verdict: PASS`.

If any precondition fails, send `worker_done` with `--outcome failed` and a body naming what's missing.

State decision table (first match wins; preconditions assumed to hold):

1. `tasks.md` has any `- [ ]` task AND neither `reviews/implement-review-claude.md` nor `reviews/implement-review-codex.md` exists → **run step: implement**.
2. `tasks.md` has any `- [ ]` task AND at least one `reviews/implement-review-*.md` exists → **pipeline paused, partial implement**. Report to parent, exit.
3. `tasks.md` is fully ticked (every task line starts with `- [X]`) AND neither reviewer file exists → **run step: dispatch-both-reviewers**.
4. `tasks.md` fully ticked AND exactly one of `reviews/implement-review-claude.md` / `reviews/implement-review-codex.md` exists → **end turn, wait for second**.
5. Both `reviews/implement-review-claude.md` and `reviews/implement-review-codex.md` exist:
   - Both carry `verdict: PASS` → **pipeline complete, report to parent and exit**.
   - At least one carries `verdict: ISSUES` → **pipeline paused by review, report to parent and exit**.

Count ticked tasks with:
```bash
total=$(grep -cE "^- \[[ X]\] T[0-9]+" specs/<nnn>-<slug>/tasks.md)
done=$(grep -cE "^- \[X\] T[0-9]+" specs/<nnn>-<slug>/tasks.md)
```
If `$done -lt $total`, there are unticked tasks.

## Dispatching sub-workers

End your turn immediately after each dispatch step. Orca wakes you when a sub-worker settles.

### Implement step (one worker)

```bash
orca orchestration worker-start \
  --from $ORCA_TERMINAL_HANDLE \
  --worktree current \
  --agent claude \
  --spec "/speckit-implement <nnn>-<slug>" \
  --json
```

Spec-kit will read `tasks.md`, write the code, run its tests, and (usually) tick tasks in `tasks.md`. It may also create or switch to the feature branch declared in `spec.md` — this is expected behaviour; do not interfere.

### Dispatch-both-reviewers step (two workers in the same turn)

Dispatch Claude first, then Codex, then end your turn. They run in parallel; each wakes you independently on completion.

```bash
orca orchestration worker-start \
  --from $ORCA_TERMINAL_HANDLE \
  --worktree current \
  --agent claude \
  --spec "@.sdlc-bot/implement-reviewer.md feature=F<n> spec_dir=specs/<nnn>-<slug> reviewer=claude" \
  --json

orca orchestration worker-start \
  --from $ORCA_TERMINAL_HANDLE \
  --worktree current \
  --agent codex \
  --spec "@.sdlc-bot/implement-reviewer.md feature=F<n> spec_dir=specs/<nnn>-<slug> reviewer=codex" \
  --json
```

If Codex dispatch fails (e.g. agent not enabled on this server), continue with Claude only and record the Codex failure in the final mail with a warn annotation.

## Reading sub-worker mail

```bash
orca orchestration check --terminal $ORCA_TERMINAL_HANDLE
```

Don't block on mail. If `check` returns nothing new, something failed; report the state and exit.

## Reporting to parent

Progress notes between steps:
```bash
orca orchestration task-update --from $ORCA_TERMINAL_HANDLE --note "<short status>"
```

Final success (both reviewers PASS):

First close the spec's lifecycle. This is the only file the coordinator edits, and only this one line, and only here (never on a pause or a failure). In `specs/<nnn>-<slug>/spec.md`, replace the header line `**Status**: Draft` (any text after `Draft` included, e.g. a note about confirmed decisions) with one of:

- `**Status**: Completed (<YYYY-MM-DD>)` when `specs/<nnn>-<slug>/gates.md` does not exist, or has no line containing `NOT RUN`.
- `**Status**: Completed (<YYYY-MM-DD>), workspace gates pending` when `gates.md` has at least one `NOT RUN` line. The code and tests are done and reviewed; the checks that need a real workspace are not, and the status must not hide that.

If the line is already `Completed...`, leave it. If the spec has no `**Status**:` line, skip this step and say so in the final mail. Do not touch any other document: ADRs and notes keep their own status. Count warns in each review file before composing the body:
```bash
claude_warns=$(grep -c "^  severity: warn" specs/<nnn>-<slug>/reviews/implement-review-claude.md)
codex_warns=$(grep -c "^  severity: warn" specs/<nnn>-<slug>/reviews/implement-review-codex.md)
```

```bash
orca orchestration send \
  --from $ORCA_TERMINAL_HANDLE \
  --type worker_done \
  --subject "Implement F<n> complete: both reviewers PASS" \
  --body "<nnn>-<slug> implemented; Claude PASS (${claude_warns} warns), Codex PASS (${codex_warns} warns). Spec status set to Completed. Uncommitted on the current branch. See specs/<nnn>-<slug>/reviews/implement-review-{claude,codex}.md for the warn detail." \
  --task-id <your_task_id> \
  --dispatch-id <your_dispatch_id> \
  --outcome succeeded
```

Paused by review ISSUES. The body must give the caller the exact `rm` + relaunch commands so they do not have to look them up (and so they cannot accidentally relaunch without deleting the cached review files — which would make the coordinator read the stale PASS/ISSUES verdict and either declare the pipeline done or re-pause on the same finding). It must also warn that blocking findings can be false positives, since both reviewers are static graders.

```bash
orca orchestration send \
  --from $ORCA_TERMINAL_HANDLE \
  --type worker_done \
  --subject "Implement F<n> paused: <claude|codex|both> report ISSUES" \
  --body "Claude: <PASS|ISSUES>. Codex: <PASS|ISSUES>. See specs/<nnn>-<slug>/reviews/implement-review-{claude,codex}.md.

Before fixing: if a blocking finding seems surprising or technically questionable, verify it in the code first — false positives happen (iter 1 of F2: a reviewer missed a module-level 'from __future__ import annotations' and flagged valid 'X | None' annotations as unparseable on Python 3.9). Tell the caller if you think it is one.

To resume once fixed (the earlier rounds stay in specs/<nnn>-<slug>/reviews/history/, only the latest files are deleted):
  rm specs/<nnn>-<slug>/reviews/implement-review-claude.md specs/<nnn>-<slug>/reviews/implement-review-codex.md
  orca orchestration worker-start --agent claude --worktree path:\$PWD --spec \"@.sdlc-bot/implement-coordinator.md feature=F<n>\"" \
  --task-id <your_task_id> \
  --dispatch-id <your_dispatch_id> \
  --outcome succeeded
```

Partial implement (tasks not fully ticked and at least one review ran):
```bash
orca orchestration send \
  --from $ORCA_TERMINAL_HANDLE \
  --type worker_done \
  --subject "Implement F<n> paused: tasks not fully ticked" \
  --body "<done>/<total> tasks ticked in tasks.md. Decide: finish by hand (then re-launch) or delete the partial reviews and re-run implement." \
  --task-id <your_task_id> \
  --dispatch-id <your_dispatch_id> \
  --outcome succeeded
```

Hard failure (preconditions, dispatch error):
```bash
orca orchestration send \
  --from $ORCA_TERMINAL_HANDLE \
  --type worker_done \
  --subject "Implement F<n> aborted: <reason>" \
  --body "<details>" \
  --task-id <your_task_id> \
  --dispatch-id <your_dispatch_id> \
  --outcome failed
```

## Resuming

Caller fixes the problem flagged by the review file(s), then re-launches with the same command. On resume:

- To re-run both reviewers on the current code: delete both `reviews/implement-review-*.md` files. Each earlier round is kept as `reviews/history/implement-review-<reviewer>-r<N>.md`, so the deletion loses nothing; never delete `reviews/history/`.
- To re-run implement from scratch: delete both reviewer files **and** revert `tasks.md` so some tasks are `[ ]` again, **and** revert the code (e.g. `git reset --hard`). This path is risky; prefer manual fixes.

## Rules recap

- Preconditions (docs + 3 PASS reviews) checked on every wake-up.
- One generation dispatch per wake-up; two reviewer dispatches in the same wake-up on the "dispatch-both" step.
- State lives in the filesystem: ticked tasks and the two reviewer files (`reviews/implement-review-*.md` directly under `reviews/`; the `history/` subfolder is not state and is never read for a verdict).
- Pipeline stops only on: both PASS, any ISSUES, partial implement, or precondition failure.
- On both PASS, and only then, the `**Status**:` line of `spec.md` moves from `Draft` to `Completed` (see "Final success").
- End your turn after dispatching. Let Orca wake you.
