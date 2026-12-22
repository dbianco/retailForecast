package com.retailforecast.pos.metrics;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.math.BigDecimal;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.time.Instant;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicLong;

import com.retailforecast.pos.basket.SalesLine;
import com.retailforecast.pos.publish.EventPublisher;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.MockProducer;
import org.apache.kafka.common.serialization.Serializer;
import org.apache.kafka.common.serialization.StringSerializer;
import org.junit.jupiter.api.Test;

class MetricsServerTest {

    private static final Serializer<GenericRecord> VALUES = (topic, record) -> new byte[0];
    private static final SalesLine LINE = new SalesLine("S01", "P001", "b1", 1, new BigDecimal("9.63"),
            new BigDecimal("0.0000"), Instant.parse("2026-11-30T12:00:00Z"));

    private static int freePort() throws IOException {
        try (var socket = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))) {
            return socket.getLocalPort();
        }
    }

    private static HttpResponse<String> get(int port, String path) throws Exception {
        var request = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path))
                .timeout(Duration.ofSeconds(5)).build();
        try (var client = HttpClient.newHttpClient()) {
            return client.send(request, HttpResponse.BodyHandlers.ofString());
        }
    }

    @Test
    void servesBothCountersAtZeroAndThenThePublisherTotals() throws Exception {
        int port = freePort();
        var producer = new MockProducer<String, GenericRecord>(false, new StringSerializer(), VALUES);
        var publisher = new EventPublisher(producer, "retail.sales.line.v1");

        try (var metrics = MetricsServer.start("127.0.0.1", port)) {
            assertThat(get(port, MetricsServer.PATH).body())
                    .contains("retail_adapter_events_published_total 0.0")
                    .contains("retail_adapter_events_failed_total 0.0");

            metrics.watch(publisher);
            publisher.publish(LINE);
            publisher.publish(LINE);
            publisher.publish(LINE);
            producer.completeNext();
            producer.completeNext();
            producer.errorNext(new RuntimeException("not delivered"));

            var response = get(port, MetricsServer.PATH);
            assertThat(response.statusCode()).isEqualTo(200);
            assertThat(response.body())
                    .contains("retail_adapter_events_published_total 2.0")
                    .contains("retail_adapter_events_failed_total 1.0");
            // Only the two counters: no setting, credential or JVM detail can be in the body.
            assertThat(response.body().lines().filter(line -> !line.startsWith("#") && !line.isBlank()))
                    .hasSize(2)
                    .allMatch(line -> line.startsWith("retail_adapter_events_"));
        }
    }

    @Test
    void answersNotFoundForAnyOtherPath() throws Exception {
        int port = freePort();

        try (var metrics = MetricsServer.start("127.0.0.1", port)) {
            for (String path : new String[] {"/", "/actuator", "/actuator/env", MetricsServer.PATH + "x"}) {
                assertThat(get(port, path).statusCode()).as(path).isEqualTo(404);
            }
        }
    }

    @Test
    void onlyWarnsWhenThePortIsTaken() throws Exception {
        try (var taken = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"));
                var metrics = MetricsServer.start("127.0.0.1", taken.getLocalPort())) {
            assertThat(metrics.serving()).isFalse();
        }
    }

    @Test
    void servesNothingOnPortZero() {
        try (var metrics = MetricsServer.start("127.0.0.1", 0)) {
            assertThat(metrics.serving()).isFalse();
            var sleeps = new AtomicLong();
            metrics.linger(Duration.ofHours(1), () -> false, System::nanoTime, d -> sleeps.incrementAndGet());
            assertThat(sleeps).hasValue(0);
        }
    }

    @Test
    void lingersUntilTheTimeIsOver() throws Exception {
        var nanos = new AtomicLong();

        try (var metrics = MetricsServer.start("127.0.0.1", freePort())) {
            metrics.linger(Duration.ofSeconds(2), () -> false, nanos::get, d -> nanos.addAndGet(d.toNanos()));
        }

        assertThat(nanos).hasValue(Duration.ofSeconds(2).toNanos());
    }

    @Test
    void aStopRequestEndsTheLinger() throws Exception {
        var stop = new AtomicBoolean();
        var sleeps = new AtomicLong();

        try (var metrics = MetricsServer.start("127.0.0.1", freePort())) {
            metrics.linger(Duration.ofHours(1), stop::get, System::nanoTime, d -> {
                sleeps.incrementAndGet();
                stop.set(true);
            });
        }

        assertThat(sleeps).hasValue(1);
    }
}
