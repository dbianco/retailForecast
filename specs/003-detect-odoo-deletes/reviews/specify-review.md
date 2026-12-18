# Review — specify — 2026-12-18

verdict: PASS

## Summary
The spec covers every point of the F3 entry (reconciliation, drop from opportunity and customer data, audit table with detection date, archived kept, weekly cadence, 700/150 in under 30 s, docs) with only minor, non-blocking vocabulary leakage and a few ambiguities the plan must settle.

## Findings
- category: leakage
  severity: warn
  detail: FR-011 and the User Story 4 text use "watermark behavior" and "incremental extract", and the Assumptions say "Reconciliation runs outside the data platform, like the existing extract, and pushes its snapshot files in". These describe the design (watermark mechanism, where the job runs, file-based hand-off) instead of user-visible behavior. No languages, frameworks, tools or APIs are named, and `--reconcile`, `bronze_odoo_ids` and `deleted_crm_records` were correctly left out. Consider rewording to "the daily extract is unchanged" and moving the placement and file hand-off to the plan.
- category: gaps
  severity: warn
  detail: The Edge Cases section says a record restored after being detected as deleted means "the audit data reflects that it is no longer deleted". FR-010 only requires that it return to reporting data, and FR-007 says the audit table keeps the first detection date and has no duplicates. The spec does not say whether a restored record's audit entry is removed, flagged or kept as history. The plan must pick one and keep FR-007 and SC-004 ("exactly one audit entry") consistent with it.
- category: gaps
  severity: warn
  detail: The edge case "A record is created after the snapshot but before the next refresh: it must not be treated as deleted" has no matching functional requirement. FR-005 excludes any identifier "missing from the latest snapshot", which would hide such a record until the next weekly snapshot. The spec should state the intended rule, for example that only records known before the snapshot time can be classed as deleted. Otherwise the plan has to infer it.
- category: gaps
  severity: warn
  detail: FR-004 and FR-003 use "latest complete snapshot" and "cannot complete" without saying what makes a snapshot complete. The zero-records edge case ("distinguishable from a failed run") is also left without a requirement. The plan needs a concrete completeness signal to satisfy SC-005.

## Checklist
- Coverage of F3 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
