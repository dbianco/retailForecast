package com.retailforecast.pos.publish;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.concurrent.atomic.AtomicLong;

import org.junit.jupiter.api.Test;

class RateLimiterTest {

    private final AtomicLong nanos = new AtomicLong();

    private RateLimiter limiter(long perSecond) {
        return new RateLimiter(perSecond, nanos::get, duration -> nanos.addAndGet(duration.toNanos()));
    }

    @Test
    void neverExceedsTheRate() throws InterruptedException {
        var limiter = limiter(100);

        for (int i = 0; i < 201; i++) {
            limiter.acquire(() -> false);
        }

        assertThat(nanos.get()).isEqualTo(2_000_000_000L);
    }

    @Test
    void doesNotBurstAfterAPause() throws InterruptedException {
        var limiter = limiter(100);
        limiter.acquire(() -> false);
        nanos.addAndGet(5_000_000_000L);
        long resumed = nanos.get();

        limiter.acquire(() -> false);
        limiter.acquire(() -> false);

        assertThat(nanos.get() - resumed).isEqualTo(10_000_000L);
    }

    @Test
    void meansUnlimitedWhenZero() throws InterruptedException {
        var limiter = limiter(0);

        for (int i = 0; i < 1000; i++) {
            limiter.acquire(() -> false);
        }

        assertThat(nanos.get()).isZero();
    }

    @Test
    void stopsWaitingWhenAStopIsRequested() throws InterruptedException {
        var limiter = limiter(1);
        limiter.acquire(() -> false);

        limiter.acquire(() -> nanos.get() >= 200_000_000L);

        assertThat(nanos.get()).isLessThan(1_000_000_000L);
    }
}
