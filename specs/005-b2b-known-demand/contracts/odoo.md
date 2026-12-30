# Contract: Odoo fields, seed script and extractor (F5)

Extends `specs/002-reliable-odoo-extractor/contracts/cli.md` and `specs/003-detect-odoo-deletes/contracts/cli.md`. Everything not listed here is unchanged, including options, exit codes, log events, state-file rules, snapshot files and approvals.

## Odoo custom fields on `crm.lead` (R4)

Created as manual fields (`ir.model.fields`, `state = 'manual'`) through the JSON-2 API, with no custom module:

| Name | `ttype` | `field_description` | Extra |
|---|---|---|---|
| `x_b2b_category` | `selection` | Product category | selection values (key = label, sequence 1–5): Beverages, Snacks, Dairy, Household, Personal Care |
| `x_contract_start` | `date` | Contract start | |
| `x_contract_end` | `date` | Contract end | help: "Last delivery day. Leave empty for an ongoing contract." |

There is one inherited form view, `ir.ui.view`: name `crm.lead.form.b2b.contract`, `model = crm.lead`, `inherit_id` = the CRM opportunity form (`crm.crm_lead_view_form`), with an arch that adds the three fields in a "B2B contract" group after the expected-revenue area. The exact xpath is fixed during implementation against Odoo 19 and checked in quickstart V-O1.

## `odoo/seed_odoo_crm.py`

| Item | Contract |
|---|---|
| `ensure_b2b_fields(odoo) -> dict[str, int]` | Creates each missing field and the view, and returns the ids. Idempotent: it looks up `ir.model.fields` by `model = crm.lead` and `name` first, and the view by name. A second call creates nothing. If the installed view's arch differs from the current one (ignoring whitespace), the current arch is written to it, so a corrected xpath takes effect on a re-run (repair round 1). |
| `--fields-only` | New flag: runs `ensure_b2b_fields` and exits 0. It does not check for existing opportunities and writes no records. This is the rollout path for a database seeded before F5 (research R7). |
| default run | As today (it stops if opportunities already exist), plus: `ensure_b2b_fields` before opportunities; `x_b2b_category` on every opportunity; `x_contract_start` (and usually `x_contract_end`) on every won opportunity. |
| reproducibility | The existing `rng = np.random.default_rng(SEED)` draws keep their order and count. Contract dates use `rng_contract = np.random.default_rng([SEED, 5])`. |
| constants | `CONTRACT_TERMS_MONTHS = (3, 6, 12, 24)` with `CONTRACT_TERM_P = (0.2, 0.3, 0.35, 0.15)`, `ONGOING_SHARE = 0.15`, `NEXT_MONTH_START_SHARE = 0.5`, `NO_ACTIVE_B2B_STORE = "S07"`, `NO_ACTIVE_B2B_FROM = date(2026, 10, 1)`, `LATE_START = date(2027, 1, 1)` |
| guarantees (asserted, then printed) | ≥ 1 won contract starting inside 2026-12-01 … 2026-12-28; ≥ 1 ended before 2026-11-01; `NO_ACTIVE_B2B_STORE` has no contract active from 2026-10-01 through 2026-12-28; every won contract has `start ≥ close` and `end ≥ start` when an end is set |
| summary line | Adds the contracts active in the horizon and the stores without one. |

## `odoo/odoo_extract.py`

| Item | Contract |
|---|---|
| `MODELS["crm.lead"]` fields | today's list + `"x_b2b_category"`, `"x_contract_start"`, `"x_contract_end"` (appended at the end) |
| `normalize` | unchanged; empty selection or date (`False`) → `null`; dates as `"YYYY-MM-DD"` strings |
| preflight | In `extract_model`, after `fields_get`: if any requested field is missing, raise `MissingOdooFields` (subclass of `Exception`) with the message `crm.lead is missing fields x_...: run "python seed_odoo_crm.py --fields-only" on this database`. This happens before any `search_read`, so no file, no upload and no watermark move. It is logged through F2's existing `model_result` (`status: failed`) and `run_summary` (`result: failed`), exit 1. The preflight applies to every model, but only `crm.lead` has custom fields. |
| `--full` | unchanged meaning. Used once for the backfill (research R7). |
| `--reconcile`, `--approve-snapshot` | unchanged; `read_ids` reads only ids with the domain from `MODELS` |
| new Odoo models | none |

## Output file (`odoo/crm_lead/crm_lead_<stamp>.jsonl`)

Each line gains three keys: `"x_b2b_category"` (string or null), `"x_contract_start"` (string `YYYY-MM-DD` or null) and `"x_contract_end"` (string or null). All other keys are unchanged.
