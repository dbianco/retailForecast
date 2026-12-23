# Review — plan — 2026-12-23

verdict: PASS

## Summary
The plan covers the F16 entry with stated, reasoned deviations and handles both `enforced` and `open` access modes consistently with the spec and with F7b, with only non-blocking omissions.

## Findings
- category: coverage
  severity: warn
  detail: F16 names `ai_classify` and `ai_summarize`, their test stubs, a smoke test calling both, and cache tables and views in `src/pipeline/crm_pipeline.sql`. The plan replaces these with `ai_query`, one stand-in and `src/09_crm_ai_setup.sql` (plan.md Summary, research R1 and R2). The reasons are stated, but `docs/plan.md` still has the old wording, and the spec says the `ai_query` choice was made by the pipeline coordinator, not by a person.
- category: coverage
  severity: warn
  detail: F16 is a Track B feature, and `docs/plan.md` ("Track B pattern") asks each one to keep "a committed local-runnable demo in the F9 style" (Streamlit app, `curl` recipe or `docker compose` recipe). The plan offers only pytest and DuckDB offline (plan.md Technical Context, quickstart.md section A) and does not say why no demo is provided.
- category: gaps
  severity: warn
  detail: The "Free Edition check" asks to name the fallback or state that a full workspace is needed, and says a failed smoke test makes the fallback "the committed primary". The plan says only "A failed G1 keeps the local implementation and no document claims real AI output" (plan.md "Task order and risks"). Research R5 gives a fallback for a refused model (pick another chat model), but none for `ai_query` or the quota being unavailable. This does not block local work.

## Checklist
- Coverage of F16 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
