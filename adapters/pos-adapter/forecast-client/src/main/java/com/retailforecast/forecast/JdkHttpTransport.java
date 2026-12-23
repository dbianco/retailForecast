package com.retailforecast.forecast;

import java.io.IOException;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.time.Duration;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.function.BooleanSupplier;

/** {@code java.net.http}: redirects are never followed, and a stop is seen within 100 ms. */
public class JdkHttpTransport implements HttpTransport, AutoCloseable {

    private static final long POLL_MILLIS = 100;

    private final EndpointUrl endpoint;
    private final HttpClient client = HttpClient.newBuilder()
            .version(HttpClient.Version.HTTP_1_1)
            .followRedirects(HttpClient.Redirect.NEVER)
            .connectTimeout(Duration.ofSeconds(10))
            .build();

    public JdkHttpTransport(EndpointUrl endpoint) {
        this.endpoint = endpoint;
    }

    @Override
    public Reply post(String body, Duration timeout, BooleanSupplier stopRequested)
            throws IOException, InterruptedException {
        var request = HttpRequest.newBuilder(endpoint.uri())
                .timeout(timeout)
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(body));
        if (endpoint.token() != null) {
            request.header("Authorization", "Bearer " + endpoint.token());
        }
        CompletableFuture<HttpResponse<String>> pending =
                client.sendAsync(request.build(), HttpResponse.BodyHandlers.ofString());
        long deadline = System.nanoTime() + timeout.toNanos();
        try {
            while (true) {
                if (stopRequested.getAsBoolean()) {
                    throw new InterruptedException("stop requested");
                }
                try {
                    var response = pending.get(POLL_MILLIS, TimeUnit.MILLISECONDS);
                    return new Reply(response.statusCode(), response.body());
                } catch (TimeoutException e) {
                    // The request's own timeout ends at the headers; this one also covers the body.
                    if (System.nanoTime() - deadline > 0) {
                        throw new HttpTimeoutException("no reply in time");
                    }
                }
            }
        } catch (ExecutionException e) {
            if (e.getCause() instanceof IOException io) {
                throw io;
            }
            throw new IOException("the request failed", e.getCause());
        } finally {
            pending.cancel(true);
        }
    }

    @Override
    public void close() {
        client.shutdownNow();
    }
}
