package com.retailforecast.pos.run;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

import com.retailforecast.pos.AdapterProperties;
import com.retailforecast.pos.TestSettings;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.MockProducer;
import org.apache.kafka.common.errors.SaslAuthenticationException;
import org.apache.kafka.common.errors.TimeoutException;
import org.apache.kafka.common.errors.TopicAuthorizationException;
import org.apache.kafka.common.serialization.Serializer;
import org.apache.kafka.common.serialization.StringSerializer;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class BackfillRunnerTest {

    private static final String HEADER = "sale_date,store_id,product_id,units_sold,unit_price,discount_pct,net_revenue\n";
    private static final Serializer<GenericRecord> VALUES = (topic, record) -> new byte[0];

    @TempDir
    Path dir;

    private final AtomicBoolean stop = new AtomicBoolean();
    private final AtomicLong nanos = new AtomicLong();
    private Runnable onSleep = () -> { };

    @BeforeEach
    void data() throws IOException {
        Files.writeString(dir.resolve("sales_2025_01.csv"), HEADER + """
                2025-01-01,S01,P001,4,9.63,0.0,1
                2025-01-01,S01,P006,2,9.63,0.0,1
                2025-01-01,,P002,3,9.63,0.0,1
                2025-01-01,S01,P003,-1,9.63,0.0,1
                2025-01-02,S01,P001,4,9.63,0.0,1
                2025-01-02,S01,P004,0,9.63,0.0,0
                """);
    }

    private AdapterProperties.Settings settings() {
        return TestSettings.settings(Map.of("data-dir", dir.toString(), "from-date", "2025-01-01",
                "to-date", "2025-01-31"));
    }

    private MockProducer<String, GenericRecord> producer(boolean autoComplete) {
        return new MockProducer<>(autoComplete, new StringSerializer(), VALUES);
    }

    private RunSummary run(MockProducer<String, GenericRecord> producer, BackfillRunner.Preflight preflight) {
        return new BackfillRunner(settings(), () -> producer, preflight, stop::get, nanos::get, duration -> {
            nanos.addAndGet(duration.toNanos());
            onSleep.run();
        }).run();
    }

    @Test
    void publishesTheRangeAndSummarisesIt() {
        var producer = producer(true);

        var summary = run(producer, p -> { });

        assertThat(summary.outcome()).isEqualTo(RunSummary.Outcome.DONE);
        assertThat(summary.exitCode()).isZero();
        assertThat(summary.rowsRead()).isEqualTo(6);
        assertThat(summary.skippedNoStore()).isEqualTo(1);
        assertThat(summary.skippedNegativeUnits()).isEqualTo(1);
        assertThat(summary.zeroUnits()).isEqualTo(1);
        assertThat(summary.eventsPublished()).isEqualTo(producer.history().size()).isPositive();
        assertThat(summary.eventsFailed()).isZero();
        assertThat(summary.lastDateCompleted()).isEqualTo(LocalDate.of(2025, 1, 2));
        assertThat(producer.closed()).isTrue();
    }

    @Test
    void endsWithZeroEventsForAValidRangeWithoutRows() {
        var producer = producer(true);
        var empty = TestSettings.settings(Map.of("data-dir", dir.toString(), "from-date", "2025-01-10",
                "to-date", "2025-01-11"));

        var summary = new BackfillRunner(empty, () -> producer, p -> { }, stop::get, nanos::get, d -> { }).run();

        assertThat(summary.exitCode()).isZero();
        assertThat(summary.eventsPublished()).isZero();
        assertThat(summary.lastDateCompleted()).isNull();
    }

    @Test
    void stopsReadingAndDrainsWhenAStopArrivesMidRun() {
        var producer = new MockProducer<String, GenericRecord>(true, new StringSerializer(), VALUES) {
            @Override
            public synchronized java.util.concurrent.Future<org.apache.kafka.clients.producer.RecordMetadata> send(
                    org.apache.kafka.clients.producer.ProducerRecord<String, GenericRecord> record,
                    org.apache.kafka.clients.producer.Callback callback) {
                stop.set(true);
                return super.send(record, callback);
            }
        };

        var summary = run(producer, p -> { });

        assertThat(producer.history()).hasSize(1);
        assertThat(summary.outcome()).isEqualTo(RunSummary.Outcome.INTERRUPTED);
        assertThat(summary.exitCode()).isZero();
        assertThat(summary.lastDateCompleted()).isNull();
        assertThat(producer.closed()).isTrue();
    }

    @Test
    void stopsWaitingForAcknowledgementsAndFailsWhenSomeNeverArrive() {
        var producer = producer(false);
        onSleep = () -> stop.set(true);

        var summary = run(producer, p -> { });

        assertThat(summary.outcome()).isEqualTo(RunSummary.Outcome.INTERRUPTED);
        assertThat(summary.eventsPublished()).isLessThan(producer.history().size());
        assertThat(summary.exitCode()).isEqualTo(1);
    }

    @Test
    void waitsForLateAcknowledgements() {
        var producer = producer(false);
        onSleep = () -> {
            while (producer.completeNext()) {
                // acknowledge everything while the runner waits
            }
        };

        var summary = run(producer, p -> { });

        assertThat(summary.outcome()).isEqualTo(RunSummary.Outcome.DONE);
        assertThat(summary.eventsPublished()).isEqualTo(producer.history().size());
    }

    @Test
    void failsWithOneWhenASendFails() {
        var producer = producer(false);
        onSleep = () -> producer.errorNext(new TimeoutException("expired"));

        var summary = run(producer, p -> { });

        assertThat(summary.outcome()).isEqualTo(RunSummary.Outcome.FAILED);
        assertThat(summary.exitCode()).isEqualTo(1);
        assertThat(summary.eventsFailed()).isPositive();
        assertThat(summary.lastDateCompleted()).isNull();
    }

    @Test
    void failsWithTwoWhenASendIsNotAuthorised() {
        var producer = producer(false);
        onSleep = () -> producer.errorNext(new TopicAuthorizationException("denied"));

        assertThat(run(producer, p -> { }).exitCode()).isEqualTo(2);
    }

    @Test
    void retriesThePreflightABoundedNumberOfTimes() {
        var attempts = new AtomicInteger();
        var producer = producer(true);

        var summary = run(producer, p -> {
            attempts.incrementAndGet();
            throw new TimeoutException("no broker");
        });

        assertThat(attempts).hasValue(3);
        assertThat(summary.outcome()).isEqualTo(RunSummary.Outcome.FAILED);
        assertThat(summary.exitCode()).isEqualTo(1);
        assertThat(producer.history()).isEmpty();
        assertThat(producer.closed()).isTrue();
    }

    @Test
    void doesNotRetryRejectedCredentials() {
        var attempts = new AtomicInteger();

        var summary = run(producer(true), p -> {
            attempts.incrementAndGet();
            throw new SaslAuthenticationException("bad credentials");
        });

        assertThat(attempts).hasValue(1);
        assertThat(summary.exitCode()).isEqualTo(2);
    }

    @Test
    void stopsRetryingThePreflightWhenAStopArrives() {
        var attempts = new AtomicInteger();
        onSleep = () -> stop.set(true);

        var summary = run(producer(true), p -> {
            attempts.incrementAndGet();
            throw new TimeoutException("no broker");
        });

        assertThat(attempts).hasValue(1);
        assertThat(summary.outcome()).isEqualTo(RunSummary.Outcome.INTERRUPTED);
        assertThat(summary.exitCode()).isZero();
    }

    @Test
    void failsWithOneOnUnparsableData() throws IOException {
        Files.writeString(dir.resolve("sales_2025_01.csv"), HEADER + "2025-01-01,S01,P001,x,9.63,0.0,1\n");

        var summary = run(producer(true), p -> { });

        assertThat(summary.outcome()).isEqualTo(RunSummary.Outcome.FAILED);
        assertThat(summary.exitCode()).isEqualTo(1);
    }
}
