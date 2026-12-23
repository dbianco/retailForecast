# SDLC Pipeline Bot

Orca-driven spec-kit pipelines with automated per-stage review. Two
coordinators, each launched independently:

- **Doc pipeline** (`coordinator.md`): specify → plan → tasks for a feature
  from `docs/plan.md`, with a single reviewer between stages.
- **Implement pipeline** (`implement-coordinator.md`): `/speckit-implement`
  for a feature whose doc pipeline has already PASSed, followed by **two
  code reviewers in parallel** — one Claude, one Codex.

Launch each from an Orca terminal pane (where `echo $ORCA_TERMINAL_HANDLE`
returns a handle).

## Doc pipeline

```bash
orca orchestration worker-start \
  --agent claude \
  --worktree path:/Users/daniel/src/retailForecast \
  --spec "@.sdlc-bot/coordinator.md feature=F2"
```

The coordinator inspects `specs/`, decides the next step, dispatches one
sub-worker (generation or review), and ends its turn. Orca wakes it when
the sub-worker settles. The loop ends when `tasks.md` is reviewed PASS or
any review reports ISSUES.

Artifacts land in the usual spec-kit layout; reviews land under
`specs/<nnn>-<slug>/reviews/{specify,plan,tasks}-review.md` (latest round) with
a copy of every round in `reviews/history/`.

The doc coordinator never runs `/speckit-implement`, never commits, never
pushes.

### Resuming after review ISSUES (doc pipeline)

1. Read the `reviews/<stage>-review.md` file named in the coordinator's
   final mail.
2. Fix the artifact by hand or by re-running the generation step manually
   (`/speckit-specify`, etc.).
3. Delete `reviews/<stage>-review.md` to signal "re-review needed" (the round stays in `reviews/history/`, see "Review history").
4. Relaunch the coordinator with the same command. It picks up from the
   current state.

### Idempotency

Launching the doc pipeline for a feature that already has a
`specs/<nnn>-...` directory aborts with `outcome=failed`. Move or delete
the directory to re-run from scratch.

## Implement pipeline

Only launch this after the doc pipeline has returned Full PASS for the
feature and you want the code written.

```bash
orca orchestration worker-start \
  --agent claude \
  --worktree path:/Users/daniel/src/retailForecast \
  --spec "@.sdlc-bot/implement-coordinator.md feature=F2"
```

Preconditions checked on every wake-up:

- `specs/<nnn>-<slug>/{spec,plan,tasks}.md` present.
- All three of `reviews/{specify,plan,tasks}-review.md` carry
  `verdict: PASS`.

Flow:

1. Coordinator dispatches a Claude worker running
   `/speckit-implement <nnn>-<slug>`. Spec-kit writes the code, runs its
   tests, and ticks `tasks.md`.
2. On completion, coordinator dispatches **both reviewers in parallel**
   in the same wake-up turn:
   - A Claude worker reading `implement-reviewer.md` with
     `reviewer=claude`.
   - A Codex worker reading the same file with `reviewer=codex`.
3. Each reviewer writes to a distinct file so they do not collide:
   `reviews/implement-review-claude.md`,
   `reviews/implement-review-codex.md`.
4. Coordinator aggregates verdicts: both PASS → complete; any ISSUES →
   pause.

The implement coordinator never commits, never pushes, never opens a PR.
Spec-kit's own `/speckit-implement` may create or switch to the feature
branch declared in `spec.md`; that is normal.

### Resuming the implement pipeline

- **Review ISSUES**: read the review file(s) named in the final mail, fix
  the code by hand, delete the affected
  `reviews/implement-review-{claude,codex}.md` files (their rounds stay in
  `reviews/history/`), relaunch.
- **Partial implement** (`tasks.md` not fully ticked but a review already
  ran): decide between finishing the remaining tasks by hand then
  re-launching, or deleting both reviewer files and re-running
  `/speckit-implement` from scratch — the latter requires reverting the
  code too.
- **Disagreement** (one reviewer PASS, one ISSUES): coordinator pauses
  and names both verdicts in its final mail. Read both files, decide
  whether to act on the ISSUES findings, then either delete the ISSUES
  file (after fixing) or delete both to re-review.

### Codex availability

The implement coordinator uses `--agent codex` for the second reviewer.
If the Codex agent is not enabled on this Orca worker server, that
dispatch fails and the coordinator reports "Codex unavailable, Claude-
only review". The pipeline still produces a Claude review.

## Spec status

Each `spec.md` starts as `**Status**: Draft`. When the implement pipeline ends with both reviewers PASS, the implement coordinator rewrites that one line:

- `**Status**: Completed (<date>)`, or
- `**Status**: Completed (<date>), workspace gates pending` when the spec's `gates.md` still has `NOT RUN` lines (code and tests done and reviewed, the checks that need a real workspace not run).

A pause, a failure or a partial implement leaves `Draft`. When a gate is later run for real, update the line by hand (drop `, workspace gates pending` once no `NOT RUN` is left). Other documents keep their own status (ADRs use `accepted`, for example).

## Review history

Reviews are never lost. Every review is written twice with the same content:

- `reviews/<name>.md` — the **latest** round. The coordinators read the verdict from here, and a caller deletes it to ask for a new round, exactly as before.
- `reviews/history/<name>-r<N>.md` — the permanent copy of round `N` (`specify-review-r1.md`, `plan-review-r2.md`, `implement-review-claude-r3.md`...). The reviewer computes `N` as the number of history files already there plus one, and writes `round: <N>` in the file.

So `ls reviews/history/` shows how a review evolved and `diff` between two rounds shows what changed. Each implement reviewer counts its own rounds: if Codex did not run in a round, its numbers fall behind Claude's. Never delete or edit a history file. Commit `reviews/history/` together with the reviews. Features reviewed before this change have no history before the round that was latest at that time.

## Files

- `coordinator.md` — doc pipeline prompt.
- `reviewer.md` — doc pipeline reviewer prompt.
- `implement-coordinator.md` — implement pipeline prompt.
- `implement-reviewer.md` — implement pipeline reviewer prompt, used by
  both Claude and Codex (parameterised by `reviewer=`).
- `README.md` — this file.

## Validation status

- **Doc pipeline**: validated end-to-end on F1 (single-pass PASS) and F2
  (converged in four iterations, three pause/resume cycles exercised).
  See `docs/comparisons/` for F1 artefacts side-by-side.
- **Implement pipeline**: new, not yet exercised.
