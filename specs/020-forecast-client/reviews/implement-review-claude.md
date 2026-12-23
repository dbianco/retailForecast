# Implement review — claude — 2026-12-23

verdict: PASS
round: 2

## Summary
Reviewed the uncommitted F14b work on feature/F13b-F14b-optional-extensions (20 modified files plus the untracked feature files outside specs/): the round 1 warnings are addressed and there is no blocking defect, only the two warnings below; ruff, sqlfluff, pytest with coverage (1372 passed, 63 skipped, 93.86%) and `:pos-adapter:test` with a contract baseline from HEAD pass, while the Docker quickstart and the workspace and cloud steps were not run by this review.

## Findings
- category: correctness
  severity: warn
  detail: `adapters/pos-adapter/src/main/java/com/retailforecast/pos/run/BackfillRunner.java:214-215` (T022, FR-002) returns after `publisher.publish(line)` when a stop arrived during that send, also with the switch off. If the line was the last one of its day, `sentDays.add(day)` at line 219 is now skipped. The F11 code still counted that day (at the next day boundary it added it before checking the stop, and after a month's last line it added it on leaving the loop), so `last_date_completed` in the run summary can now name the previous day although every line of the day was sent. The window is narrow and the value errs low. Skipping only the forecast send (`if (!stopRequested.getAsBoolean()) enrichment.publish(line);`) keeps the shutdown bound and F11's result, since the next iteration's stop check returns anyway.
- category: security
  severity: warn
  detail: The documented local walkthrough (`README.md` "Local walkthrough", `specs/020-forecast-client/quickstart.md` B) overrides only `FORECAST_ENDPOINT_URL`. For someone whose root `.env` holds the F14 token, `FORECAST_ENDPOINT_TOKEN` is still read and sent as `Authorization: Bearer` over plain http to whatever listens on `127.0.0.1:8077` (`JdkHttpTransport.java`, the `endpoint.token() != null` branch; `apps/forecast_demo/demo_sources.py` `invoke`). It stays on the machine and the stand-in neither checks nor logs it, but a stand-in needs no workspace credential: not attaching the token to a loopback URL would avoid it.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
