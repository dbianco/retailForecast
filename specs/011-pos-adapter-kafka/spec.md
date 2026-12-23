# Feature Specification: Canonical Sales Event Contract and Point-of-Sale Adapter

**Feature Branch**: `feature/F11-pos-adapter-kafka`

**Created**: 2026-12-22

**Status**: Completed (2026-12-22), workspace gates pending

**Input**: User description: "F11. Canonical event SPI + Spring Boot POS adapter publishing to Kafka" (full text: `docs/plan.md`, section F11).

## User Scenarios & Testing *(mandatory)*

The user is an onboarding engineer learning the client's architecture: one adapter service per external system, publishing canonical events on Kafka topics.

### User Story 1 - See sales events flow on the local broker (Priority: P1)

The engineer follows the adapter's README with only Docker and a JDK installed, starts the local broker and schema registry, runs one command and reads the sales line events on the topic.

**Why this priority**: It is the pattern the feature teaches, needs no account, and is what F12 and F13 build on.

**Independent Test**: On a fresh clone, start `docker-compose.kafka.yml`, run `./gradlew :pos-adapter:bootRun` and read `retail.sales.line.v1` with the console consumer in the README.

**Acceptance Scenarios**:

1. **Given** the local broker is up and no credentials file exists, **When** the engineer runs the adapter, **Then** events for the configured date range are published and the run ends reporting how many events were published and how many source rows were skipped.
2. **Given** published events, **When** the engineer runs the README's console consumer command, **Then** each event is shown in readable form with all its fields.
3. **Given** a completed run for a date range, **When** the events are totalled per store, product and day, **Then** the units equal the source daily units for every valid row.
4. **Given** the same source data, seed and date range, **When** the backfill is run again, **Then** it produces the same events, with the same identifiers and values, in the same order.

---

### User Story 2 - The event contract protects its consumers (Priority: P2)

The engineer changes the event schema and learns, before the change is merged or registered, whether existing consumers would break.

**Why this priority**: The canonical contract is what makes this an integration interface and not just a data dump.

**Independent Test**: Apply one breaking and one backward-compatible change and check both against the registry (manual recipe) and in CI.

**Acceptance Scenarios**:

1. **Given** the registered contract, **When** a breaking change is submitted to the registry, **Then** it is rejected with a compatibility error.
2. **Given** the registered contract, **When** a backward-compatible change is submitted, **Then** it is accepted as a new version.
3. **Given** a pull request with a breaking contract change, **When** CI runs, **Then** it fails, without needing a broker, a registry or credentials.
4. **Given** the canonical schema and its JSON Schema copy disagree, **When** CI runs, **Then** it fails.

---

### User Story 3 - Publish to Confluent Cloud (Priority: P3)

An engineer with a Confluent Cloud account (a payment method is required; the trial ends after 30 days) puts its connection details in a local credentials file and runs the same command; the events land in the project's cloud topic.

**Why this priority**: It is the primary destination and F12's source in the workspace, but the pattern can be learned without it.

**Independent Test**: With a credentials file for a scratch cluster, run a short backfill and read the events from the cloud topic.

**Acceptance Scenarios**:

1. **Given** valid cloud credentials, **When** the adapter runs, **Then** events are published over an encrypted, authenticated connection.
2. **Given** wrong or missing cloud credentials, **When** the adapter runs, **Then** it stops with a non-zero exit code and a message naming the problem, without printing any secret.

---

### Edge Cases

- Source rows without a store (167) or with negative units (168) are injected on purpose: they are not published, and are counted and logged.
- Rows with zero units (4,888) produce no event and are not errors.
- The requested date range is empty, reversed or outside the data: the run fails with a clear message, or reports zero events when the range is valid but holds no rows.
- The broker or registry is unreachable: the run retries for a bounded time, then exits non-zero.
- The stop signal arrives mid-run: the adapter stops reading, delivers what it already accepted, logs the progress reached and exits.
- A replay publishes the same events again: identifiers let a consumer recognise duplicates.
- A rate limit is set: publishing does not exceed it.

## Requirements *(mandatory)*

### Functional Requirements

**Contract**

- **FR-001**: The repository MUST hold one canonical definition of the sales line event, `contracts/events/retail.sales.line.v1.avsc`.
- **FR-002**: A JSON Schema copy for non-Java consumers MUST be kept next to it, and CI MUST fail when the two disagree.
- **FR-003**: One event MUST represent one basket line with `store_id`, `product_id`, `basket_id`, `qty`, `unit_price`, `discount_pct` and `event_ts`. `unit_price` is the source list price and `discount_pct` the source discount (0 when none), so a line's net revenue is `qty × unit_price × (1 − discount_pct)`.
- **FR-004**: The contract's compatibility policy MUST be `BACKWARD`, enforced by the schema registry and checked in CI.
- **FR-005**: The project MUST own a single schema registry for the shared contract (Confluent Cloud (a payment method is required; the trial ends after 30 days; charges are possible)); the local stack's registry is for development only.

**Publishing**

- **FR-006**: The adapter MUST derive events from the committed `data/sales/*.csv` and MUST NOT generate sales data of its own.
- **FR-007**: The adapter MUST offer a backfill mode that replays a configurable date range as fast as the broker accepts, or up to the configured rate.
- **FR-008**: The adapter MUST split each valid daily row into synthetic basket lines whose quantities add up to the row's units.
- **FR-009**: A basket MUST belong to one store and one business day, hold at most one line per product, and have an identifier unique across the data set.
- **FR-010**: Basket grouping and order MUST be deterministic for the same source data and seed, using `(store_id, product_id, sale_date)` as the ordering key.
- **FR-011**: `basket_id` MUST be the partition key, and `event_ts` MUST fall within the row's business day.

**Operation and security**

- **FR-012**: Configuration MUST come from the environment, including `ADAPTER_SEED`, `ADAPTER_RATE_EVENTS_PER_SEC`, `KAFKA_BOOTSTRAP_SERVERS` and `KAFKA_TOPIC_SALES` (default `retail.sales.line.v1`).
- **FR-013**: Logs MUST be structured JSON and MUST NOT contain secrets.
- **FR-014**: On SIGTERM the adapter MUST shut down cleanly without losing events the broker had not yet acknowledged, within a bounded time.
- **FR-015**: Cloud credentials MUST live only in a local `.env` file that version control ignores; a committed `.env.example` MUST list the names only.
- **FR-016**: The adapter's cloud principal MUST be able to write to its topic and MUST NOT be able to read, delete or administer. Any registry permission it needs is limited to this contract.

**Delivery**

- **FR-017**: `docker-compose.kafka.yml` MUST provide a single-node local broker and schema registry, used when no cloud settings are given.
- **FR-018**: A fresh clone MUST build and run with only Docker and a JDK installed.
- **FR-019**: `adapters/pos-adapter/README.md` MUST give the setup, run and consume steps and a manual recipe for the accepted and rejected schema changes; the root `README.md` MUST point to it under "Running the stack locally".
- **FR-020**: CI MUST run only the adapter's JVM unit tests; broker and registry integration is verified by the manual recipe.
- **FR-021**: The feature MUST NOT change existing Databricks code.

### Key Entities

- **Sales line event**: one product sold in one basket: store, product, basket, quantity, list unit price, discount, time.
- **Basket**: a synthetic group of lines from one store on one business day; its identifier is the partition key.
- **Daily sales row**: the source record per store, product and day: units, unit price, discount, net revenue.
- **Event contract**: the versioned schema of the event, with its compatibility policy.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A new engineer with only Docker and a JDK sees events flowing in under 30 minutes following the README; later runs take under 2 minutes to the first event.
- **SC-002**: For any replayed range, units totalled per store, product and day match the valid source rows with zero differences.
- **SC-003**: Two runs with the same inputs produce identical event content and order.
- **SC-004**: A breaking contract change is rejected, and a compatible one accepted, in both CI and the registry recipe.
- **SC-005**: No credential appears in the repository or in any log line.

## Assumptions

- Price fields (option A, confirmed by the coordinator on 2026-12-22): `discount_pct` is added to the fields listed in F11, because list price alone would overstate revenue on discounted rows. Rejected: a net `unit_price` (rounding would break the source price), and list price only (revenue could not be reconciled). The source rounds `net_revenue` once per daily row, so reconciliation is exact only when rounding after summing the lines. Even then, exact decimal arithmetic differs by one cent from the source on some rows (593 to 1,118 of 335,520, depending on the rounding rule), so F12 should allow one cent per row.
- Out of scope: the live tick mode, other adapters, consuming the events in Databricks (F12), metrics and alerts (F13), and deployment to AKS. The "later see the events land in Databricks" part of the user story is delivered by F12.
- "Reproducible bytes" means identical event content and order in any language. The registry assigns schema ids, so the encoded message header can differ between registries.
- `ADAPTER_SEED` only drives basket grouping; the sales figures come from the committed files, whose seed stays in Python.
- `event_ts` is synthetic (the source has only a date) and expressed in UTC.
- With no date range given, a small recent range is replayed so that a first run finishes quickly; the full history (335,520 rows, about 6.3 million units) is opt-in because it can incur Confluent Cloud charges.
- A plain `kafka-console-consumer` shows Avro messages as encoded bytes, so the README uses the registry-aware console consumer to print them.
- The F11 security note mentions Testcontainers in CI; the scope section excludes broker tests from CI, and the scope section is followed.
- Dependency: F1 (CI). Per `docs/plan.md`, the first task of `tasks.md` is the Confluent Cloud smoke test (10 records published and consumed in order, one breaking schema version rejected), recorded in `gates.md`; if it fails, the local stack becomes the primary path.
- Repository facts for planning: `.gitignore` excludes `*.jar`, which would drop the Gradle wrapper needed by FR-018, and does not ignore a root `.env`, which FR-015 requires.
