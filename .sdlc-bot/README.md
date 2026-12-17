# SDLC Pipeline Bot

An Orca-driven spec-kit pipeline with automated per-stage review. One command runs specify → plan → tasks for a feature from `docs/plan.md`, with a reviewer worker between stages.

## Usage

From an Orca terminal pane (where `echo $ORCA_TERMINAL_HANDLE` returns a handle):

```bash
orca orchestration worker-start \
  --agent claude \
  --worktree path:/Users/daniel/src/retailForecast \
  --spec "@.sdlc-bot/coordinator.md feature=F2"
```

Replace `F2` with the feature id from `docs/plan.md`.

## What happens

The coordinator worker, on each wake-up, inspects the `specs/` folder, decides the next step, dispatches one sub-worker (generation or review), and ends its turn. Orca wakes it again when that sub-worker settles. The loop ends when tasks are reviewed PASS or any review reports ISSUES.

Artifacts land in the usual spec-kit layout; reviews land under `specs/<nnn>-<slug>/reviews/<stage>-review.md`.

The coordinator never runs `/speckit-implement`, never commits, never pushes.

## Resuming after review ISSUES

1. Read the `reviews/<stage>-review.md` file named in the coordinator's final mail.
2. Fix the artifact by hand or by re-running the generation step manually (`/speckit-specify`, etc.).
3. Delete `reviews/<stage>-review.md` to signal "re-review needed".
4. Relaunch the coordinator with the same command. It picks up from the current state.

## Idempotency

Launching for a feature that already has a `specs/<nnn>-...` directory aborts with `outcome=failed`. Move or delete the directory to re-run from scratch.

## Files

- `coordinator.md` — prompt the orchestration worker follows.
- `reviewer.md` — prompt the review worker follows.
- `README.md` — this file.

## Validation status

Validated end-to-end on F1 (`docs/comparisons/` captures the comparison against
manual spec-kit and ai-sdlc runs; see `docs/comparisons/README.md`).

Not yet exercised:

- Conditional `/speckit-clarify` branch (F1 did not need clarification).
- Pause on `verdict: ISSUES` and resume after human fix (all F1 reviews
  returned PASS).
- A fresh feature on a virgin filesystem (F1 is already "learned" by this
  codebase's current state).
