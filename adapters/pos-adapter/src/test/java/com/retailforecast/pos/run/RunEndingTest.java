package com.retailforecast.pos.run;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;

import ch.qos.logback.classic.Logger;
import ch.qos.logback.classic.spi.ILoggingEvent;
import ch.qos.logback.core.read.ListAppender;
import com.retailforecast.pos.RunEnding;
import org.junit.jupiter.api.Test;
import org.slf4j.LoggerFactory;

class RunEndingTest {

    private static final Duration LIMIT = Duration.ofSeconds(5);
    private final List<String> events = new ArrayList<>();

    private ShutdownCoordinator coordinator(AtomicReference<Integer> halted) {
        return new ShutdownCoordinator(halted::set, LIMIT) {
            @Override
            public void finished(int code) {
                events.add("finished " + code);
                super.finished(code);
            }
        };
    }

    private RunEnding ending(ShutdownCoordinator coordinator, Duration drain) {
        return new RunEnding(coordinator, drain, duration -> events.add("sleep " + duration.toSeconds()));
    }

    @Test
    void theDrainIsZeroWhenTelemetryIsOff() {
        assertThat(RunEnding.drain(false, "4")).isZero();
    }

    @Test
    void theDrainIsThreeSecondsByDefaultAndAtMostFive() {
        assertThat(RunEnding.drain(true, null)).isEqualTo(Duration.ofSeconds(3));
        assertThat(RunEnding.drain(true, "  ")).isEqualTo(Duration.ofSeconds(3));
        assertThat(RunEnding.drain(true, "4")).isEqualTo(Duration.ofSeconds(4));
        assertThat(RunEnding.drain(true, "600")).isEqualTo(Duration.ofSeconds(5));
        assertThat(RunEnding.drain(true, "0")).isZero();
        assertThat(RunEnding.drain(true, "-2")).isEqualTo(Duration.ofSeconds(3));
        assertThat(RunEnding.drain(true, "soon")).isEqualTo(Duration.ofSeconds(3));
    }

    @Test
    void theExitCodeIsHandedOverBeforeTheWait() {
        ending(coordinator(new AtomicReference<>()), Duration.ofSeconds(3)).end(0);

        assertThat(events).containsExactly("finished 0", "sleep 3");
    }

    @Test
    void thereIsNoWaitWithoutTelemetry() {
        ending(coordinator(new AtomicReference<>()), Duration.ZERO).end(1);

        assertThat(events).containsExactly("finished 1");
    }

    @Test
    void afterAStopRequestThereIsNoWaitAndOneWarningBeforeFinishing() throws InterruptedException {
        var halted = new AtomicReference<Integer>();
        var coordinator = coordinator(halted);
        var appender = new ListAppender<ILoggingEvent>() {
            @Override
            protected void append(ILoggingEvent event) {
                events.add(event.getLevel() + " " + event.getFormattedMessage());
            }
        };
        appender.start();
        var logger = (Logger) LoggerFactory.getLogger(RunEnding.class);
        logger.addAppender(appender);
        try {
            var signal = new Thread(coordinator::onShutdown);
            signal.start();
            while (!coordinator.stopRequested()) {
                Thread.sleep(5);
            }

            // The run finishes late, within the limit: the process halts with the run's code.
            Thread.sleep(200);
            ending(coordinator, Duration.ofSeconds(3)).end(0);
            signal.join(LIMIT.toMillis());
        } finally {
            logger.detachAppender(appender);
        }

        assertThat(events).hasSize(2);
        assertThat(events.get(0)).startsWith("WARN").contains("spans");
        assertThat(events.get(1)).isEqualTo("finished 0");
        assertThat(halted.get()).isZero();
    }
}
