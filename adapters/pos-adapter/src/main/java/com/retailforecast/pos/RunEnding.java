package com.retailforecast.pos;

import java.time.Duration;

import com.retailforecast.pos.publish.Sleeper;
import com.retailforecast.pos.run.ShutdownCoordinator;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

/**
 * The end of a run (F13b). With telemetry on, a normal end waits a little so that the agent sends its last spans: the
 * coordinator's hook halts the JVM and would cut that off. The exit code is handed over first, so a signal during the
 * wait halts at once with the run's code. A stopped run gets no wait.
 */
public final class RunEnding {

    private static final Logger log = LoggerFactory.getLogger(RunEnding.class);
    private static final long DEFAULT_SECONDS = 3;
    private static final long MAXIMUM_SECONDS = 5;

    private final ShutdownCoordinator shutdown;
    private final Duration drain;
    private final Sleeper sleeper;

    public RunEnding(ShutdownCoordinator shutdown, Duration drain, Sleeper sleeper) {
        this.shutdown = shutdown;
        this.drain = drain;
        this.sleeper = sleeper;
    }

    /** {@code setting} is {@code TELEMETRY_DRAIN_SECONDS}; a value that is not a number of seconds means the default. */
    public static Duration drain(boolean telemetry, String setting) {
        if (!telemetry) {
            return Duration.ZERO;
        }
        long seconds = DEFAULT_SECONDS;
        if (setting != null && setting.strip().matches("\\d{1,9}")) {
            seconds = Math.min(Long.parseLong(setting.strip()), MAXIMUM_SECONDS);
        }
        return Duration.ofSeconds(seconds);
    }

    public void end(int exitCode) {
        boolean wait = !drain.isZero();
        if (wait && shutdown.stopRequested()) {
            log.warn("Stop requested: not waiting for telemetry, spans not yet sent may be lost");
            wait = false;
        }
        shutdown.finished(exitCode);
        if (wait) {
            try {
                sleeper.sleep(drain);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }
    }
}
