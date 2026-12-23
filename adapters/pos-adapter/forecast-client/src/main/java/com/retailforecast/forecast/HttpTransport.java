package com.retailforecast.forecast;

import java.io.IOException;
import java.time.Duration;
import java.util.function.BooleanSupplier;

/** One POST to the endpoint. */
@FunctionalInterface
public interface HttpTransport {

    record Reply(int status, String body) {
    }

    /**
     * Sends the body and waits for the whole reply, at most {@code timeout}. Throws {@link InterruptedException} when
     * the thread is interrupted or {@code stopRequested} becomes true, abandoning the request.
     */
    Reply post(String body, Duration timeout, BooleanSupplier stopRequested) throws IOException, InterruptedException;
}
