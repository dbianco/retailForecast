# Review — tasks — 2026-12-22

verdict: PASS

## Summary
The task list covers the F11 entry, puts the entitlement smoke test first and assigns tasks to all eight plan-review warnings, with three smaller gaps to settle during implementation.

## Findings
- category: gaps
  severity: warn
  detail: Exit code for startup failures. T019 turns Spring's shutdown hook off and adds a JVM hook that "waits for the runner to finish" and halts with `runnerExitCode`, or `halt(1)` after 28 s. No task says what happens when configuration validation fails before the runner starts (reversed range, missing cloud value): a hook registered early would wait 28 s and exit 1, and no task maps a context startup failure to exit 2 (T008, T028, contracts/adapter-config.md "Exit codes", US3 scenario 2). T017 maps only authentication, authorization and registry errors to 2. T019 should cover this path and test the process exit status.
- category: gaps
  severity: warn
  detail: T035 runs quickstart V12 "on a fresh clone, timed", but "Implementation Strategy" says "Commit only when the owner asks". A clone holds only committed files, so without that commit V12 (including "`gradle-wrapper.jar` present", FR-018) cannot run. No task observes the new `adapter` CI job (T025) running on a pull request either; T027 runs only the baseline script locally.
- category: coverage
  severity: warn
  detail: F11 requires "under 30 minutes" with "first-time Gradle fetch + Docker image pull" dominating (SC-001). T035 asks only for a fresh clone; on the implementer's machine the cached Gradle home and images would understate the first-run time. The task should use an empty `GRADLE_USER_HOME` and images not yet pulled, or record that the caches were warm.

## Checklist
- Coverage of F11 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
