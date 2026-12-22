package com.retailforecast.pos.run;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.BufferedReader;
import java.io.File;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.concurrent.TimeUnit;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;

/** Starts the real application in its own JVM: the exit status is what scripts and containers see. */
class ExitStatusTest {

    @Test
    void exitsWithTwoAtOnceOnAConfigurationError() throws Exception {
        var java = Path.of(System.getProperty("java.home"), "bin", "java").toString();
        var builder = new ProcessBuilder(java, "-cp", System.getProperty("java.class.path"),
                "com.retailforecast.pos.PosAdapterApplication")
                .redirectErrorStream(true);
        builder.environment().put("ADAPTER_FROM_DATE", "2026-11-30");
        builder.environment().put("ADAPTER_TO_DATE", "2026-11-01");
        builder.environment().put("ADAPTER_ENV_FILE", "build" + File.separator + "no-such.env");

        var process = builder.start();
        var output = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8);

        assertThat(process.waitFor(20, TimeUnit.SECONDS)).isTrue();
        assertThat(process.exitValue()).as(output).isEqualTo(2);
        assertThat(output).contains("ADAPTER_FROM_DATE");
    }

    /** SIGTERM while the broker does not answer: nothing was sent, so 0, and the summary must still be logged. */
    @Test
    @Timeout(60)
    void logsTheSummaryAndExitsWithTheRunCodeOnSigterm() throws Exception {
        var java = Path.of(System.getProperty("java.home"), "bin", "java").toString();
        var builder = new ProcessBuilder(java, "-cp", System.getProperty("java.class.path"),
                "com.retailforecast.pos.PosAdapterApplication")
                .redirectErrorStream(true);
        builder.environment().put("ADAPTER_ENV_FILE", "build" + File.separator + "no-such.env");
        builder.environment().put("KAFKA_BOOTSTRAP_SERVERS", "localhost:1");

        var process = builder.start();
        var output = new StringBuilder();
        try (var reader = new BufferedReader(
                new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8))) {
            for (String line = reader.readLine(); line != null; line = reader.readLine()) {
                output.append(line).append('\n');
                if (line.contains("State: preflight")) {
                    // destroy() is SIGTERM on Linux and macOS; the handle keeps the output stream open.
                    process.toHandle().destroy();
                }
            }
        }

        assertThat(process.waitFor(30, TimeUnit.SECONDS)).isTrue();
        assertThat(output).contains("Run summary", "interrupted");
        assertThat(process.exitValue()).as(output.toString()).isZero();
    }
}
