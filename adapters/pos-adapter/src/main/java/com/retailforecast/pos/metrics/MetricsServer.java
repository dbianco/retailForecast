package com.retailforecast.pos.metrics;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;
import java.util.function.ToLongFunction;

import com.retailforecast.pos.publish.EventPublisher;
import com.retailforecast.pos.publish.Sleeper;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import io.micrometer.core.instrument.FunctionCounter;
import io.micrometer.prometheusmetrics.PrometheusConfig;
import io.micrometer.prometheusmetrics.PrometheusMeterRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * Serves the two publish counters at {@value #PATH} and nothing else (F13). It never changes the run: a port that
 * cannot be bound only logs a warning, and the exit code stays the run's.
 */
public final class MetricsServer implements AutoCloseable {

    public static final String PATH = "/actuator/prometheus";

    private static final Logger log = LoggerFactory.getLogger(MetricsServer.class);
    private static final Duration LINGER_POLL = Duration.ofMillis(100);
    private static final String CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8";

    private final PrometheusMeterRegistry registry = new PrometheusMeterRegistry(PrometheusConfig.DEFAULT);
    private final AtomicReference<EventPublisher> publisher = new AtomicReference<>();
    private HttpServer server;

    private MetricsServer() {
        counter("retail.adapter.events.published", "Events acknowledged by the broker", EventPublisher::acknowledged);
        counter("retail.adapter.events.failed", "Events whose delivery failed", EventPublisher::failed);
    }

    /** Port 0 serves nothing. */
    public static MetricsServer start(String address, int port) {
        var metrics = new MetricsServer();
        if (port != 0) {
            metrics.listen(address, port);
        }
        return metrics;
    }

    public void watch(EventPublisher watched) {
        publisher.set(watched);
    }

    public boolean serving() {
        return server != null;
    }

    /** Keeps the endpoint up for {@code time} after the run, so that the final totals are collected. */
    public void linger(Duration time, BooleanSupplier stopRequested, LongSupplier nanos, Sleeper sleeper) {
        if (!serving() || time.isZero() || stopRequested.getAsBoolean()) {
            return;
        }
        log.info("Serving metrics for {} more seconds", time.toSeconds());
        long start = nanos.getAsLong();
        try {
            while (!stopRequested.getAsBoolean() && nanos.getAsLong() - start < time.toNanos()) {
                sleeper.sleep(LINGER_POLL);
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    @Override
    public void close() {
        if (server != null) {
            server.stop(0);
            server = null;
        }
        registry.close();
    }

    private void counter(String name, String description, ToLongFunction<EventPublisher> total) {
        FunctionCounter.builder(name, publisher, reference -> {
            EventPublisher current = reference.get();
            return current == null ? 0 : total.applyAsLong(current);
        }).description(description).register(registry);
    }

    private void listen(String address, int port) {
        try {
            HttpServer created = HttpServer.create(new InetSocketAddress(address, port), 0);
            created.createContext("/", this::answer);
            created.start();
            server = created;
            log.info("Metrics at http://{}:{}{}", address, port, PATH);
        } catch (IOException | RuntimeException e) {
            log.warn("No metrics endpoint: cannot listen on {}:{} ({})", address, port, e.getClass().getSimpleName());
        }
    }

    private void answer(HttpExchange exchange) throws IOException {
        try (exchange) {
            if (!PATH.equals(exchange.getRequestURI().getPath())) {
                exchange.sendResponseHeaders(404, -1);
                return;
            }
            byte[] body = registry.scrape().getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().set("Content-Type", CONTENT_TYPE);
            exchange.sendResponseHeaders(200, body.length);
            exchange.getResponseBody().write(body);
        }
    }
}
