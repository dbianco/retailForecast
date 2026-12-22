package com.retailforecast.pos.run;

import java.util.function.BooleanSupplier;

import com.retailforecast.pos.AdapterProperties;
import com.retailforecast.pos.ConfigurationException;
import com.retailforecast.pos.publish.EventPublisher;
import com.retailforecast.pos.publish.RegistryPreflight;
import org.apache.kafka.clients.producer.KafkaProducer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

/** Wires a {@link BackfillRunner} to the real broker and returns the exit code. */
@Component
public class BackfillJob {

    private static final Logger log = LoggerFactory.getLogger(BackfillJob.class);

    private final AdapterProperties properties;

    public BackfillJob(AdapterProperties properties) {
        this.properties = properties;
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
        return new BackfillRunner(settings,
                () -> new KafkaProducer<>(EventPublisher.producerConfig(settings)),
                new RegistryPreflight(settings)::check,
                stopRequested, System::nanoTime, Thread::sleep)
                .run()
                .exitCode();
    }
}
