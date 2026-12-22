# Review — specify — 2026-12-22

verdict: PASS

## Summary
The spec covers the F12 entry as changed by the recorded coordinator decisions D1-D5; the warnings are points to settle during planning, and nothing has been run.

## Findings
- category: leakage
  severity: warn
  detail: The spec names frameworks, tools, files and commands, e.g. the Input line "Spark Structured Streaming ingest from Kafka to bronze Delta", FR-010/FR-017/FR-019 (broker, registry, `.env`, serializer, decoder), and D1/D4 and "Names carried from the feature description" (Lakeflow pipeline, PySpark, `databricks pipelines stop`, `make f12-local`, `src/01b_stream_ingest.py`). Not blocking because F12 and the coordinator decisions require them, and the checklist leaves both items unchecked, as in earlier specs.
- category: coverage
  severity: warn
  detail: FR-001 and US2 never name the workspace source. F12 says the ingest reads "from Confluent Cloud SASL"; the spec only says "a reachable source", "Cloud credentials" (FR-017) and authenticated or plaintext by configuration (FR-011). Plan should state Confluent Cloud with SASL for the workspace path.
- category: coverage
  severity: warn
  detail: The `docs/plan.md` rule for Track B smoke tests gives F12 the pass criterion "Delta table contains the record with the expected field names and types, and the checkpoint directory is writable from the job identity". D4's "Kafka part" states no measurable pass criterion and D4/D5 do not say this one is replaced. Plan should give the local criterion, record the job-identity check as NOT RUN, and include the rule in the D5 amendment if it no longer applies.
- category: gaps
  severity: warn
  detail: FR-002 requires "the time the broker received the record", and Assumptions measure lag from it. No `LogAppendTime` setting was found in `docker-compose.kafka.yml` or the adapter, so the record timestamp is by default the producer's create time. Plan must set the topic's timestamp type (and say who does so) or reword FR-002, SC-002 and the lag definition to publish time.
- category: gaps
  severity: warn
  detail: FR-016 requires lag "in a form F13 can read" without defining the form or where each path exposes it. F13 expects consumer offset age from "the Kafka cluster's consumer group API", and Spark streaming and pipeline progress is not committed there by default. Plan must fix the interface and, if it differs, amend F13 along with D5.
- category: gaps
  severity: warn
  detail: The edge cases require undecodable records to be "counted and kept visible for diagnosis" and lost progress or expired events to be "reported", but no FR, acceptance scenario or success criterion covers either. Plan must say where bad records are kept (FR-018 allows writing only `bronze_sales_stream`; dead-letter topics are out of scope) and how data loss is reported on both paths.
- category: gaps
  severity: warn
  detail: "Open for the plan stage" leaves open where `v_sales_batch_vs_stream` is created and granted. FR-015 requires an explicit grant and F7 grants live in `05c`, part of the daily job, while FR-008 requires the job to be "unchanged by the workspace ingest" and to complete when the stream table is absent. F12 also lists the view in `src/pipeline/retail_pipeline.sql`. Plan must resolve this before tasks.
- category: gaps
  severity: warn
  detail: SC-003 accepts the reconciliation on "local ingest output against the valid source rows" with the workspace view NOT RUN, while F12 says "`v_sales_batch_vs_stream` reports zero bad rows". Assumptions call this "the worker's reading of D2; the decisions do not say"; the coordinator should confirm it.

## Checklist
- Coverage of F12 entry: PASS
- Coherence with prior artifacts: n/a
- No implementation detail in spec: FAIL
- No open gaps for next stage: PASS
