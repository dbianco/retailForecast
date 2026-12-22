# Review — plan — 2026-12-22

verdict: PASS

## Summary
The plan and its companion artifacts cover the F11 scope and the spec, resolve the five specify-review warnings and have no open clarification markers; the warnings below should be settled in tasks.md.

## Findings
- category: coherence
  severity: warn
  detail: Shutdown exit code. contracts/adapter-config.md says "0 done (also after SIGTERM with everything acknowledged)", but a JVM stopped by SIGTERM normally exits 143 after its shutdown hooks, and calling `System.exit` inside a hook deadlocks. Neither plan.md nor research.md R8 names a mechanism. tasks.md needs one (for example explicit signal handling or `Runtime.halt` after the drain) with a check in V9, or the contract should accept 143.
- category: coherence
  severity: warn
  detail: Shutdown bound. plan.md "shutdown within 30 s" and research.md R8 "`flush` and `close` within 30 s" conflict with R8 "`delivery.timeout.ms` 60 s". `KafkaProducer.flush()` takes no timeout and can block up to the delivery timeout, so FR-014 "within a bounded time" holds only if the drain uses `close(Duration)` or the delivery timeout is below 30 s.
- category: coherence
  severity: warn
  detail: FR-010 (and F11) require order "using `(store_id, product_id, sale_date)` as the ordering key", while research.md R6 publishes in "date, store, basket, product" order. It is deterministic, but it is not the stated key order (product comes after basket). The plan should state this reading or the deviation.
- category: coherence
  severity: warn
  detail: US1 scenario 2 expects the README's console consumer command to show events "in readable form", but research.md R3 shows `kafka-avro-console-consumer` prints `unit_price` and `discount_pct` as escaped bytes. `PrintEvents` (plan.md Complexity Tracking) covers readability, and works on the local stack only; the F11 acceptance line about `kafka-console-consumer` is met only with the registry-aware variant.
- category: coherence
  severity: warn
  detail: F11 T001 says to publish "via the client the adapter will use"; plan.md T001 step 2 uses `kafka-avro-console-producer` with "No repository code". It shares the serializer library but is not the adapter's Java producer and configuration (images 7.9.9, adapter kafka-clients 3.9.2), so the gate does not prove the adapter's own cloud connection; quickstart V7 is the first check that does.
- category: coverage
  severity: warn
  detail: F11 and FR-005 say Confluent Cloud "free tier" with "first eCKU free"; plan.md "Free Edition check" finds a payment method is required, the trial ends after 30 days and the eCKU claim is unconfirmed. The finding is recorded with a fallback, but spec.md and docs/plan.md still say free tier; tasks.md should include correcting the docs (README accounts note) and telling the coordinator.
- category: gaps
  severity: warn
  detail: research.md R10 says `DeveloperRead` on one subject under Essentials is "not confirmed", and plan.md T001 step 6 records it outside the pass rule, but no fallback is given if it is unavailable. FR-016 ("limited to this contract") and cloud-provisioning.md step 4 depend on it.
- category: gaps
  severity: warn
  detail: research.md R4 says "a new file passes" when the base copy is absent. plan.md and R4 do not say that a failed baseline extraction (unresolvable base SHA, wrong path) or an unset `CONTRACT_BASELINE_DIR` in CI fails the job, so the compatibility check (FR-004, US2 scenario 3) could pass without comparing anything. The task should make those cases fail in CI.

## Checklist
- Coverage of F11 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
