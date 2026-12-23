package com.retailforecast.pos.publish;

import java.time.Duration;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.HashMap;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentSkipListMap;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;

import com.retailforecast.pos.AdapterProperties.Settings;
import com.retailforecast.pos.basket.SalesLine;
import io.confluent.kafka.serializers.KafkaAvroSerializer;
import org.apache.avro.generic.GenericData;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.Producer;
import org.apache.kafka.clients.producer.ProducerRecord;
import org.apache.kafka.common.serialization.StringSerializer;

/** Sends events keyed by basket and keeps count of what the broker acknowledged. */
public class EventPublisher {

    private final Producer<String, GenericRecord> producer;
    private final String topic;
    private final AtomicLong sent = new AtomicLong();
    private final AtomicLong acknowledged = new AtomicLong();
    private final AtomicLong failed = new AtomicLong();
    private final AtomicReference<Exception> firstError = new AtomicReference<>();
    /** Events per business day that are sent and not yet acknowledged; failed ones stay counted. */
    private final ConcurrentSkipListMap<LocalDate, AtomicLong> unconfirmed = new ConcurrentSkipListMap<>();

    private final PublishTracer tracer;

    public EventPublisher(Producer<String, GenericRecord> producer, String topic) {
        this(producer, topic, PublishTracer.global(topic));
    }

    EventPublisher(Producer<String, GenericRecord> producer, String topic, PublishTracer tracer) {
        this.producer = producer;
        this.topic = topic;
        this.tracer = tracer;
    }

    /**
     * Delivery settings for both modes, plus authentication for the cloud. Drain only with
     * {@link #close(Duration)}: {@code flush()} has no time limit.
     */
    public static Map<String, Object> producerConfig(Settings settings) {
        Map<String, Object> config = new HashMap<>();
        config.put("bootstrap.servers", settings.bootstrapServers());
        config.put("client.id", "pos-adapter");
        config.put("acks", "all");
        config.put("enable.idempotence", true);
        config.put("max.block.ms", 10_000);
        config.put("delivery.timeout.ms", 60_000);
        config.put("linger.ms", 20);
        config.put("key.serializer", StringSerializer.class);
        config.put("value.serializer", KafkaAvroSerializer.class);
        config.put("schema.registry.url", settings.schemaRegistryUrl());
        config.put("avro.use.logical.type.converters", true);
        // In the cloud an administrator registers the schema; the adapter's key may only read it.
        config.put("auto.register.schemas", !settings.cloud());
        if (settings.cloud()) {
            config.put("security.protocol", "SASL_SSL");
            config.put("sasl.mechanism", "PLAIN");
            config.put("sasl.jaas.config",
                    "org.apache.kafka.common.security.plain.PlainLoginModule required username=\"%s\" password=\"%s\";"
                            .formatted(quote(settings.kafkaApiKey()), quote(settings.kafkaApiSecret())));
            config.putAll(registryAuth(settings));
        }
        return config;
    }

    /**
     * The second producer (F14b): the same delivery settings, its own client id and a bound on registry calls, so that
     * a slow registry cannot hold the run. The line producer's settings are not touched.
     */
    public static Map<String, Object> forecastProducerConfig(Settings settings) {
        Map<String, Object> config = new HashMap<>(producerConfig(settings));
        config.put("client.id", "pos-adapter-forecast");
        config.put("http.connect.timeout.ms", 5_000);
        config.put("http.read.timeout.ms", 5_000);
        return config;
    }

    public static Map<String, Object> registryAuth(Settings settings) {
        return Map.of("basic.auth.credentials.source", "USER_INFO",
                "basic.auth.user.info", settings.schemaRegistryApiKey() + ":" + settings.schemaRegistryApiSecret());
    }

    private static String quote(String value) {
        return value.replace("\\", "\\\\").replace("\"", "\\\"");
    }

    public void publish(SalesLine line) {
        Exception error = firstError.get();
        if (error != null) {
            throw new PublishException(error);
        }
        GenericRecord record = new GenericData.Record(EventContract.SCHEMA);
        record.put("store_id", line.storeId());
        record.put("product_id", line.productId());
        record.put("basket_id", line.basketId());
        record.put("qty", line.qty());
        record.put("unit_price", line.unitPrice());
        record.put("discount_pct", line.discountPct());
        record.put("event_ts", line.eventTs());
        LocalDate day = LocalDate.ofInstant(line.eventTs(), ZoneOffset.UTC);
        AtomicLong pending = unconfirmed.computeIfAbsent(day, key -> new AtomicLong());
        pending.incrementAndGet();
        sent.incrementAndGet();
        PublishTracer.Publish trace = tracer.start();
        try {
            trace.send(() -> producer.send(new ProducerRecord<>(topic, line.basketId(), record), (metadata, failure) -> {
                if (failure == null) {
                    acknowledged.incrementAndGet();
                    pending.decrementAndGet();
                } else {
                    failed.incrementAndGet();
                    firstError.compareAndSet(null, failure);
                }
                trace.end(failure);
            }));
        } catch (RuntimeException e) {
            trace.end(e);
            // Never accepted by the producer, so it is not outstanding.
            sent.decrementAndGet();
            pending.decrementAndGet();
            throw e;
        }
    }

    public long acknowledged() {
        return acknowledged.get();
    }

    public long failed() {
        return failed.get();
    }

    /** Accepted by the producer and neither acknowledged nor failed. */
    public long outstanding() {
        return sent.get() - acknowledged.get() - failed.get();
    }

    public Optional<Exception> firstError() {
        return Optional.ofNullable(firstError.get());
    }

    public Optional<LocalDate> earliestUnconfirmedDay() {
        return unconfirmed.entrySet().stream().filter(day -> day.getValue().get() > 0)
                .map(Map.Entry::getKey).findFirst();
    }

    /** Delivers what was accepted within the time limit; what is left is failed by the producer. */
    public void close(Duration timeout) {
        producer.close(timeout);
    }
}
