package com.retailforecast.pos.enrich;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.time.Duration;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.BooleanSupplier;

import com.retailforecast.forecast.ForecastAnswer;
import com.retailforecast.forecast.ForecastClient;
import com.retailforecast.forecast.ForecastKey;
import com.retailforecast.pos.AdapterProperties.Settings;
import com.retailforecast.pos.ConfigurationException;
import com.retailforecast.pos.publish.EventContract;
import com.retailforecast.pos.publish.EventPublisher;
import com.retailforecast.pos.publish.RegistryException;
import com.retailforecast.pos.source.DailySalesRow;
import com.retailforecast.pos.source.SalesCsvReader;
import io.confluent.kafka.schemaregistry.avro.AvroSchema;
import io.confluent.kafka.schemaregistry.avro.AvroSchemaProvider;
import io.confluent.kafka.schemaregistry.client.CachedSchemaRegistryClient;
import io.confluent.kafka.schemaregistry.client.rest.exceptions.RestClientException;
import org.apache.kafka.clients.admin.Admin;
import org.apache.kafka.common.errors.UnknownTopicOrPartitionException;

/**
 * Checks, before any line is published, what the enrichment needs: the second topic, in cloud mode its registered
 * subject, and one real call to the endpoint. An endpoint that is only unreachable does not fail it.
 */
public class ForecastPreflight {

    private static final Duration TOPIC_TIMEOUT = Duration.ofSeconds(10);

    private final Settings settings;
    private final Callable<?> describeTopic;
    private final Callable<?> subjectVersion;
    private final ForecastClient client;

    /** The checks of the topic and the subject are given, so that tests need no broker or registry. */
    public ForecastPreflight(Settings settings, Callable<?> describeTopic, Callable<?> subjectVersion,
            ForecastClient client) {
        this.settings = settings;
        this.describeTopic = describeTopic;
        this.subjectVersion = subjectVersion;
        this.client = client;
    }

    /** The preflight against the real broker and registry. */
    public static ForecastPreflight of(Settings settings, ForecastClient client) {
        return new ForecastPreflight(settings, () -> describeTopic(settings), () -> subjectVersion(settings), client);
    }

    public void check(BooleanSupplier stopRequested) {
        checkTopic();
        if (settings.cloud()) {
            checkSubject();
        }
        firstKey().ifPresent(key -> checkEndpoint(key, stopRequested));
    }

    private void checkTopic() {
        String topic = settings.enrichment().topic();
        try {
            describeTopic.call();
        } catch (ExecutionException e) {
            if (e.getCause() instanceof UnknownTopicOrPartitionException) {
                throw new ConfigurationException("The forecast topic " + topic + " does not exist");
            }
            throw new IllegalStateException("Cannot check the topic " + topic, e.getCause());
        } catch (TimeoutException e) {
            throw new org.apache.kafka.common.errors.TimeoutException("Cannot check the topic " + topic + " in time", e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Interrupted while checking the topic " + topic, e);
        } catch (RuntimeException e) {
            throw e;
        } catch (Exception e) {
            throw new IllegalStateException("Cannot check the topic " + topic, e);
        }
    }

    private void checkSubject() {
        String subject = settings.enrichment().topic() + "-value";
        try {
            subjectVersion.call();
        } catch (RestClientException e) {
            if (e.getStatus() == 404) {
                throw new ConfigurationException("The contract is not registered under subject " + subject
                        + "; an administrator registers it (see the adapter README)");
            }
            throw new RegistryException(e);
        } catch (IOException e) {
            throw new UncheckedIOException("The schema registry cannot be reached", e);
        } catch (RuntimeException e) {
            throw e;
        } catch (Exception e) {
            throw new IllegalStateException("Cannot check the subject " + subject, e);
        }
    }

    private Optional<ForecastKey> firstKey() {
        var reader = new SalesCsvReader(settings.dataDir());
        var ignored = new SalesCsvReader.Counters();
        for (var month : reader.months(settings.from(), settings.to())) {
            var first = reader.readMonth(month, settings.from(), settings.to(), ignored).stream()
                    .min(Comparator.comparing(DailySalesRow::saleDate)
                            .thenComparing(DailySalesRow::storeId)
                            .thenComparing(DailySalesRow::productId));
            if (first.isPresent()) {
                return first.map(row -> new ForecastKey(row.storeId(), row.productId(), row.saleDate().toString()));
            }
        }
        return Optional.empty();
    }

    private void checkEndpoint(ForecastKey key, BooleanSupplier stopRequested) {
        if (client.lookup(List.of(key), stopRequested).get(key) instanceof ForecastAnswer.Unavailable unavailable) {
            int status = unavailable.status();
            if (status == 401 || status == 403) {
                throw new ConfigurationException("The forecast endpoint rejected the token (HTTP " + status + ")");
            }
            if (status == 404) {
                throw new ConfigurationException(
                        "Nothing answers at FORECAST_ENDPOINT_URL (HTTP 404): check the path");
            }
        }
    }

    /** Bounded to 10 s; {@code partitionsFor} would report a missing topic only as a timeout. */
    private static Object describeTopic(Settings settings)
            throws InterruptedException, ExecutionException, TimeoutException {
        Map<String, Object> config = new HashMap<>();
        EventPublisher.producerConfig(settings).forEach((name, value) -> {
            if (name.equals("bootstrap.servers") || name.equals("security.protocol") || name.startsWith("sasl.")) {
                config.put(name, value);
            }
        });
        config.put("request.timeout.ms", (int) TOPIC_TIMEOUT.toMillis());
        config.put("default.api.timeout.ms", (int) TOPIC_TIMEOUT.toMillis());
        Admin admin = Admin.create(config);
        try {
            return admin.describeTopics(List.of(settings.enrichment().topic())).allTopicNames()
                    .get(TOPIC_TIMEOUT.toMillis(), TimeUnit.MILLISECONDS);
        } finally {
            admin.close(Duration.ofSeconds(1));
        }
    }

    private static Object subjectVersion(Settings settings) throws IOException, RestClientException {
        Map<String, Object> config = new HashMap<>(Map.of("http.connect.timeout.ms", 5_000,
                "http.read.timeout.ms", 5_000));
        config.putAll(EventPublisher.registryAuth(settings));
        try (var registry = new CachedSchemaRegistryClient(settings.schemaRegistryUrl(), 10,
                List.of(new AvroSchemaProvider()), config)) {
            return registry.getVersion(settings.enrichment().topic() + "-value",
                    new AvroSchema(EventContract.FORECAST_SCHEMA));
        }
    }
}
