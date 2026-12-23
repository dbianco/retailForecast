package com.retailforecast.pos.enrich;

import java.time.Duration;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BooleanSupplier;

import com.retailforecast.forecast.ForecastAnswer;
import com.retailforecast.forecast.ForecastClient;
import com.retailforecast.forecast.ForecastKey;
import com.retailforecast.pos.basket.SalesLine;
import com.retailforecast.pos.publish.EventContract;
import com.retailforecast.pos.run.RunSummary;
import org.apache.avro.generic.GenericData;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.Producer;
import org.apache.kafka.clients.producer.ProducerRecord;

/**
 * Publishes one {@code retail.sales.forecast.v1} event per line with a forecast, through its own producer: the first
 * failure there stops the enriched events only.
 */
public class KafkaForecastEnrichment implements ForecastEnrichment {

    private final ForecastClient client;
    private final Producer<String, GenericRecord> producer;
    private final String topic;
    private final String source;

    private Map<ForecastKey, ForecastAnswer> answers = Map.of();
    private final AtomicLong sent = new AtomicLong();
    private final AtomicLong acknowledged = new AtomicLong();
    private final AtomicLong failed = new AtomicLong();
    private final AtomicReference<Exception> firstError = new AtomicReference<>();
    private long notSent;
    private long outOfWindow;
    private long noFeatures;
    private long unreachable;
    private long auth;
    private long rejected;

    public KafkaForecastEnrichment(ForecastClient client, Producer<String, GenericRecord> producer, String topic,
            String source) {
        this.client = client;
        this.producer = producer;
        this.topic = topic;
        this.source = source;
    }

    static ForecastKey key(SalesLine line) {
        return new ForecastKey(line.storeId(), line.productId(), saleDate(line));
    }

    private static String saleDate(SalesLine line) {
        return LocalDate.ofInstant(line.eventTs(), ZoneOffset.UTC).toString();
    }

    @Override
    public void lookUpDay(List<SalesLine> dayLines, BooleanSupplier stopRequested) {
        var keys = new LinkedHashSet<ForecastKey>();
        dayLines.forEach(line -> keys.add(key(line)));
        answers = client.lookup(keys, stopRequested);
    }

    @Override
    public void publish(SalesLine line) {
        ForecastAnswer answer = answers.get(key(line));
        switch (answer) {
            case ForecastAnswer.Forecast forecast -> send(line, forecast);
            case ForecastAnswer.Refused refused -> {
                switch (refused.reason()) {
                    case OUT_OF_WINDOW -> outOfWindow++;
                    case NO_FEATURES -> noFeatures++;
                }
            }
            case ForecastAnswer.Unavailable unavailable -> {
                switch (unavailable.reason()) {
                    case UNREACHABLE -> unreachable++;
                    case NOT_AUTHORIZED -> auth++;
                    case REJECTED -> rejected++;
                }
            }
            case null -> {
                // A stop arrived before the key was settled.
            }
        }
    }

    private void send(SalesLine line, ForecastAnswer.Forecast forecast) {
        if (firstError.get() != null) {
            notSent++;
            return;
        }
        GenericRecord record = new GenericData.Record(EventContract.FORECAST_SCHEMA);
        record.put("store_id", line.storeId());
        record.put("product_id", line.productId());
        record.put("basket_id", line.basketId());
        record.put("sale_date", saleDate(line));
        record.put("event_ts", line.eventTs());
        record.put("forecast_units", forecast.forecastUnits());
        record.put("p10", forecast.p10());
        record.put("p90", forecast.p90());
        record.put("forecast_source", source);
        sent.incrementAndGet();
        try {
            producer.send(new ProducerRecord<>(topic, line.basketId(), record), (metadata, failure) -> {
                if (failure == null) {
                    acknowledged.incrementAndGet();
                } else {
                    failed.incrementAndGet();
                    firstError.compareAndSet(null, failure);
                }
            });
        } catch (RuntimeException e) {
            failed.incrementAndGet();
            firstError.compareAndSet(null, e);
        }
    }

    @Override
    public long outstanding() {
        return sent.get() - acknowledged.get() - failed.get();
    }

    @Override
    public Optional<Exception> firstError() {
        return Optional.ofNullable(firstError.get());
    }

    @Override
    public void close(Duration timeout) {
        producer.close(timeout);
    }

    @Override
    public Optional<RunSummary.Enrichment> counts() {
        return Optional.of(new RunSummary.Enrichment(client.requests(), acknowledged.get(),
                failed.get() + notSent + outstanding(), outOfWindow, noFeatures, unreachable, auth, rejected));
    }
}
