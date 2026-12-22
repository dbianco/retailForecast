package com.retailforecast.pos.publish;

import java.time.Duration;

/** {@link Thread#sleep(Duration)}, replaceable in tests. */
@FunctionalInterface
public interface Sleeper {

    void sleep(Duration duration) throws InterruptedException;
}
