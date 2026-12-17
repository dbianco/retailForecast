# F1 SDLC artifact comparison

Four parallel runs against the same input (F1 in `docs/plan.md`) to compare how
different SDLC toolchains and orchestration strategies produce feature docs.

Captured 2026-12-17.

## The four variants

| # | Path | Toolchain | Orchestration | Artifacts produced |
|---|------|-----------|---------------|--------------------|
| 1 | `f1-ai-sdlc-prd.md` | ai-sdlc plugin (`/sdlc:sdlc-generate-prd`) | Manual (user ran the slash command) | PRD only |
| 2 | `f1-speckit-manual/` | spec-kit (`/speckit-specify`) | Manual (user ran the slash command) | `spec.md`, `checklists/` |
| 3 | `f1-orca-step-by-step/` | spec-kit (`/speckit-specify` + `/speckit-plan`) | Orca workers, one slash command per worker, user dispatches each | `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`, `checklists/` |
| 4 | `../../specs/001-ci-pipeline/` (live) | spec-kit (full pipeline) | Orca bot (`.sdlc-bot/coordinator.md`) — one invocation, bot chains workers end-to-end with reviews between each stage | All of variant 3 + `tasks.md` + `reviews/*` |

Variant 4 is the live spec-kit directory (not copied here) because
`.specify/feature.json` and spec-kit's own tooling expect it at
`specs/<nnn>-<slug>/`. The first three are snapshots; the live one keeps
evolving if we re-run the bot or spec-kit against F1.

## Why four

- **1 vs 2**: same input, different toolchain, both manual.
  Compares ai-sdlc's PRD-centric output against spec-kit's spec+checklist.
- **2 vs 3**: same toolchain, same stage, manual vs Orca-dispatched worker.
  Validates that running spec-kit inside an Orca worker produces equivalent
  output to running it interactively.
- **3 vs 4**: same toolchain, same orchestrator (Orca), step-by-step vs
  bot-driven.
  Measures what the automation layer adds: full pipeline, reviews between
  stages, hands-off re-entry.

## What to look at when comparing

- **Coverage** — which requirements, success criteria, edge cases each artifact
  names.
- **Leakage** — does the spec name implementation mechanisms (specific
  secrets, branch-protection rules, CI providers) that belong in the plan?
- **Coherence across stages** — do names and decisions in `spec.md` carry
  through `plan.md`, `data-model.md`, `contracts/`, `tasks.md` without
  drift? (Variant 4's `reviews/plan-review.md` and `reviews/tasks-review.md`
  catch concrete cases, e.g. `promos` vs `promotions` naming mismatch.)
- **Gaps** — undefined thresholds, open questions deferred to
  implementation, missing tasks (branch creation, lint re-run, ordering).
- **PRD shape** — ai-sdlc's single PRD vs spec-kit's spec + plan + research
  + data-model + contracts split.

## Bot reviews (variant 4)

Under `specs/001-ci-pipeline/reviews/`:

- `specify-review.md` — verdict PASS, 4 warn findings
- `plan-review.md` — verdict PASS, 6 warn findings
- `tasks-review.md` — verdict PASS, 7 warn findings

All 17 findings are `severity: warn`. No stage was paused. See
`.sdlc-bot/reviewer.md` for the review contract.

## Reproducing

- Variants 1–3 were produced by hand; see git history for exact timestamps.
- Variant 4 is re-runnable:

  ```bash
  # from retailForecast root, inside an Orca terminal pane
  orca orchestration worker-start \
    --agent claude \
    --worktree path:/Users/daniel/src/retailForecast \
    --spec "@.sdlc-bot/coordinator.md feature=F1"
  ```

  The coordinator aborts if `specs/<nnn>-<slug>` already exists, so delete
  or move the current directory first to re-run.
