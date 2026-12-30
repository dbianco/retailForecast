# Offline implement review — claude — 2026-12-28 (round 2)

verdict: PRELIMINARY (not an official PASS)

## Summary
This is round 2 on `nsandrin-clean` (HEAD `00f619b` plus uncommitted F2–F6 work), after repair round 1. I reviewed the F8 offline changes: the F8 parts of README.md, tasks.md, contracts/operator-checklist.md, quickstart.md, implementation-report.md and all of `operator/`. Every round-1 finding (claude 1 blocking and 8 warn, codex 6 blocking and 5 warn) is fixed or justifiably left open. I reproduced every offline number in the report. No definition file, export or live/CI result exists or is claimed. I found no blocking issue. Four small warn items remain, two of them in the G1 option texts.

## Offline checks run (interpreter `../work/f3-dev/Scripts/python.exe`, nothing in the repository changed)
- `pytest -q specs/007-dashboard-as-code/operator/selftest`: **92 passed**.
- `pytest -q specs/007-dashboard-as-code/operator/test_dashboard_definition.py`, current tree: **13 failed**, none skipped.
- Temp copy of the working tree outside Git, with only `src/03_dashboard_queries.sql` replaced by `git show HEAD:`:
  - staged module: **12 failed, 1 passed** (the splitter self-test passes);
  - `pytest tests/pipeline/test_stock_cover_alert.py tests/test_notebook_b2b.py`: **6 failed, 24 passed**, exactly the six tests named in `operator/README.md:43-44`.
- `dashboard_tool.py split src/03_dashboard_queries.sql`: eleven names, the last is `stock_cover_watchlist`.
- With the C-D3 normaliser, datasets 1–4 and 7–10 are identical between HEAD and the working tree, and datasets 5 and 6 differ. This matches the `operator/README.md:29` row.
- `apply-bundle` on the working-tree `databricks.yml` and on the HEAD `databricks.yml` (option A baseline): in both cases the diff has only the two insertions (variables after `bundle:`, dashboards at the end of `resources:`), and C-B2, C-B3 and C-B4 return no problems on the merged text.
- Validator probes:
  - `other . demo . sales`, `` `a-b`.`c`.`d` `` and `a.b\n.c` are caught as three-part names; `a.b.c(x)` is not.
  - `HTTPS://`, upper-case 16-hex, `/users/` and `DAPI…` are caught by C-D7, and the messages give the rule and a line number only.
  - A widget `datasetName` equal to a displayName fails C-D6.
  - CRLF bytes fail C-D8, and LF canonical bytes pass.
- No `src/dashboards/` directory and no `*.lvdash.json` anywhere in the working tree. `git status` shows `databricks.yml` and `src/03_dashboard_queries.sql` modified only by the F4–F6 edits. There is no `.gitattributes` yet; it is staged for landing.

## Round-1 findings: status
- claude B1 / codex B6 (option A cost): **fixed.** All six F5/F6 tests and the fixture's F4/F5 datasets 5/6 are named in `operator/README.md:41-48`, `implementation-report.md:92-95` and `operator/readme-landing-edits.md:9`. I reproduced the result.
- claude W1 / codex B2 (C-D8 bytes): **fixed.** `load_definition` decodes the bytes without newline translation (`operator/test_dashboard_definition.py:104`), and `check_cd8` compares bytes (`:300-308`). `.gitattributes eol=lf` is staged (`readme-landing-edits.md:55-61`). `dashboard_tool.py normalise` writes `newline="\n"` (`dashboard_tool.py:59`).
- claude W2 (stale tool names): **fixed** (`test_dashboard_definition.py:10,303`).
- claude W3 (T006/T011): **left open, justified.** They are still unticked because the splitter self-test fails on eleven datasets until G1.
- claude W4 / codex B4 second part (C-D7, C-B3 narrow): **fixed** (`:75-87`, the C-D7 rules use IGNORECASE and `_HEX16` covers both cases and the JSON).
- claude W5, W6 / codex B5 (ordering, checklist E2): **fixed.**
  - G1 now comes before B.
  - L1–L4 now come before E4.
  - E3 runs without `--bundle`.
  - E5 compares with the scratch first normalised export.
  - E6 includes untracked files.
  - The checklist E2 row uses the tool (`contracts/operator-checklist.md:31-36`, `operator/README.md:69-98`).
- claude W7 (tick path): **fixed as a note** (tasks.md Execution notes, "Staging instead of `tests/`").
- claude W8 (option B test constants): **fixed** (`operator/README.md:59-60`).
- claude W9 (README `json.tool` without files): **fixed** (README.md:206).
- codex B1 (C-D6 references): **fixed** (`test_dashboard_definition.py:263-288`). It resolves only unique internal names and counts only resolved references.
- codex B3 (C-D4 guard): **fixed** (`:69-75`, and `_all_query_texts` covers `query` as well).
- codex B4 (diagnostics echo values): **fixed.** Labels use positions and contract names only (`:168-171`), and C-B3 gives line numbers (`:406-408`).
- codex W1 (C-D3 fallback `query`): **fixed** (`:147-152`).
- codex W2 (T026 drift positive step): **fixed** (`operator/README.md:95`).
- codex W3 (nine objects): **fixed** (checklist B1, `verify_prerequisites.sql`).
- codex W4 (LIMIT 3 before `;`): **fixed** (`operator/README.md:113`, checklist U1).
- codex W5 (self-test after L2): **fixed.** It uses the synthetic pre-insertion bundle, plus a read-only test on the repository bundle.

Regressions from the repair: none that affect the contracts.
- The wider three-part rule now also flags struct-field access such as `s.col.field`. No dataset in the HEAD or working-tree SQL uses it (self-test `test_repository_sql_has_no_three_part_name_after_removing_the_fixed_location`).
- A block comment inside a dotted name (`a./*x*/b.c`) is not caught. That is not realistic in an export, so it is not a finding.
- The residual 16-hex false-positive risk is stated, with an escalation path (`operator/README.md:133`, `implementation-report.md:154`).

## Findings
- category: correctness
  severity: warn
  detail: Option B text does not cover a C-D4 trap. `split_sql` assigns every line after `-- Dataset 10:` to dataset 10 until the next header, so in the working-tree SQL the F6 "Stock page" banner (`src/03_dashboard_queries.sql:202-204`, "Requires silver_inventory and gold_stock_cover …") becomes part of `b2b_lost_reasons`. This does not matter for C-D3, which strips comments. But C-D4 searches the raw query text, comments included, for `FORBIDDEN_PLANNED` (`operator/test_dashboard_definition.py:244-248`). Under option B that list keeps `silver_inventory` (`operator/README.md:56,59`). If the operator pastes the whole dataset 10 block, banner included, C-D4 fails on a comment, even though `silver_inventory` now exists in the F6 pipeline (`src/pipeline/retail_pipeline.sql:59`). Under option B, B2 should say to paste each query only up to its terminating `;`. The option B list could also note that `silver_inventory` is no longer "planned only" in the working tree. Option A is not affected, because the HEAD file has no banner.
- category: drift
  severity: warn
  detail: Option A does not say how F8's own README edits reach the landing tree. Under A, F8 lands "from a tree without … the F4–F6 README text" (`operator/README.md:45`, `implementation-report.md:95`). But F8's own README edits exist only in the working-tree README, mixed with the F4–F6 edits: the "Changing the dashboard (edit loop)" paragraph (T027/T028, README.md:202-213) and the "Tested so far" sentence (T038, README.md:310). They are not in `readme-landing-edits.md`, and its line 5 assumes the edit-loop paragraph is already present. Under A, the run sheet (L4) or `readme-landing-edits.md` should say that these F8 paragraphs are carried into the A-tree README, and that the "Open point" paragraph is replaced by the decision.
- category: drift
  severity: warn
  detail: U6 differs between the run sheet and the checklist. The checklist says "then E2 and E3, then `git diff`" (`contracts/operator-checklist.md` U6). The run sheet says only "normalise (E2), `git diff`" (`operator/README.md:118`). E3 (`dashboard_tool.py check`) is what catches qualifiers, warehouse ids or user paths that a `generate --force` pull can bring back. Align the run sheet with the checklist.
- category: drift
  severity: warn
  detail: Some tasks.md Execution notes are out of date after repair round 1. The repair note was appended, but these earlier bullets were not marked as superseded:
  - "Validators proven on synthetic fixtures (`operator/selftest`, 47 passed)" — now 92.
  - T042 says quickstart "now points Windows operators to `dashboard_tool.py normalise`" — it now applies on every platform.
  - T039 "final" predates the repair run.

  `implementation-report.md` marks the updated figures inline ("92 after repair round 1"), so this is cosmetic. A short "(superseded by repair round 1)" on those bullets would keep the record unambiguous.

## What I checked and found sound
- **No invented artifacts.** Nothing was invented:
  - Every self-test fixture is built in `tmp_path` and labelled SYNTHETIC (`selftest/...py:1-24,80-88`).
  - The checklist results table and the G1 table are all `pending`, each with a reason.
  - README "Tested so far" (README.md:310) and the report claim no export, deploy or CI result.
  - T031 is ticked on a read-only inspection of `ci.yml`, not on a CI run.
  - T038 and T040 are ticked with honest wording that departs from the task text where the task presumed a landed file, and the departure is disclosed.
- **Validators against the contracts.**
  - C-D1–C-D8 and C-B1–C-B4 are enforced as written.
  - C-D2 checks the count, the missing names and duplicates.
  - C-D3 uses the four normalisation steps on both sides and accepts only `queryLines` arrays of strings.
  - C-D6 checks the page count and resolved usage. Page grouping stays with operator step V1, as the contract says.
  - C-D8 compares bytes.
  - C-B4 compares the variable defaults with the pipeline literals and with the `demand_forecast` `base_parameters`.
  - `load_definition` fails and never skips.
  - `dashboard_tool.py` reuses the module's rules, so the tool and the tests cannot drift apart.
- **`apply-bundle` and C-B5.** `apply-bundle` only inserts lines and refuses a second application. It keeps the original line endings, and C-B5 holds against either baseline.
- **Operator instructions.**
  - They are ordered so that each step needs only the steps above it: G1 → B → E1–E3 → L1–L4 → E4–E6 → L5 → D → U → V.
  - B4 warns about global-filter pages.
  - D3 stops on a CLI rejection.
  - D5 is the location probe.
  - V4/V5 cannot be recorded as passed when credentials are missing.
  - No secrets or environment values appear in any F8 file. Placeholders are `<draft path>`, `<id>`, `<tmp>`, and `verify_prerequisites.sql` is read-only.
- **Conflict analysis.** It is accurate, and both landing options are stated with their real costs. The coordinator decides under G1; the kit does not.

## Checklist
- Tasks completed match tasks.md ticks: PASS (20/42; the staged-copy ticks for T004–T005/T007–T010 are disclosed)
- Contracts honoured (CLI, events, data): PASS (staged validators enforce C-D1–C-D8 and C-B1–C-B4; workspace parts pending)
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS (staged module plus 92 synthetic self-tests; real-file run pending)

## Pending work
- **G1 decision (coordinator).** Choose A or B, including what happens to the F5/F6 tests, the F6 fixture `tests/pipeline/fixtures/dashboard_queries_pre_f6.sql`, the F6 `refresh_stock_cover` jobs task and the README. Approve the F6 fixture comment-line change that T014/T015 need.
  - Under A: produce the landing tree without the F4–F6 changes, and carry F8's own README paragraphs into it.
  - Under B: re-plan, then change the spec, data-model, C-D2/C-D4/C-D6, C-B5 baseline, the checklist, the staged test constants, the self-test, `verify_prerequisites.sql` and the landing README text before B1.
- **Stage B (B1–B4)**, build workspace: data, CRM files, pipeline, metric view and forecast in the decided shape; on-page filters.
- **Stage E**:
  - E1 `bundle generate dashboard` (the genuine export; T019–T020);
  - E2 normalise with `--strip-location-keys`, keeping the first normalised export;
  - E3 `check`;
  - E4 13 passed, the deliberate breaks, the C-D3 drift demonstration and the full suite (T021, T026);
  - E5 a second export compared byte for byte;
  - E6 review of the change set.
- **Landing L1–L5**:
  - SQL file in the decided state, with the dataset 1/9 rewordings (T014/T015);
  - `apply-bundle` (T012/T013);
  - copy the test module to `tests/` (closes T006/T011);
  - README landing edits and `.gitattributes` (T016–T018);
  - commit and PR (T022, T030).
- **Stage D (D1–D8; T023/T024)**: clean-workspace validate (first proof that CLI 1.32.0 accepts `dataset_catalog`/`dataset_schema` and that the warehouse lookup resolves), deploy before any table exists, location probe, pipeline, metric view, forecast-missing check, forecast.
- **Stage U (U1–U6; T029)**: the LIMIT 3 round trip and the remote-edit guard.
- **Stage V (V1–V6; T025, T032, T033, T037)**: rendering per page, B2B evidence, location, and the README walk-through. CI V4/V5 need `DATABRICKS_HOST`/`DATABRICKS_TOKEN` secrets and a "Serverless Starter Warehouse" in the CI workspace.
- **Offline polish (final repair round, optional)**: the four warn items above.
