# Research: F12 streaming ingest

Checked 2026-12-22 against public documentation and package indexes. Nothing was run in a workspace or against Confluent
Cloud, and no Spark code was run.

## R1. Free Edition limits

- **Found**: one active pipeline per pipeline type; serverless only; outbound internet restricted to a limited set of
  trusted domains ([limitations](https://docs.databricks.com/aws/en/getting-started/free-edition-limitations)).
- **Consequence**: the stop and start steps of D1; reachability of Confluent Cloud becomes T001 (a-network). The list of
  trusted domains was not found on that page.

## R2. Triggers and continuous mode

- **Decision**: continuous Lakeflow pipeline (D1); `processingTime` only locally.
- **Rationale**: serverless notebooks and jobs reject `processingTime`, and that limit does not apply to pipeline modes
  ([serverless limitations](https://docs.databricks.com/aws/en/compute/serverless/limitations)).
- **Note**: Databricks
  [recommends a continuous job](https://docs.databricks.com/aws/en/ldp/configure-pipeline) over the built-in continuous
  mode for production.

## R3. Decoding

- **Decision**: a Python UDF using `confluent-kafka`'s `SchemaRegistryClient`, shared by both paths.
- **Rationale**: the registry-aware `from_avro` is a
  [Databricks feature](https://docs.databricks.com/aws/en/structured-streaming/avro-dataframe), so the local path needs
  another decoder anyway. Sharing one gives identical columns and error handling (FR-002) and lets the integration test
  cover the code the workspace runs. It also meets F12's "via Confluent Schema Registry client".
- **Writer schema, by name**: BACKWARD lets a new version delete a field, which an older fixed reader schema could not
  read. Decoding with the writer's schema and projecting by name handles added and deleted fields.
- **Alternatives**: `from_avro` with `mode=PERMISSIVE` (kept as the fallback; it needs its own tests and a restart to see
  new fields); a fixed reader schema (rejected, above).
- **Dependencies in the pipeline**: declared through the pipeline environment
  ([dependencies](https://docs.databricks.com/aws/en/ldp/developer/external-dependencies)); no JVM libraries are needed.

## R4. Local Spark versions

- **Decision**: `pyspark` 4.3.0, `delta-spark` 4.5.0 (it accepts pyspark 4.1 to 4.3), connector artifacts
  `spark-sql-kafka-0-10_2.13:4.3.0` and `delta-spark_4.3_2.13:4.5.0`, both present on Maven Central.
- **Constraints**: Python 3.11+, Java 17, 21 or 25 ([Spark](https://spark.apache.org/docs/latest/)). The runner checks
  the Java version and says which to set; this machine defaults to 27 and also has 25.0.5.
- **Offline**: the first run downloads the jars; later runs need no network.
- **Kept apart**: `requirements-stream.txt`, so CI does not install Spark.

## R5. Broker time

- **Decision**: `message.timestamp.type=LogAppendTime` on the topic.
- **Rationale**: the adapter's `ProducerRecord` sets no timestamp, so the default is the producer's create time.
  Confluent Cloud's topic settings page lists the property; that it is editable on the Basic cluster was not tried.
- **Alternative**: rewording FR-002 to publish time (rejected: changes the spec for one topic setting).

## R6. Bad records

- **Decision**: keep them in `bronze_sales_stream` with `decode_error` and `raw_value`.
- **Rationale**: FR-018 allows writing one table only and dead-letter topics are out of scope.
- **Alternatives**: a second table (needs another grant); only counting them (loses the diagnosis).

## R7. Lag

- **Decision**: stored next offsets plus broker end offsets.
- **Rationale**: Spark keeps progress in its checkpoint, not in a consumer group, and a pipeline offers no supported
  commit hook. Table-derived figures keep growing while the ingest is stopped, which F13's alert needs.
- **Alternatives**: committing offsets from a listener (local only); pipeline event log backlog metrics (not verified for
  Kafka).

## R8. Where the view lives

- **Decision**: a separate SQL file and on-demand job.
- **Alternatives**: in `retail_pipeline.sql` or `05c` (both fail the daily job when the table does not exist); in the
  stream pipeline (its identity may only write bronze).

## R9. Separate bundle

- **Decision**: `stream/databricks.yml` with `sync.paths` to `../src`.
- **Rationale**: `run_as` a service principal ([run identity](https://docs.databricks.com/aws/en/dev-tools/bundles/run-as))
  and secrets are prerequisites that a Track A user does not have.
- **Alternatives**: a resource in `databricks.yml` (breaks the normal deploy without them); a bundle target (would deploy
  the daily resources a second time).

## R10. Business day in SQL

- **Decision**: `date_from_unix_date(CAST(floor(unix_millis(event_ts) / 86400000) AS INT))`.
- **Rationale**: `CAST(event_ts AS DATE)` depends on the session time zone; F11 defines the day in UTC.
