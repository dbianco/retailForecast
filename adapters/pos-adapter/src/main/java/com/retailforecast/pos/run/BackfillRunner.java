package com.retailforecast.pos.run;

import java.time.Duration;
import java.time.LocalDate;
import java.time.YearMonth;
import java.time.ZoneOffset;
import java.util.List;
import java.util.SortedSet;
import java.util.TreeSet;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import java.util.function.LongSupplier;
import java.util.function.Supplier;

import com.retailforecast.pos.AdapterProperties.Settings;
import com.retailforecast.pos.basket.BasketBuilder;
import com.retailforecast.pos.basket.SalesLine;
import com.retailforecast.pos.enrich.ForecastEnrichment;
import com.retailforecast.pos.publish.EventPublisher;
import com.retailforecast.pos.publish.RateLimiter;
import com.retailforecast.pos.publish.Sleeper;
import com.retailforecast.pos.source.SalesCsvReader;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.Producer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/** Replays a date range: preflight, publishing month by month, draining, summary. */
public class BackfillRunner {

    private static final Logger log = LoggerFactory.getLogger(BackfillRunner.class);
    private static final int PREFLIGHT_ATTEMPTS = 3;
    private static final Duration RETRY_DELAY = Duration.ofSeconds(2);
    private static final Duration ACK_POLL = Duration.ofMillis(100);
    private static final Duration CLOSE_TIMEOUT = Duration.ofSeconds(15);
    private static final Duration ENRICHED_CLOSE_TIMEOUT = Duration.ofSeconds(8);

    /** Throws when the broker, the registry or the credentials are not usable. */
    @FunctionalInterface
    public interface Preflight {

        void check(Producer<String, GenericRecord> producer);
    }

    private final Settings settings;
    private final Supplier<Producer<String, GenericRecord>> producers;
    private final Preflight preflight;
    private final BooleanSupplier stopRequested;
    private final LongSupplier nanos;
    private final Sleeper sleeper;
    private final Consumer<EventPublisher> publisherListener;
    private final Supplier<ForecastEnrichment> enrichments;
    private final Consumer<BooleanSupplier> forecastPreflight;

    public BackfillRunner(Settings settings, Supplier<Producer<String, GenericRecord>> producers,
            Preflight preflight, BooleanSupplier stopRequested, LongSupplier nanos, Sleeper sleeper) {
        this(settings, producers, preflight, stopRequested, nanos, sleeper, publisher -> { });
    }

    /** {@code publisherListener} receives the publisher before the first event, to observe its totals. */
    public BackfillRunner(Settings settings, Supplier<Producer<String, GenericRecord>> producers,
            Preflight preflight, BooleanSupplier stopRequested, LongSupplier nanos, Sleeper sleeper,
            Consumer<EventPublisher> publisherListener) {
        this(settings, producers, preflight, stopRequested, nanos, sleeper, publisherListener,
                () -> ForecastEnrichment.NONE, stop -> { });
    }

    /** With forecast enrichment (F14b): {@code forecastPreflight} runs after the preflight of the lines. */
    public BackfillRunner(Settings settings, Supplier<Producer<String, GenericRecord>> producers,
            Preflight preflight, BooleanSupplier stopRequested, LongSupplier nanos, Sleeper sleeper,
            Consumer<EventPublisher> publisherListener, Supplier<ForecastEnrichment> enrichments,
            Consumer<BooleanSupplier> forecastPreflight) {
        this.enrichments = enrichments;
        this.forecastPreflight = forecastPreflight;
        this.publisherListener = publisherListener;
        this.settings = settings;
        this.producers = producers;
        this.preflight = preflight;
        this.stopRequested = stopRequested;
        this.nanos = nanos;
        this.sleeper = sleeper;
    }

    public RunSummary run() {
        long start = nanos.getAsLong();
        var counters = new SalesCsvReader.Counters();
        var sentDays = new TreeSet<LocalDate>();
        EventPublisher publisher = null;
        ForecastEnrichment enrichment = ForecastEnrichment.NONE;
        Throwable failure = null;
        try {
            log.info("State: preflight");
            Producer<String, GenericRecord> producer = producers.get();
            publisher = new EventPublisher(producer, settings.topic());
            publisherListener.accept(publisher);
            enrichment = enrichments.get();
            if (preflight(producer)) {
                log.info("State: publishing {} to {}", settings.from(), settings.to());
                publish(publisher, enrichment, counters, sentDays);
                log.info("State: draining");
                while ((publisher.outstanding() > 0 || enrichment.outstanding() > 0) && publisher.firstError().isEmpty()
                        && !stopRequested.getAsBoolean()) {
                    sleeper.sleep(ACK_POLL);
                }
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            failure = e;
        } catch (RuntimeException e) {
            failure = e;
        }

        long published = 0;
        long failed = 0;
        long unacknowledged = 0;
        LocalDate lastDay = null;
        if (publisher != null) {
            // At the same time, so that the two time limits do not add up past the shutdown limit.
            Thread enrichedClose = closeInBackground(enrichment);
            try {
                publisher.close(CLOSE_TIMEOUT);
            } catch (RuntimeException e) {
                failure = failure == null ? e : failure;
            }
            join(enrichedClose);
            failure = failure == null ? publisher.firstError().orElse(null) : failure;
            published = publisher.acknowledged();
            failed = publisher.failed();
            unacknowledged = publisher.outstanding();
            var unconfirmed = publisher.earliestUnconfirmedDay();
            SortedSet<LocalDate> complete = unconfirmed.isPresent() ? sentDays.headSet(unconfirmed.get()) : sentDays;
            lastDay = complete.isEmpty() ? null : complete.last();
        }

        RunSummary.Outcome outcome;
        int exitCode;
        if (stopRequested.getAsBoolean()) {
            outcome = RunSummary.Outcome.INTERRUPTED;
            exitCode = failure != null ? Failures.exitCode(failure) : unacknowledged + failed > 0 ? 1 : 0;
        } else if (failure != null || unacknowledged > 0) {
            outcome = RunSummary.Outcome.FAILED;
            exitCode = failure != null ? Failures.exitCode(failure) : 1;
        } else {
            outcome = RunSummary.Outcome.DONE;
            exitCode = 0;
        }
        if (failure != null) {
            log.error("Run failed: {}", settings.redact(Failures.describe(failure)));
        }
        enrichment.firstError().ifPresent(error -> log.error("Forecast events stopped: {}",
                settings.redact(Failures.describe(error))));
        RunSummary.Enrichment enriched = enrichment.counts().orElse(null);
        if (enriched != null && enriched.failed() && exitCode == 0) {
            exitCode = 1;
            outcome = outcome == RunSummary.Outcome.DONE ? RunSummary.Outcome.FAILED : outcome;
        }
        if (enriched != null && enriched.notEnrichedAuth() > 0) {
            log.error("Some lines have no forecast because the forecast token was rejected or has expired");
        }
        var summary = new RunSummary(counters.rowsRead(), counters.skippedNoStore(),
                counters.skippedNegativeUnits(), counters.zeroUnits(), published, failed, lastDay,
                Duration.ofNanos(nanos.getAsLong() - start).toMillis(), outcome, exitCode, enriched);
        log(summary, unacknowledged);
        return summary;
    }

    /** True when ready to publish, false when a stop arrived first. */
    private boolean preflight(Producer<String, GenericRecord> producer) throws InterruptedException {
        for (int attempt = 1; !stopRequested.getAsBoolean(); attempt++) {
            try {
                preflight.check(producer);
                forecastPreflight.accept(stopRequested);
                return true;
            } catch (RuntimeException e) {
                if (Failures.exitCode(e) == 2 || attempt == PREFLIGHT_ATTEMPTS) {
                    throw e;
                }
                log.warn("Preflight attempt {} of {} failed: {}", attempt, PREFLIGHT_ATTEMPTS,
                        settings.redact(Failures.describe(e)));
                sleeper.sleep(RETRY_DELAY);
            }
        }
        return false;
    }

    private void publish(EventPublisher publisher, ForecastEnrichment enrichment, SalesCsvReader.Counters counters,
            TreeSet<LocalDate> sentDays) throws InterruptedException {
        var reader = new SalesCsvReader(settings.dataDir());
        var builder = new BasketBuilder(settings.seed());
        var limiter = new RateLimiter(settings.ratePerSecond(), nanos, sleeper);
        for (YearMonth month : reader.months(settings.from(), settings.to())) {
            if (stopRequested.getAsBoolean()) {
                return;
            }
            List<SalesLine> lines = builder.build(reader.readMonth(month, settings.from(), settings.to(), counters));
            // The lines are ordered by date, so each day is one stretch of the list.
            for (int start = 0, end; start < lines.size(); start = end) {
                LocalDate day = day(lines.get(start));
                for (end = start + 1; end < lines.size() && day(lines.get(end)).equals(day); end++) {
                    // find the end of the day
                }
                if (stopRequested.getAsBoolean()) {
                    return;
                }
                List<SalesLine> dayLines = lines.subList(start, end);
                enrichment.lookUpDay(dayLines, stopRequested);
                for (SalesLine line : dayLines) {
                    limiter.acquire(stopRequested);
                    if (stopRequested.getAsBoolean()) {
                        return;
                    }
                    publisher.publish(line);
                    // That send may have blocked: a second blocking one would pass the shutdown limit.
                    // Not a return: the day still counts when this was its last line.
                    if (!stopRequested.getAsBoolean()) {
                        enrichment.publish(line);
                    }
                }
                sentDays.add(day);
            }
        }
    }

    private static LocalDate day(SalesLine line) {
        return LocalDate.ofInstant(line.eventTs(), ZoneOffset.UTC);
    }

    private Thread closeInBackground(ForecastEnrichment enrichment) {
        var thread = new Thread(() -> {
            try {
                enrichment.close(ENRICHED_CLOSE_TIMEOUT);
            } catch (RuntimeException e) {
                // What was not delivered is counted as failed.
                log.warn("Closing the forecast producer failed: {}", settings.redact(Failures.describe(e)));
            }
        }, "forecast-close");
        thread.start();
        return thread;
    }

    private static void join(Thread thread) {
        try {
            thread.join();
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    private void log(RunSummary summary, long unacknowledged) {
        var event = log.atInfo()
                .addKeyValue("rows_read", summary.rowsRead())
                .addKeyValue("skipped_no_store", summary.skippedNoStore())
                .addKeyValue("skipped_negative_units", summary.skippedNegativeUnits())
                .addKeyValue("zero_units", summary.zeroUnits())
                .addKeyValue("events_published", summary.eventsPublished())
                .addKeyValue("events_failed", summary.eventsFailed())
                .addKeyValue("events_unacknowledged", unacknowledged)
                .addKeyValue("last_date_completed", String.valueOf(summary.lastDateCompleted()))
                .addKeyValue("duration_ms", summary.durationMs())
                .addKeyValue("outcome", summary.outcome().name().toLowerCase(java.util.Locale.ROOT))
                .addKeyValue("exit_code", summary.exitCode());
        RunSummary.Enrichment enriched = summary.enrichment();
        if (enriched != null) {
            event = event.addKeyValue("forecast_requests", enriched.forecastRequests())
                    .addKeyValue("forecast_events_published", enriched.eventsPublished())
                    .addKeyValue("forecast_events_failed", enriched.eventsFailed())
                    .addKeyValue("not_enriched_out_of_window", enriched.notEnrichedOutOfWindow())
                    .addKeyValue("not_enriched_no_features", enriched.notEnrichedNoFeatures())
                    .addKeyValue("not_enriched_unreachable", enriched.notEnrichedUnreachable())
                    .addKeyValue("not_enriched_auth", enriched.notEnrichedAuth())
                    .addKeyValue("not_enriched_rejected", enriched.notEnrichedRejected());
        }
        event.log("Run summary");
    }
}
