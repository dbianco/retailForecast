# Implement review — codex — 2026-12-28

verdict: PRELIMINARY (not an official PASS)

## Summary
I reviewed 39 requested F6 working-tree files on nsandrin-clean, including 23 inventory archives, and found two documentation warnings and no blocking defect in the offline repairs.

## Findings
- category: drift
  severity: warn
  detail: T016/T052. The notebook introduction at src/01_generate_data.py:242–245 still says ordinary zero-sales days keep stock on hand. README.md:48 now correctly identifies the 17 unflagged zero-sales tail days with zero stock. Describe this exception in the notebook too and qualify recovery as the first unflagged day after a run unless the intervening stretch is all tail, as tested at tests/test_inventory.py:241–272.
- category: drift
  severity: warn
  detail: T045/T046. README.md:202 says Genie has ten sample questions. The list at genie/genie_space_setup.md:65–76 now contains twelve including the new Palermo stock question. Update the count or omit it when completing T046.

## Checklist
- Tasks completed match tasks.md ticks: PASS (offline criteria only, 42/53)
- Contracts honoured (CLI, events, data): PASS (offline scope)
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS (workspace checks remain manual)

## Round-one verification
- The targeted pytest run with the F1 generator tests and all four F6 test files passed 85 tests in 18.08 seconds. The optimized month filters preserved the existing files and all 23 inventory archives locally. The level-1 contract matches the writer. tests/test_inventory.py:315–320 checks the decompressed CSV before compressed bytes. Ubuntu identity remains unverified.
- The stale complete window now retains 70.0 units and a 10.0000 average with NULL cover and order and a false flag. Duplicate latest inventory loads produce one pair and one alert using the documented ranking. The forecast input still relies on upstream retail key uniqueness. Tests passed for pre-F4, F4 high estimates and F5 B2B exclusion. The type cache separates forecast shapes and stores no fixture rows. I found no F1–F5 regression.
- README.md:48,96 resolves both prior wording issues. I verified the dashboard fixture is an exact byte prefix. T043 and T050 document the pre-F6 working-tree baseline and existing F3 change. The T007–T012 test-first exception is recorded at tasks.md:562.
- T021 is open with separate Phase A measurements at tasks.md:547–551. T051 requires reporting the shortfall, which was done. T032 permits the recorded CLI fallback. The provisional ticks at tasks.md:564 cover local actions only. I found no invented workspace result. DuckDB translations still leave Spark JSON resolution, date arithmetic and decimal rounding for workspace verification.

## Pending work
- T021 remains a stop for official completion. The reported local coverage run took 63.24 seconds against the 60-second step at .github/workflows/ci.yml:65–67. Measure Ubuntu coverage time and gzip identity. Obtain the maintainer decision on headroom, timeout or splitting the suite. No CI failure has been established.
- T023 — Generate inventory before upgrading, verify inventory ingestion and stop if bronze_sales grows, or record non-applicability.
- T024 — Confirm F4 is merged into the base and T023 is recorded.
- T025 — Check Free Edition alert creation and evaluation. Record the outcome in the SQL header and README to finish T040 and T046.
- T037 — Deploy the bundle. Only source inspection is recorded.
- T038 — Test R16 on a pre-F4 table. Stop on resolution failure and retain indirect optional-column access.
- T047 — Check for 480 forecast_missing rows on a fresh schema.
- T048 — Validate and run the three-task job. Verify 480 rows, one stock date, next-day alignment and no stale rows.
- T049 — Check the shipped alert and dashboard, time identification of the ten riskiest pairs and record outcomes. Revisit provisional ticks if gates fail before official review.
