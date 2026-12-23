package com.retailforecast.forecast;

import java.time.Duration;

/** {@link Thread#sleep(Duration)}, replaceable in tests. */
@FunctionalInterface
public interface Pause {

    void sleep(Duration duration) throws InterruptedException;
}
