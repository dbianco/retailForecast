# Specification Quality Checklist: B2B contracts as known future demand in the forecast

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-12-28
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- Validation run 1 (2026-12-28): all items pass.
- Named artifacts (`b2b_known_units`, `gold_demand_forecast`, `forecast_lib.py`, Odoo tags/fields, README, Genie document) appear because the feature description and `docs/plan.md` name them as scope or acceptance targets, as in specs 002–004. The spec does not pick the Odoo representation (tag, product line or custom field); FR-007 requires the plan to decide and record it.
- "Current State" is observed context from the local code, not requirements.
- No [NEEDS CLARIFICATION] markers: four material choices were resolved with documented defaults and listed at the end of Assumptions for `/speckit-clarify` to confirm: (1) B2B units added as known demand next to the retail model, not as a model input (FR-011), because historical retail sales contain no B2B deliveries; (2) separate B2B rows per store, category and day rather than per-product allocation (FR-012); (3) category price = all-store average net price over the last 28 days, list-price fallback (FR-002); (4) contracts without an end date treated as ongoing, with seed terms ensuring stores without active contracts (FR-008).
- Tension with `docs/plan.md`: the plan says units start "on the close date" and also asks for a contract start date. The spec uses the start date, defaults to the close date when missing, and never starts before the close date (FR-003).
- Constitution (`.specify/memory/constitution.md`) is an unfilled template and was not applied as policy.
- Items marked incomplete require spec updates before `/speckit-clarify` or `/speckit-plan`.
