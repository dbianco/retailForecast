package com.retailforecast.pos.run;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

import com.retailforecast.forecast.ForecastClient;
import com.retailforecast.pos.AdapterProperties;
import com.retailforecast.pos.TestSettings;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.MockProducer;
import org.apache.kafka.clients.producer.Producer;
import org.apache.kafka.common.errors.SaslAuthenticationException;
import org.apache.kafka.common.serialization.Serializer;
import org.apache.kafka.common.serialization.StringSerializer;
import org.junit.jupiter.api.Test;

class BackfillJobTest {

    private static final Serializer<GenericRecord> VALUES = (topic, record) -> new byte[0];

    @Test
    void theLingerKeepsTheExitCodeOfTheRunAndEndsOnAStop() throws IOException {
        int port;
        try (var socket = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))) {
            port = socket.getLocalPort();
        }
        var properties = TestSettings.properties(Map.of("metrics-port", String.valueOf(port),
                "metrics-linger-seconds", "3600"));
        var checks = new AtomicInteger();

        // The preflight refuses the credentials (exit 2); the stop arrives while the endpoint lingers.
        int exitCode = new BackfillJob(properties).run(properties.validate(),
                () -> new MockProducer<>(true, new StringSerializer(), VALUES),
                producer -> {
                    throw new SaslAuthenticationException("refused");
                },
                () -> checks.incrementAndGet() > 5);

        assertThat(exitCode).isEqualTo(2);
    }

    @Test
    void anUnknownValueOfTheEnrichmentSwitchIsAConfigurationError() {
        var properties = TestSettings.properties(Map.of("enrich-forecast", "yes"));

        assertThat(new BackfillJob(properties).run(() -> false)).isEqualTo(2);
    }

    /** How often a run asked for each thing that only the forecast enrichment needs. */
    private static final class CountingForecasting implements BackfillJob.Forecasting {

        final AtomicInteger producers = new AtomicInteger();
        final AtomicInteger preflights = new AtomicInteger();
        final AtomicBoolean stop = new AtomicBoolean();

        @Override
        public Producer<String, GenericRecord> producer(AdapterProperties.Settings settings) {
            producers.incrementAndGet();
            return new MockProducer<>(true, new StringSerializer(), VALUES);
        }

        @Override
        public Consumer<BooleanSupplier> preflight(AdapterProperties.Settings settings, ForecastClient client) {
            // The stop ends the run before any line, so the endpoint is never called.
            return stopRequested -> {
                preflights.incrementAndGet();
                stop.set(true);
            };
        }
    }

    private static CountingForecasting runWithSwitch(String enrich) {
        var properties = TestSettings.properties(Map.of("enrich-forecast", enrich, "metrics-port", "0",
                "from-date", "2026-11-24", "to-date", "2026-11-24",
                "forecast-endpoint-url", "http://127.0.0.1:1/invocations"));
        var forecasting = new CountingForecasting();
        var lineProducers = new AtomicInteger();

        int exitCode = new BackfillJob(properties, forecasting).run(properties.validate(), () -> {
            lineProducers.incrementAndGet();
            return new MockProducer<>(true, new StringSerializer(), VALUES);
        }, producer -> { }, forecasting.stop::get);

        assertThat(exitCode).isZero();
        assertThat(lineProducers).hasValue(1);
        return forecasting;
    }

    @Test
    void createsNoSecondProducerAndRunsNoForecastPreflightWithTheSwitchOff() {
        var forecasting = runWithSwitch("false");

        assertThat(forecasting.producers).hasValue(0);
        assertThat(forecasting.preflights).hasValue(0);
    }

    @Test
    void createsTheSecondProducerAndRunsItsPreflightWithTheSwitchOn() {
        var forecasting = runWithSwitch("true");

        assertThat(forecasting.producers).hasValue(1);
        assertThat(forecasting.preflights).hasValue(1);
    }
}
