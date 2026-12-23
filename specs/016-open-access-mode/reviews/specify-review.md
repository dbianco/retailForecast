# Review — specify — 2026-12-23

verdict: PASS

## Summary
The spec covers every point of the F7b entry and has no blocking gaps; it names some platform constructs (row filter clauses, grants, task names) that are warn-level leakage.

## Findings
- category: leakage
  severity: warn
  detail: FR-006 names "pipeline SQL" and the `WITH ROW FILTER` and `MASK` clauses, FR-007 and the Key Entities name `SELECT` grants to `account users`, and the stories name tasks (`access_functions`, `apply_access`) and the bundle. The checklist note defends these as existing contracts, which is reasonable for this change. Still, FR-006 could say "table definitions and access rules stay identical in both modes" without naming the SQL clauses.
- category: gaps
  severity: warn
  detail: Open Questions lists three items (F14 deploy-identity check, F9 `retail-hq` rule, gate G7). They are the same questions the F7b entry defers "to the plan", so they do not block planning. FR-012 requires the plan to define the behaviour, and the edge case "deploying identity is not in `retail-hq`" only points to Open Questions. The plan must close them first.
- category: gaps
  severity: warn
  detail: FR-008 says to "run every completeness check that does not depend on groups, and skip those that do" without saying which checks are which. The plan must classify them from `05c`. The F7b entry has the same wording.
- category: coherence
  severity: warn
  detail: The edge case "A value other than `enforced` or `open`... the deploy or the task fails" is looser than FR-002 ("MUST stop the run"). Pick one point of failure so the behaviour can be tested. Also, the Key Entities line "seven groups plus nothing in `enforced` mode" is unclear; say that enforced grants only to the seven groups.

## Checklist
- Coverage of F7b entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
