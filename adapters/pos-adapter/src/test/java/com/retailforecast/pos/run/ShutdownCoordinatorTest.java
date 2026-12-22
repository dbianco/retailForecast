package com.retailforecast.pos.run;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Duration;
import java.util.ArrayList;
import java.util.List;

import org.junit.jupiter.api.Test;

class ShutdownCoordinatorTest {

    private final List<Integer> halted = new ArrayList<>();

    @Test
    void haltsWithTheRunnerExitCodeAfterItFinishes() throws InterruptedException {
        var coordinator = new ShutdownCoordinator(halted::add, Duration.ofSeconds(10));
        var hook = new Thread(coordinator::onShutdown);
        hook.start();
        while (!coordinator.stopRequested()) {
            Thread.onSpinWait();
        }
        assertThat(halted).isEmpty();

        coordinator.finished(0);
        hook.join(5_000);

        assertThat(halted).containsExactly(0);
    }

    @Test
    void keepsTheCodeOfARunThatAlreadyFinished() {
        var coordinator = new ShutdownCoordinator(halted::add, Duration.ofSeconds(10));
        coordinator.finished(2);

        coordinator.onShutdown();

        assertThat(halted).containsExactly(2);
    }

    @Test
    void haltsWithOneWhenTheRunnerDoesNotFinishInTime() {
        var coordinator = new ShutdownCoordinator(halted::add, Duration.ofMillis(20));

        coordinator.onShutdown();

        assertThat(halted).containsExactly(1);
    }
}
