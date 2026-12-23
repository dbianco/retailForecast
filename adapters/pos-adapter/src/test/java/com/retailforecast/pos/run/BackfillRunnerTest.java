package com.retailforecast.pos.run;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.stream.Collectors;

import ch.qos.logback.classic.Logger;
import ch.qos.logback.classic.spi.ILoggingEvent;
import ch.qos.logback.core.read.ListAppender;
import com.retailforecast.forecast.HttpTransport;
import com.retailforecast.pos.AdapterProperties;
import com.retailforecast.pos.TestSettings;
import com.retailforecast.pos.enrich.FakeEndpoint;
import com.retailforecast.pos.enrich.ForecastPreflight;
import com.retailforecast.pos.enrich.KafkaForecastEnrichment;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.Callback;
import org.apache.kafka.clients.producer.MockProducer;
import org.apache.kafka.clients.producer.ProducerRecord;
import org.apache.kafka.clients.producer.RecordMetadata;
import org.apache.kafka.common.errors.SaslAuthenticationException;
import org.apache.kafka.common.errors.TimeoutException;
import org.apache.kafka.common.errors.TopicAuthorizationException;
import org.apache.kafka.common.serialization.Serializer;
import org.apache.kafka.common.serialization.StringSerializer;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.slf4j.LoggerFactory;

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

    // ---- forecast enrichment (F14b) ----

    private final FakeEndpoint endpoint = new FakeEndpoint();
    private final MockProducer<String, GenericRecord> enriched = producer(true);

    private AdapterProperties.Settings enrichedSettings() {
        return TestSettings.settings(Map.of("data-dir", dir.toString(), "from-date", "2025-01-01",
                "to-date", "2025-01-31", "enrich-forecast", "true",
                "forecast-endpoint-url", "http://127.0.0.1:1/invocations"));
    }

    private RunSummary runEnriched(MockProducer<String, GenericRecord> lines,
            MockProducer<String, GenericRecord> forecasts) {
        var settings = enrichedSettings();
        var client = endpoint.client();
        var preflight = new ForecastPreflight(settings, () -> null, () -> null,
                client);
        return new BackfillRunner(settings, () -> lines, p -> { }, stop::get, nanos::get, duration -> {
            nanos.addAndGet(duration.toNanos());
            onSleep.run();
        }, publisher -> { }, () -> new KafkaForecastEnrichment(client, forecasts, "forecasts", "standin"),
                preflight::check).run();
    }

    private static List<String> events(MockProducer<String, GenericRecord> producer) {
        return producer.history().stream().map(record -> record.key() + " " + record.value()).toList();
    }

    private static Map<String, Long> perBasketAndProduct(MockProducer<String, GenericRecord> producer) {
        return producer.history().stream().collect(Collectors.groupingBy(
                record -> record.key() + " " + record.value().get("product_id"), Collectors.counting()));
    }

    private List<String> eventsWithoutEnrichment() {
        var plain = producer(true);
        run(plain, p -> { });
        return events(plain);
    }

    @Test
    void addsOneForecastEventPerLineAndLeavesTheLinesAsTheyWere() {
        var lines = producer(true);

        var summary = runEnriched(lines, enriched);

        assertThat(events(lines)).isEqualTo(eventsWithoutEnrichment());
        assertThat(perBasketAndProduct(enriched)).isEqualTo(perBasketAndProduct(lines));
        assertThat(summary.exitCode()).isZero();
        assertThat(summary.outcome()).isEqualTo(RunSummary.Outcome.DONE);
        // Preflight, then one request per day; the preflight's answer is reused.
        assertThat(endpoint.requests).hasSize(3);
        assertThat(summary.enrichment().forecastRequests()).isEqualTo(3);
        assertThat(summary.enrichment().eventsPublished()).isEqualTo(summary.eventsPublished());
        assertThat(enriched.closed()).isTrue();
    }

    @Test
    void publishesTheSameLinesAndExitsOneWhenTheEndpointIsUnreachable() {
        endpoint.unreachable = true;
        var lines = producer(true);

        var summary = runEnriched(lines, enriched);

        assertThat(events(lines)).isEqualTo(eventsWithoutEnrichment());
        assertThat(enriched.history()).isEmpty();
        assertThat(summary.enrichment().notEnrichedUnreachable()).isEqualTo(summary.eventsPublished());
        assertThat(summary.exitCode()).isEqualTo(1);
        assertThat(summary.outcome()).isEqualTo(RunSummary.Outcome.FAILED);
    }

    @Test
    void publishesTheSameLinesAndExitsOneWhenTheSecondProducerFails() {
        var lines = producer(true);
        var failing = producer(false);
        onSleep = () -> failing.errorNext(new TimeoutException("expired"));

        var summary = runEnriched(lines, failing);

        assertThat(events(lines)).isEqualTo(eventsWithoutEnrichment());
        assertThat(summary.eventsFailed()).isZero();
        assertThat(summary.enrichment().eventsFailed()).isEqualTo(summary.eventsPublished());
        assertThat(summary.exitCode()).isEqualTo(1);
    }

    @Test
    void exitsZeroWhenKeysAreOnlyOutOfTheWindow() {
        endpoint.reply = records -> new HttpTransport.Reply(400, "feature date out of horizon");

        var summary = runEnriched(producer(true), enriched);

        assertThat(summary.exitCode()).isZero();
        assertThat(summary.enrichment().notEnrichedOutOfWindow()).isEqualTo(summary.eventsPublished());
    }

    @Test
    void exitsOneForAKeyWithoutFeaturesARejectedTokenOrARejectedRequestAfterPreflight() {
        Map<Integer, String> replies = Map.of(400, "no features for store_id, product_id, sale_date",
                401, "expired", 404, "gone");
        replies.forEach((status, body) -> {
            var calls = new AtomicInteger();
            // The preflight is answered; every later request is not.
            endpoint.reply = records -> calls.incrementAndGet() == 1
                    ? new HttpTransport.Reply(200,
                            "{\"predictions\": [{\"forecast_units\": 1, \"p10\": 1, \"p90\": 1}]}")
                    : new HttpTransport.Reply(status, body);

            var summary = runEnriched(producer(true), producer(true));

            assertThat(summary.exitCode()).as("HTTP %d", status).isEqualTo(1);
            assertThat(summary.eventsPublished()).isPositive();
        });
    }

    @Test
    void theExitCodeOfTheLineRunWins() {
        endpoint.unreachable = true;
        var lines = producer(false);
        onSleep = () -> lines.errorNext(new TopicAuthorizationException("denied"));

        assertThat(runEnriched(lines, enriched).exitCode()).isEqualTo(2);
    }

    @Test
    void aForecastPreflightFailurePublishesNothing() {
        endpoint.reply = records -> new HttpTransport.Reply(403, "");
        var lines = producer(true);

        var summary = runEnriched(lines, enriched);

        assertThat(summary.exitCode()).isEqualTo(2);
        assertThat(lines.history()).isEmpty();
        assertThat(enriched.history()).isEmpty();
        assertThat(lines.closed()).isTrue();
        assertThat(enriched.closed()).isTrue();
    }

    @Test
    void aStopAfterEnrichmentFailedExitsOne() {
        endpoint.unreachable = true;
        var lines = producer(false);
        onSleep = () -> {
            // Preflight waits advance the clock; the stop arrives once lines are waiting for acknowledgement.
            if (!lines.history().isEmpty()) {
                while (lines.completeNext()) {
                    // acknowledged
                }
                stop.set(true);
            }
        };

        var summary = runEnriched(lines, enriched);

        assertThat(summary.exitCode()).isEqualTo(1);
    }

    @Test
    void closesTheTwoProducersAtTheSameTime() {
        var bothStarted = new CountDownLatch(2);
        var timedOut = new AtomicBoolean();

        class Closing extends MockProducer<String, GenericRecord> {

            Closing() {
                super(true, new StringSerializer(), VALUES);
            }

            @Override
            public void close(Duration timeout) {
                bothStarted.countDown();
                try {
                    if (!bothStarted.await(5, TimeUnit.SECONDS)) {
                        timedOut.set(true);
                    }
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
                super.close(timeout);
            }
        }

        var lines = new Closing();
        var forecasts = new Closing();

        runEnriched(lines, forecasts);

        assertThat(timedOut).isFalse();
        assertThat(lines.closed()).isTrue();
        assertThat(forecasts.closed()).isTrue();
    }

    @Test
    void aStopDuringTheLastSendStillCountsItsDay() {
        var plain = producer(true);
        run(plain, p -> { });
        int last = plain.history().size();
        stop.set(false);
        var lines = new MockProducer<String, GenericRecord>(true, new StringSerializer(), VALUES) {
            @Override
            public synchronized Future<RecordMetadata> send(ProducerRecord<String, GenericRecord> record,
                    Callback callback) {
                stop.set(history().size() == last - 1);
                return super.send(record, callback);
            }
        };

        var summary = run(lines, p -> { });

        assertThat(lines.history()).hasSize(last);
        assertThat(summary.lastDateCompleted()).isEqualTo(LocalDate.of(2025, 1, 2));
    }

    @Test
    void aStopDuringTheLineSendSkipsTheForecastSend() {
        // Each send can block for max.block.ms: two in a row after a stop would pass the shutdown limit.
        var lines = new MockProducer<String, GenericRecord>(true, new StringSerializer(), VALUES) {
            @Override
            public synchronized Future<RecordMetadata> send(ProducerRecord<String, GenericRecord> record,
                    Callback callback) {
                stop.set(true);
                return super.send(record, callback);
            }
        };

        var summary = runEnriched(lines, enriched);

        assertThat(lines.history()).hasSize(1);
        assertThat(enriched.history()).isEmpty();
        assertThat(summary.outcome()).isEqualTo(RunSummary.Outcome.INTERRUPTED);
        assertThat(summary.exitCode()).isZero();
    }

    private static final List<String> LINE_FIELDS = List.of("rows_read", "skipped_no_store", "skipped_negative_units",
            "zero_units", "events_published", "events_failed", "events_unacknowledged", "last_date_completed",
            "duration_ms", "outcome", "exit_code");

    /** What the runner logs while {@code action} runs. */
    private static List<ILoggingEvent> logged(Runnable action) {
        var logger = (Logger) LoggerFactory.getLogger(BackfillRunner.class);
        var appender = new ListAppender<ILoggingEvent>();
        appender.start();
        logger.addAppender(appender);
        try {
            action.run();
        } finally {
            logger.detachAppender(appender);
        }
        return appender.list;
    }

    private static Map<String, Object> summaryFields(List<ILoggingEvent> events) {
        var summary = events.stream().filter(event -> event.getMessage().equals("Run summary")).toList();
        assertThat(summary).hasSize(1);
        return summary.getFirst().getKeyValuePairs().stream()
                .collect(Collectors.toMap(pair -> pair.key, pair -> pair.value));
    }

    @Test
    void theSummaryHasExactlyTheLineFieldsWithTheSwitchOff() {
        var events = logged(() -> run(producer(true), p -> { }));

        assertThat(summaryFields(events)).containsOnlyKeys(LINE_FIELDS);
    }

    @Test
    void theSummaryAddsTheForecastFieldsWithTheSwitchOn() {
        var events = logged(() -> runEnriched(producer(true), enriched));

        var fields = summaryFields(events);
        var expected = new ArrayList<>(LINE_FIELDS);
        expected.addAll(List.of("forecast_requests", "forecast_events_published", "forecast_events_failed",
                "not_enriched_out_of_window", "not_enriched_no_features", "not_enriched_unreachable",
                "not_enriched_auth", "not_enriched_rejected"));
        assertThat(fields).containsOnlyKeys(expected);
        assertThat(fields.get("forecast_requests")).isEqualTo(3L);
        assertThat(fields.get("forecast_events_published")).isEqualTo(fields.get("events_published"));
        assertThat(events).noneMatch(event -> event.getFormattedMessage().contains("forecast token"));
    }

    @Test
    void saysThatTheForecastTokenWasRejected() {
        var calls = new AtomicInteger();
        endpoint.reply = records -> calls.incrementAndGet() == 1
                ? new HttpTransport.Reply(200, "{\"predictions\": [{\"forecast_units\": 1, \"p10\": 1, \"p90\": 1}]}")
                : new HttpTransport.Reply(401, "expired");

        var events = logged(() -> runEnriched(producer(true), enriched));

        assertThat(events).extracting(ILoggingEvent::getFormattedMessage)
                .contains("Some lines have no forecast because the forecast token was rejected or has expired");
        assertThat((Long) summaryFields(events).get("not_enriched_auth")).isPositive();
    }
}
