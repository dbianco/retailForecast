package com.retailforecast.pos.run;

import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import java.util.function.Supplier;

import com.retailforecast.forecast.ForecastClient;
import com.retailforecast.forecast.JdkHttpTransport;
import com.retailforecast.pos.AdapterProperties;
import com.retailforecast.pos.ConfigurationException;
import com.retailforecast.pos.enrich.ForecastPreflight;
import com.retailforecast.pos.enrich.KafkaForecastEnrichment;
import com.retailforecast.pos.metrics.MetricsServer;
import com.retailforecast.pos.publish.EventPublisher;
import com.retailforecast.pos.publish.RegistryPreflight;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.KafkaProducer;
import org.apache.kafka.clients.producer.Producer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

/** Wires a {@link BackfillRunner} to the real broker and returns the exit code. */
@Component
public class BackfillJob {

    private static final Logger log = LoggerFactory.getLogger(BackfillJob.class);

    /** What only the forecast enrichment creates; tests count the calls. */
    interface Forecasting {

        Producer<String, GenericRecord> producer(AdapterProperties.Settings settings);

        Consumer<BooleanSupplier> preflight(AdapterProperties.Settings settings, ForecastClient client);
    }

    private static final Forecasting KAFKA = new Forecasting() {
        @Override
        public Producer<String, GenericRecord> producer(AdapterProperties.Settings settings) {
            return new KafkaProducer<>(EventPublisher.forecastProducerConfig(settings));
        }

        @Override
        public Consumer<BooleanSupplier> preflight(AdapterProperties.Settings settings, ForecastClient client) {
            return ForecastPreflight.of(settings, client)::check;
        }
    };

    private final AdapterProperties properties;
    private final Forecasting forecasting;

    @Autowired
    public BackfillJob(AdapterProperties properties) {
        this(properties, KAFKA);
    }

    BackfillJob(AdapterProperties properties, Forecasting forecasting) {
        this.properties = properties;
        this.forecasting = forecasting;
    }

    public int run(BooleanSupplier stopRequested) {
        AdapterProperties.Settings settings;
        try {
            settings = properties.validate();
        } catch (ConfigurationException e) {
            log.error("Configuration error: {}", e.getMessage());
            return 2;
        }
        log.info("Publishing to {} at {} ({} mode)", settings.topic(), settings.bootstrapServers(),
                settings.cloud() ? "cloud" : "local");
        return run(settings,
                () -> new KafkaProducer<>(EventPublisher.producerConfig(settings)),
                new RegistryPreflight(settings)::check,
                stopRequested);
    }

    /** The run with its metrics endpoint, which may outlive it; the exit code is always the run's. */
    int run(AdapterProperties.Settings settings, Supplier<Producer<String, GenericRecord>> producers,
            BackfillRunner.Preflight preflight, BooleanSupplier stopRequested) {
        AdapterProperties.Enrichment enrichment = settings.enrichment();
        try (var metrics = MetricsServer.start(settings.metricsAddress(), settings.metricsPort());
                var transport = enrichment == null ? null : new JdkHttpTransport(enrichment.endpoint())) {
            BackfillRunner runner;
            if (enrichment == null) {
                runner = new BackfillRunner(settings, producers, preflight, stopRequested, System::nanoTime,
                        Thread::sleep, metrics::watch);
            } else {
                log.info("Forecast enrichment on: publishing to {} with source {}", enrichment.topic(),
                        enrichment.endpoint().source());
                var client = new ForecastClient(transport, System::nanoTime, Thread::sleep);
                runner = new BackfillRunner(settings, producers, preflight, stopRequested, System::nanoTime,
                        Thread::sleep, metrics::watch,
                        () -> new KafkaForecastEnrichment(client, forecasting.producer(settings),
                                enrichment.topic(), enrichment.endpoint().source()),
                        forecasting.preflight(settings, client));
            }
            int exitCode = runner.run().exitCode();
            metrics.linger(settings.metricsLinger(), stopRequested, System::nanoTime, Thread::sleep);
            return exitCode;
        }
    }
}
