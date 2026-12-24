# How work moves through this repository

For a new developer: what each branch is for, how a feature goes from `docs/plan.md` to a merged pull request, and the
conventions you will meet in every spec. The automation is described in [`.sdlc-bot/README.md`](../.sdlc-bot/README.md).

## Branches

- **`main`** holds the SDLC bot (`.sdlc-bot/`), the strategic plan (`docs/plan.md`) and these onboarding documents. No feature
  code is merged here.
- **`dbianco`** is the integration branch: every feature lands here, and it is the branch to clone to run the demo.
- **`feature/F<n>-<short-name>`** branches start from `dbianco` and are merged back into it by pull request.

Changes that belong on `main` go by pull request and then come back into `dbianco` by a pull request from `main`, so the two
never diverge in the files they share.

`main` is protected by the ruleset `protect-main`: no direct push, no force push, no deletion, and a pull request needs the
approval of the code owner (`.github/CODEOWNERS`). Only the repository owner merges, so open the pull request and wait; do not
merge your own.

## Before your first feature

The bot drives Spec Kit, and the repository does not version it. Once per checkout (and once in each new `git worktree`):

```bash
uv tool install specify-cli
specify init --here --force --integration claude --script sh --ignore-agent-tools --non-interactive
```

Everything it generates is git-ignored except `.specify/memory/constitution.md`, the project's principles, which every plan is
checked against. Details, the verified version and how to try a new Spec Kit version before adopting it: "Setup" and "Upgrading Spec Kit" in [`.sdlc-bot/README.md`](../.sdlc-bot/README.md).

## From the plan to a merged feature

1. Pick a feature `F<n>` in [`docs/plan.md`](plan.md). Its entry is the source of truth for the intent.
2. **Documents**: the doc coordinator runs spec-kit (`specify`, `plan`, `tasks`) into `specs/<nnn>-<slug>/`, and a reviewer
   checks each stage. Each stage needs `verdict: PASS` before the next one starts.
3. **Implementation**: the implement coordinator runs `/speckit-implement`, then a Claude and a Codex reviewer read the diff in
   parallel. Both must pass.
4. **Commits**: two on the feature branch, the implementation (specs, code, tests, documentation) and then the reviews.
5. **Pull request** against `dbianco`. The owner merges it.

Every review is kept: the latest in `reviews/<name>.md` and each round in `reviews/history/<name>-r<N>.md`.

## Conventions you will meet in every spec

- **Gates and `NOT RUN`.** A step that needs a real Databricks workspace, account or credential is not improvised. It is ticked
  as `[X] ... NOT RUN` in `tasks.md` and recorded in the spec's `gates.md` with what it needs. A gate becomes `PASS` or `FAIL`
  only when someone has run it, with the date and the mode. Never pick a CLI profile for someone else and never use `DEFAULT`
  for these steps.
- **Spec status.** `spec.md` starts as `**Status**: Draft`. When both implement reviews pass it becomes
  `Completed (<date>)`, with `, workspace gates pending` while `gates.md` still has `NOT RUN` lines. A test on `dbianco` keeps
  the field honest.
- **What the repository does not claim.** Documents say plainly what was verified and what was not. If a check was only run
  against a stand-in (a local database, a fake client), the text says so.
- **Source code is in English**: identifiers, comments, log messages and test names. Spanish only for domain data.

## Where to look

- The F1 comparison of four ways to produce the same documents: [`docs/comparisons/`](comparisons/README.md).
- Why a step of the bot stopped, and how it was resolved: "Troubleshooting" in `.sdlc-bot/README.md`.
- Finished features, with their specs, gates and review history: the `specs/` folder of `dbianco`.
