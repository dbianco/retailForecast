# Contract: who creates what

Local: compose creates the topic; the registry defaults to `BACKWARD`; the adapter registers the schema.

Confluent Cloud: an administrator does this once, with their own keys (the adapter never does). The README carries the
exact commands, checked during implementation.

1. Environment with Stream Governance Essentials (the project's one registry, FR-005); Basic cluster.
2. Topic `retail.sales.line.v1`, 6 partitions.
3. Register `contracts/events/retail.sales.line.v1.avsc` under `retail.sales.line.v1-value`; set the subject to `BACKWARD`.
4. Service account `pos-adapter`; ACL: `WRITE` on that topic only; role `DeveloperRead` on that subject only.
5. One Kafka API key and one registry API key owned by the service account, placed in the local `.env`.

A later schema version: merge to `main` (CI checks it), then the administrator registers it.

## State after implementation (2026-12-22)

The commands are in `adapters/pos-adapter/README.md`, written from the Confluent CLI reference and **not run**: T001 ran
on the local stack only, so it gave no finding about `DeveloperRead` on one subject under Essentials or about whether
topic `WRITE` alone allows an idempotent producer. Both stay open, with the fallbacks written in the README.
