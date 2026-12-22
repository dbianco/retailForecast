# Implement review — claude — 2026-12-22

verdict: PASS

## Summary
Reviewed the uncommitted working tree of `feature/F11-pos-adapter-kafka` (6 modified tracked files plus the untracked adapter, contracts, Gradle, compose and spec files); the code matches the contracts by inspection and I found no blocking issue, only the warnings below (tests were not re-run in this review).

## Findings
- category: test-coverage
  severity: warn
  detail: T017 says "registry 401/403 exit 2", but no test under `adapters/pos-adapter/src/test` references `RestClientException`, `RegistryException` or `RegistryPreflight`. The 401/403 branch in `run/Failures.java` (`exitCode`) and the 404 to `ConfigurationException` mapping in `publish/RegistryPreflight.java` (`check`, T029 "preflight lookup of the registered schema") are untested.

- category: drift
  severity: warn
  detail: `specs/011-pos-adapter-kafka/tasks.md` ticks T032 `[X]` although its own text says "NOT RUN: cloud only; US3 unverified", and T001 is `[X]` with its Confluent Cloud steps not run. Both are annotated and `gates.md` records US3 as UNVERIFIED (T001 by coordinator decision), but anything that reads only the checkboxes will count them as done.

- category: drift
  severity: warn
  detail: An untracked `uv.lock` (3 lines, `requires-python = ">=3.11"`) sits at the repository root. No F11 task or plan entry mentions it and it is not gitignored, so a `git add -A` would commit it with the feature.

- category: correctness
  severity: warn
  detail: `publish/EventPublisher.java` `producerConfig` sets no `http.connect.timeout.ms` or `http.read.timeout.ms` for the value serializer, while `publish/RegistryPreflight.java` sets both to 5000. The first `producer.send` calls the registry on the calling thread, which `max.block.ms` does not bound. If the registry stops answering after preflight, that call waits for the client's default timeout, and a SIGTERM then ends in the 28 s hard halt (exit 1, no run summary).

- category: correctness
  severity: warn
  detail: `tools/PrintEvents.java` `main` accepts only `localhost` and `127.0.0.1` as local, while `AdapterProperties.LOCAL_HOSTS` also accepts `[::1]`. With `KAFKA_BOOTSTRAP_SERVERS=[::1]:9092` the adapter runs in local mode but `printEvents` exits 2.

## Checklist
- Tasks completed match tasks.md ticks: PASS
- Contracts honoured (CLI, events, data): PASS
- No secret leakage in code or logs: PASS
- Blocking tasks have corresponding tests: PASS
