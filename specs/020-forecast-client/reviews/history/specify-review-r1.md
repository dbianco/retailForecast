# Review — specify — 2026-12-23

verdict: PASS
round: 1

## Summary
The spec covers every point of the F14b entry and its stated departures from the plan hold against the current code, with a few wording defects to settle in planning.

## Findings
- category: coherence
  severity: warn
  detail: FR-019 says "The adapter and the demo MUST use an identity that can only invoke the endpoint and read what F14 already grants it", but FR-017 has the demo read the feature row "with the walker's own identity", which is not invoke-only (item 2 of the mismatch section explains why the scoring principal sees no rows). Intended reading appears to be: invocation by both uses the scoring principal's token; only the demo's row read uses the walker. FR-019 should say so.
- category: gaps
  severity: warn
  detail: SC-001 says "100% of published lines have exactly one enriched event with the same key". The key is basket_id (FR-010), shared by all lines of a basket, so this cannot hold as written. US1-1 adds store and product, but that pair is not unique per line either: the reader does not de-duplicate rows, and in the default range 3,355 positive-unit rows have 3,316 distinct (store, product, day) keys, so a product can appear twice in one basket. State the criterion as one enriched event per published line (counts per basket_id and product match), not as a join on a unique key.
- category: gaps
  severity: warn
  detail: The exit code and summary treatment of a "no features" refusal for a date inside the window is not stated. US1-3 covers only out-of-window dates (no failure), US1-4 only an unreachable endpoint (exit 1); FR-006 names both refusals and FR-012 counts "by reason". Say whether a no-features refusal fails the run.
- category: coherence
  severity: warn
  detail: FR-015 ties only the stand-in's "refusals" to src/serving_lib.py "so that a change of the contract fails the checks". A change of the request fields (REQUEST_FIELDS) or of the response columns (serving_lib.score) would not be caught by a refusal test, although FR-014 requires the same request and response shape. Extend FR-015 to shape and date window.
- category: leakage
  severity: warn
  detail: Beyond the names the plan entry fixes (Spring Boot, Streamlit, topic, setting, module and schema names), the spec names "dataframe_records" (FR-004), ".env" and ".env.example" (FR-018), "src/serving_lib.py" (FR-015), a "JSON Schema copy" (FR-009) and, in the mismatch section, "settings.gradle" and "docker-compose.kafka.yml" (item 10). Most describe an existing external contract or are code evidence, so planning is not blocked.

## Checklist
- Coverage of F14b entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: PASS
- No open gaps for next stage: PASS
