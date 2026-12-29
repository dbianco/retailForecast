# Review — plan — 2026-12-29

verdict: PASS
round: 2

## Summary
The plan covers the F21 entry and agrees with the spec, the round 1 blocking finding (publish-rate panel with no data during the drills) is resolved by the broker end-offset metric, and three warnings remain for the tasks stage.

## Findings
- category: coverage
  severity: warn
  detail: F21 asks for "a table of what L1, L2 and L3 do in this repo, and an escalation message template" and "a glossary and a list of questions to ask the client" (spec FR-022, FR-005). plan.md only lists the files (`docs/kafka/README.md`, `runbooks/README.md`) and no design artifact says which file holds these four items or how a test checks them. tasks.md should name each one.
- category: gaps
  severity: warn
  detail: contracts/drills.md `broker-restart` starts a consumer, stops the broker and expects that consumer to have "exactly the 60 acknowledged", so it must survive the outage. contracts/commands.md says exit code 1 means "data, delivery or connection failure" and does not say what the consumer does on a broker error or on a commit that fails during the outage (only `RegistryError` and bad records are defined). State that it logs broker errors, keeps polling and retries or tolerates the commit.
- category: gaps
  severity: warn
  detail: research.md R4 and contracts/drills.md define the start state only for a group with lag or one that "never committed". The practice consumer commits per record, so a group that the walker stopped early can have committed offsets on some partitions only; records on the other partitions then show no lag, are read by the drill's consumer (`--from earliest` by default) and change its output, against SC-002. Apply the two rules per partition: lag on a committed partition exits 2, a partition with records and no committed offset is reported or gets one.

## Checklist
- Coverage of F21 entry: PASS
- Coherence with prior artifacts: PASS
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
