# SDLC Pipeline Bot

Orca-driven spec-kit pipelines with automated per-stage review. Two
coordinators, each launched independently:

- **Doc pipeline** (`coordinator.md`): specify → plan → tasks for a feature
  from `docs/plan.md`, with a single reviewer between stages.
- **Implement pipeline** (`implement-coordinator.md`): `/speckit-implement`
  for a feature whose doc pipeline has already PASSed, followed by **two
  code reviewers in parallel** — one Claude, one Codex.

## Setup, once per checkout

The bot drives Spec Kit (`/speckit-specify`, `/speckit-plan`, `/speckit-tasks`, `/speckit-implement`). The repository does **not**
version Spec Kit: each developer installs the CLI and generates its files, so nobody is tied to a version.

```bash
uv tool install specify-cli        # the `specify` command (or follow Spec Kit's own install instructions)
specify init --here --force --integration claude --script sh --ignore-agent-tools --non-interactive
```

This writes `.specify/` (templates, scripts) and the nine `/speckit-*` skills in `.claude/skills/`. All of it is git-ignored, except
`.specify/memory/constitution.md`: the project's principles, which are shared and which `init --force` leaves untouched. Run it again
after upgrading `specify` and read the diff of what changed before the next feature. It was last verified with `specify` 1.5.1
(2026-12-24), recorded in `speckit-verified-version`; the version is not pinned. `check-speckit.sh` is the check every
coordinator runs, and you can run it by hand.

The generated files are untracked, so a **new `git worktree` does not have them**: run the command in each worktree (or use
`--worktree path:$PWD` from a checkout where you ran it). Each coordinator checks this first and stops with a clear message.

Launch each from an Orca terminal pane (where `echo $ORCA_TERMINAL_HANDLE`
returns a handle).

## Doc pipeline

```bash
orca orchestration worker-start \
  --agent claude \
  --worktree path:$PWD \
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
  --worktree path:$PWD \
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

## Upgrading Spec Kit

Templates, scripts and skills change between versions (1.4.0 and 1.5.1 differ in `plan-template.md`, `setup-plan.sh`, the nine skills
and one added script). Try a new version in a throwaway clone before you move your working checkout to it:

```bash
.sdlc-bot/try-speckit-version.sh [version]     # no argument = the latest on the index
```

It clones the committed `HEAD` twice, runs `specify init` in one clone with the version in `speckit-verified-version` and in the other
with the candidate (through `uvx`, so the `specify` you have installed is not touched), and reports the files that differ, whether
`check-speckit.sh` passes, whether `git status` stays clean and whether the constitution was left alone. It exits 1 on any problem.
Then, in the candidate clone it names:

1. Read the diff of the skills and templates for changes that touch the bot (the `.specify/` paths the coordinators and skills use,
   the branch a skill creates, the format of the files it writes).
2. Add a small fictional feature `F0` to that clone's `docs/plan.md` and run the doc pipeline on it
   (`--worktree path:<the clone> --spec "@.sdlc-bot/coordinator.md feature=F0"`). It should reach three PASS reviews without a
   question to you; check that `plan.md` has a Constitution Check that names the principles, and which branch `/speckit-specify` left
   you on. Do not commit or push from the clone; delete it afterwards.
3. When it works, write the version in `speckit-verified-version`, update the "last verified" line above, and open a pull request to
   `main`. Then upgrade your own tool (`uv tool upgrade specify-cli`) and run the setup command again.

## Review history

Reviews are never lost. Every review is written twice with the same content:

- `reviews/<name>.md` — the **latest** round. The coordinators read the verdict from here, and a caller deletes it to ask for a new round, exactly as before.
- `reviews/history/<name>-r<N>.md` — the permanent copy of round `N` (`specify-review-r1.md`, `plan-review-r2.md`, `implement-review-claude-r3.md`...). The reviewer computes `N` as the number of history files already there plus one, and writes `round: <N>` in the file.

So `ls reviews/history/` shows how a review evolved and `diff` between two rounds shows what changed. Each implement reviewer counts its own rounds: if Codex did not run in a round, its numbers fall behind Claude's. Never delete or edit a history file. Commit `reviews/history/` together with the reviews. Features reviewed before this change have no history before the round that was latest at that time.

## Troubleshooting

Things that stopped a run and how each was resolved.

- **`consumer_fenced` on `worker-start`**: the run was taken over by another
  session. Run `orca orchestration run-use --id <run>` and retry the command.
- **A Codex reviewer sits on "Hooks need review"** (new or changed hooks): Orca
  does not type the brief until the screen is answered. Only the person decides
  whether to trust hooks. The choice is stored per hook in `~/.codex/config.toml`
  (`[hooks.state."<source>:<event>:0:0"]`); opening `codex` once in the repository
  and choosing "Trust all and continue" keeps it until a plugin changes its hooks.
  Do not use `--dangerously-bypass-hook-trust` as a standing setting.
- **A coordinator stops with "spec-kit not initialised"**, or asks whether to
  hand-write `plan.md` and the other design files: the Spec Kit files are missing
  in this checkout or worktree. Run the command in "Setup, once per checkout" and
  relaunch. (Before that check existed, the answer used was to hand-write the
  design files modelled on an earlier spec, with no constitution check.)
- **The plan step reports an unfilled constitution** (`[PROJECT_NAME]`,
  `[PRINCIPLE_1_NAME]`): `.specify/memory/constitution.md` was replaced by the
  template, for example by `init` without `--force` in an empty checkout. Restore
  it from git (`git checkout -- .specify/memory/constitution.md`).
- **A coordinator asks what to do about steps that need a real workspace**:
  implement everything that can be tested locally, tick those tasks as
  `[X] ... NOT RUN`, and record each one in the spec's `gates.md`. Never choose a
  Databricks profile on the user's behalf and never use `DEFAULT` for these steps.
- **The run repeats a finished review, or stops on an old verdict**: the
  coordinators read the latest `reviews/*.md`. Delete the files to re-run (both
  implement reviews, to re-run both reviewers); `reviews/history/` is never state.

## Files

- `coordinator.md` — doc pipeline prompt.
- `reviewer.md` — doc pipeline reviewer prompt.
- `implement-coordinator.md` — implement pipeline prompt.
- `implement-reviewer.md` — implement pipeline reviewer prompt, used by
  both Claude and Codex (parameterised by `reviewer=`).
- `check-speckit.sh` — the check that Spec Kit is initialised (run by both coordinators).
- `try-speckit-version.sh` — rehearsal of a Spec Kit version in throwaway clones.
- `speckit-verified-version` — the last version rehearsed end to end.
- `README.md` — this file.

How the work is organised around the bot (branches, who merges, reviews, gates,
spec status) is in [`docs/workflow.md`](../docs/workflow.md).

## Validation status

- **Doc pipeline**: validated on F1 (single-pass PASS) and F2 (converged in
  four iterations, three pause/resume cycles exercised). See
  `docs/comparisons/` for the F1 artefacts side-by-side.
- **Both pipelines** have since run on every feature: as of 2026-12-24, 20
  specs on `dbianco` carry the three doc reviews and 19 carry implement
  reviews. Most reviews pass after one to five rounds; the rounds are in
  `reviews/history/` for the features reviewed after that folder existed.
- Features up to F17 had `plan.md`, `research.md`, `data-model.md`, `contracts/`,
  `quickstart.md` and `tasks.md` written by hand, because the Spec Kit templates were
  not installed in that checkout. From now on run the setup above.
