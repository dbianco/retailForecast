package com.retailforecast.pos.publish;

import java.time.Duration;
import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;

/** Spaces events evenly; after a pause it does not burst to catch up. A rate of 0 means unlimited. */
public class RateLimiter {

    private static final long MAX_SLEEP_NANOS = Duration.ofMillis(100).toNanos();

    private final long intervalNanos;
    private final LongSupplier nanos;
    private final Sleeper sleeper;
    private boolean started;
    private long next;

    public RateLimiter(long perSecond, LongSupplier nanos, Sleeper sleeper) {
        // Rounded up, so the configured rate is never exceeded.
        this.intervalNanos = perSecond == 0 ? 0 : Math.ceilDiv(1_000_000_000L, perSecond);
        this.nanos = nanos;
        this.sleeper = sleeper;
    }

    /** Waits for the next slot, or returns early when a stop is requested. */
    public void acquire(BooleanSupplier stopRequested) throws InterruptedException {
        if (intervalNanos == 0) {
            return;
        }
        long now = nanos.getAsLong();
        if (!started) {
            started = true;
            next = now;
        }
        while (next - now > 0 && !stopRequested.getAsBoolean()) {
            sleeper.sleep(Duration.ofNanos(Math.min(next - now, MAX_SLEEP_NANOS)));
            now = nanos.getAsLong();
        }
        next = Math.max(next, now) + intervalNanos;
    }
}
