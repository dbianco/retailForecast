# Review — plan — 2026-12-24

verdict: ISSUES

## Summary
The plan and its design artifacts cover every F3 scope item and acceptance criterion and settle all four specify-review warnings, but the threshold formula is recomputed against a lakehouse that keeps growing and changing, so a held-back snapshot can be applied later without operator approval, which breaks the US2 safeguard.

## Findings
- category: coherence
  severity: blocking
  detail: data-model §4.2 defines `exceeds(S)` as `count(new_missing(S)) > share × base(m)` with `base(m) = count(R(m))`, which counts the records in the lakehouse now, and `judged(S)` uses each record's current `latest_write`. data-model §4.4 says status "is recomputed on every refresh, and is not stored state". So the outcome for a past snapshot drifts. (a) As daily extracts add opportunities, `base(m)` grows. For example, a snapshot held back at 72/700 (10.3%) falls to 72/725 (9.9%) a few days later, stops exceeding, and becomes `applied`, so it removes records with no approval. (b) Records that a bad snapshot wrongly lacks leave `judged(S)` once they are edited in Odoo, so `new_missing(S)` shrinks the same way. This contradicts FR-015 ("MUST NOT apply it … MUST make the held-back snapshot visible"), FR-016 and US2-5/US2-6 (a held-back snapshot applies only after the operator explicitly approves it). It also contradicts the plan's own claims. Risks says "It can shift only if older record versions arrive late", and research R10 says "The inputs for a deleted record cannot change", but detection dates (§5.2, non-held snapshots only) depend on the held status, so FR-020 stability is at risk too. Fix: compute the threshold inputs only from data fixed at snapshot time. For example, take `base(S)` as the records whose first extracted version is older than `S.started_at − margin`, judge `missing` for the threshold on that frozen set, and use `S_{k−1}`'s frozen set for `new_missing`. Then add a test where `base` grows after a held-back snapshot and the snapshot must stay `held_back`.
- category: coherence
  severity: warn
  detail: The sticky hold (research R7, data-model §4.2 `held(S_k)`) marks a later snapshot as `held_back` even when it does not exceed the threshold itself. A held snapshot can then never become `superseded` without an approval. The spec defines a held-back snapshot as "a complete snapshot that would remove more than the safety threshold … visible to the operator until approved or superseded" (Key Entities). The stricter behaviour is defensible and reasoned in R7, but it changes the spec's definition. Either update the spec's Key Entities and edge case ("Several snapshots for the same model") to describe the sticky hold, or note the deviation explicitly in the plan, so that tasks and tests do not follow the spec wording.
- category: coherence
  severity: warn
  detail: The plan reads the FR-015 phrase "would remove more than the safety threshold" as records newly missing compared with the previous complete snapshot, which may be held back (R7 `new_missing(S_k) = missing(S_k) \ missing(S_{k−1})`). It does not compare with the currently applied decision. The plan explains this choice, but the spec and README (FR-024) wording should say "newly removed compared with the previous snapshot", so that operators read `new_missing_share` correctly.
- category: gaps
  severity: warn
  detail: The plan's Project Structure says the README change "replaces both 'hard deletes are not captured' sentences". `README.md` has only one, at line 91. The other is in the `odoo/odoo_extract.py` docstring, line 33, which the plan already lists separately. Correct the wording so the tasks do not look for a second README sentence.
- category: gaps
  severity: warn
  detail: Research R12 and plan Risks admit that the Lakeflow-only constructs are checked only by `sqlfluff` parsing: `CREATE TEMPORARY VIEW` inside the pipeline, an `EXPECT` on a materialized view, and `read_files` with an explicit `schema` on an empty folder. SC-001 and the R14 empty-folder safety therefore depend on a manual pipeline run (quickstart §4). This is acceptable under the no-live-Databricks constraint, but tasks should include an explicit operator-check task with recorded evidence, not leave it implicit in "after merge readiness".

## Checklist
- Coverage of F3 entry: PASS
- Coherence with prior artifacts: FAIL
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
