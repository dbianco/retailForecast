# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
I reviewed 39 F6 files in the nsandrin-clean working tree, including 23 inventory archives, and reproduced 75 passing offline tests in 9.95 seconds, but the timing gate and stale-window output need resolution.

## Findings
- category: drift
  severity: blocking
  detail: T021 requires a separate Phase A measurement and a stop below about 15 seconds of headroom (tasks.md:171). The combined T021/T051 entry at tasks.md:540 gives only the final suite against baseline. The baseline already left 13.11 seconds and the final coverage run took 69.04 seconds against the 60-second step at .github/workflows/ci.yml:65–67. The report discloses the stop, but the tick lacks Phase A evidence. Resolve the stop with the coordinator and measure the actual Ubuntu coverage step before closing SC-007. No CI failure is established locally.
- category: correctness
  severity: blocking
  detail: T030 imports data-model.md:131, which requires the sum and average whenever all seven dates are present. src/pipeline/retail_pipeline.sql:280,293–294 hides both for a stale run even when it covers every required date. The offset-zero fixture at tests/pipeline/test_stock_cover.py:152–162 supplies 14 days starting on the stock date but omits these assertions. Return 70.0 and 10.0000 for that fixture while keeping forecast_stale, NULL cover and order, and a false flag, or obtain an explicit model amendment.
- category: drift
  severity: warn
  detail: T007–T012 were required to fail before T014 (tasks.md:82). implementation-report.md:87 confirms generator implementation came first. The observed T011 failure before adding the archives establishes the missing-file check alone. Preserve this exception in the completion record.
- category: correctness
  severity: warn
  detail: T030 assumes unique input keys at src/pipeline/retail_pipeline.sql:215–222,270. In the harness, inserting the same latest inventory row twice for one pair with stock 20 and demand 10 per day produced two rows at 2.00 days and order 10 each, inflating the alert count. Generated files satisfy uniqueness, but silver does not enforce it. Add a duplicate-key check or define how to resolve repeated loads before joining.
- category: drift
  severity: warn
  detail: T052 missed two misleading statements. README.md:48 says ordinary zero-sale days retain stock despite the 17 unflagged zero-stock tail days recorded at tasks.md:539. README.md:96 initially says any undefined order makes below_threshold false, contradicting the no_p90_forecast exception later in the paragraph. Describe tail days and restrict the false guarantee to undefined cover.
- category: test-coverage
  severity: warn
  detail: T011 compares compressed bytes at tests/test_inventory.py:303–309. implementation-report.md:91 attributes any future inventory-only mismatch to compression without comparing payloads. The local comparison passed. On Ubuntu retain the byte check and compare decompressed bytes on any failure before attributing it to zlib or replacing reference files.

## Checklist
- Tasks completed match tasks.md ticks: FAIL
- Contracts honoured (CLI, events, data): FAIL
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS

## Pending work
43 of 53 tasks are checked. The ticks for T026–T036, T039, T041–T045 and T050–T053 represent local work performed ahead of the formal gates at tasks.md:193,395–398. T032 permits the recorded CLI fallback. I found no invented workspace result. The pre-F6 dashboard fixture is a byte prefix of the current file. The offline F4, pre-F4 and F5 cases passed, including unchanged results with B2B rows.

- Resolve T021/T051 and the T030 discrepancy above. Verify Ubuntu timing, gzip identity and bundle validation.
- T023 — Run the upgrade check with inventory generated before deployment. Stop if bronze_sales grows, or record non-applicability if no existing workspace is used.
- T024 — Confirm F4 is merged into the base and T023 is recorded.
- T025 — Check Free Edition alert creation and evaluation. Complete T040 and T046 with the actual outcome in the SQL header and README.
- T037 — Deploy the bundle. Only the source inspection is recorded.
- T038 — Verify R16 against a pre-F4 table before relying on downstream work. Stop on resolution failure and keep optional columns indirect.
- T047 — Verify a fresh schema produces 480 forecast_missing rows before forecasting.
- T048 — Validate, deploy and run all three tasks. Check 480 rows, one stock date, next-day forecast alignment and zero stale rows.
- T049 — Record shipped alert creation or unavailability, update the README and time the dashboard check for the ten riskiest pairs.
