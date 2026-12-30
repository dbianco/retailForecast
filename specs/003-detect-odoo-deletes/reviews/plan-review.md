# Review — plan — 2026-12-24

verdict: PASS

## Summary
The revised plan covers every F3 scope item and acceptance criterion, fixes the round-1 blocking drift with a frozen threshold verdict (previous-snapshot counts, `first_write` for the first snapshot, versioned settings, out-of-order exclusion) and sets out regression tests for it. It also records each stricter reading of the spec (I1–I6), so the remaining findings are warnings about guarantees that depend on operator rules.

## Findings
- category: coherence
  severity: warn
  detail: data-model §4.1 and contracts/snapshot-files.md compute `uploaded_at(S)` as `min(source_modified_at)` over rows that were de-duplicated on `(snapshot_id, row_type, id)` across files. Suppose a truncated copy of a snapshot reaches the volume first. It has no `end` row, so it is `incomplete_ignored`. If a full copy with the same `snapshot_id` is uploaded later under another name, the merged group becomes complete and takes the truncated file's early upload time. It then enters the ordered sequence before a snapshot uploaded in between and can become that snapshot's predecessor. That is exactly the insertion R17 says can release a held snapshot. The F-6 control row shows the effect. This contradicts the pipeline-tables guarantee that "late or duplicate snapshot files … never release it". It needs a manual re-upload, which the operator rules forbid, so it is not blocking. Fix: take `uploaded_at` from the earliest file that is complete on its own (judge completeness per `source_file`, then group). Add a test like F-7 where the first copy is truncated.
- category: coherence
  severity: warn
  detail: The pipeline-tables contract states unconditionally that "settings changes never release it". R16 guards this only by an operator rule: "adds a row with an `effective_from` later than its deployment". The planned test checks only that `effective_from` values strictly increase. A new row whose `effective_from` is earlier than an existing held snapshot's `started_at`, but still later than every earlier row, would re-judge that snapshot and could release it with a higher share. Either say in the contract and README that the guarantee holds only when the rule is followed (as snapshot-files.md already does for re-uploads), or have tasks add a check. For example, compare the latest `effective_from` with the newest snapshot `started_at` and fail an expectation when it is earlier.
- category: coherence
  severity: warn
  detail: contracts/pipeline-tables.md, `crm_reconcile_snapshot_status` section: "Columns are listed in data-model §4.3". In data-model.md, §4.3 is "Removal quantities (informational, may change)" and the column list is §4.4. Correct the reference so that tasks build the status view from the right table.
- category: gaps
  severity: warn
  detail: research R17 "Residual risk" and quickstart V6 accept that the out-of-order rule assumes Auto Loader never ingests an earlier-uploaded file in a later refresh than a file uploaded after it. Offline tests cannot cover this. Tasks should make sure V6 explicitly records the result of a refresh run while a second snapshot is uploaded, or should accept the risk in the implementation report, not leave it implicit.

## Checklist
- Coverage of F3 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
