package com.retailforecast.forecast;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

/** The real transport against a loopback server. */
class JdkHttpTransportTest {

    private final CountDownLatch release = new CountDownLatch(1);
    private final AtomicReference<String> received = new AtomicReference<>();
    private HttpServer server;

    @BeforeEach
    void start() throws IOException {
        server = HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0), 0);
        server.setExecutor(Executors.newCachedThreadPool(task -> {
            var thread = new Thread(task);
            thread.setDaemon(true);
            return thread;
        }));
        server.createContext("/invocations", exchange -> {
            received.set(exchange.getRequestHeaders().getFirst("Authorization") + " "
                    + new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            exchange.sendResponseHeaders(200, 2);
            exchange.getResponseBody().write("ok".getBytes(StandardCharsets.UTF_8));
            exchange.close();
        });
        server.createContext("/moved", exchange -> {
            exchange.getResponseHeaders().add("Location", "/invocations");
            exchange.sendResponseHeaders(307, -1);
            exchange.close();
        });
        server.createContext("/slow", exchange -> {
            try {
                release.await();
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
            exchange.close();
        });
        server.start();
    }

    @AfterEach
    void stop() {
        release.countDown();
        server.stop(0);
    }

    private JdkHttpTransport transport(String path, String token) {
        return new JdkHttpTransport(EndpointUrl.parse(
                "http://127.0.0.1:" + server.getAddress().getPort() + path, token));
    }

    @Test
    void sendsTheBodyWithTheToken() throws Exception {
        try (var transport = transport("/invocations", "tok")) {
            var reply = transport.post("{}", Duration.ofSeconds(10), () -> false);

            assertThat(reply).isEqualTo(new HttpTransport.Reply(200, "ok"));
            assertThat(received.get()).isEqualTo("Bearer tok {}");
        }
    }

    @Test
    void doesNotFollowRedirects() throws Exception {
        try (var transport = transport("/moved", null)) {
            assertThat(transport.post("{}", Duration.ofSeconds(10), () -> false).status()).isEqualTo(307);
            assertThat(received.get()).isNull();
        }
    }

    @Test
    void givesUpAfterTheTimeout() {
        try (var transport = transport("/slow", null)) {
            assertThatThrownBy(() -> transport.post("{}", Duration.ofMillis(300), () -> false))
                    .isInstanceOf(IOException.class);
        }
    }

    @Test
    void aStopEndsAnInFlightRequest() {
        long start = System.nanoTime();
        try (var transport = transport("/slow", null)) {
            assertThatThrownBy(() -> transport.post("{}", Duration.ofSeconds(60),
                    () -> System.nanoTime() - start > TimeUnit.MILLISECONDS.toNanos(300)))
                    .isInstanceOf(InterruptedException.class);
        }
        assertThat(Duration.ofNanos(System.nanoTime() - start)).isLessThan(Duration.ofSeconds(10));
    }
}
