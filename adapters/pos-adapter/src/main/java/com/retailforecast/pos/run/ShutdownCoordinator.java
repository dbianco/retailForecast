package com.retailforecast.pos.run;

import java.time.Duration;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.function.IntConsumer;

/**
 * The only JVM shutdown hook. On SIGTERM it asks the run to stop, waits for the drain and halts with the run's
 * exit code; a signal would otherwise end the JVM with 143 whatever happened to the events. Never call
 * {@code System.exit} from the hook: it deadlocks.
 */
public class ShutdownCoordinator {

    private final IntConsumer halt;
    private final Duration timeout;
    private final CountDownLatch finished = new CountDownLatch(1);
    private volatile boolean stopRequested;
    private volatile int exitCode = 1;

    public ShutdownCoordinator(IntConsumer halt, Duration timeout) {
        this.halt = halt;
        this.timeout = timeout;
    }

    public void install() {
        Runtime.getRuntime().addShutdownHook(new Thread(this::onShutdown, "shutdown"));
    }

    public boolean stopRequested() {
        return stopRequested;
    }

    public void finished(int code) {
        exitCode = code;
        finished.countDown();
    }

    void onShutdown() {
        stopRequested = true;
        int code = 1;
        try {
            if (finished.await(timeout.toMillis(), TimeUnit.MILLISECONDS)) {
                code = exitCode;
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
        System.out.flush();
        halt.accept(code);
    }
}
