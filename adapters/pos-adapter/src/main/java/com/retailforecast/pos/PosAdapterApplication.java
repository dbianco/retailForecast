package com.retailforecast.pos;

import java.nio.file.Path;
import java.time.Duration;
import java.util.concurrent.atomic.AtomicReference;

import com.retailforecast.pos.run.BackfillJob;
import com.retailforecast.pos.run.ShutdownCoordinator;
import org.slf4j.LoggerFactory;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.core.env.Environment;

@SpringBootApplication
@EnableConfigurationProperties(AdapterProperties.class)
public class PosAdapterApplication {

    /** Below the 30 seconds a stop may take. */
    private static final Duration SHUTDOWN_LIMIT = Duration.ofSeconds(28);

    public static void main(String[] args) {
        var shutdown = new ShutdownCoordinator(Runtime.getRuntime()::halt, SHUTDOWN_LIMIT);
        shutdown.install();
        // Set by bootRun only when it attaches a telemetry agent (F13b).
        boolean telemetry = Boolean.getBoolean("adapter.telemetry");
        var drainSetting = new AtomicReference<String>();
        int exitCode = 1;
        try {
            exitCode = run(args, shutdown, telemetry, drainSetting);
        } finally {
            new RunEnding(shutdown, RunEnding.drain(telemetry, drainSetting.get()), Thread::sleep).end(exitCode);
        }
        System.exit(exitCode);
    }

    private static int run(String[] args, ShutdownCoordinator shutdown, boolean telemetry,
            AtomicReference<String> drainSetting) {
        BackfillJob job;
        try {
            var context = SpringApplication.run(PosAdapterApplication.class, args);
            if (telemetry) {
                Environment environment = context.getEnvironment();
                drainSetting.set(environment.getProperty("TELEMETRY_DRAIN_SECONDS"));
                String logFile = environment.getProperty("logging.file.name");
                if (logFile != null) {
                    new LogFileRefresh(Path.of(logFile)).start();
                }
            }
            job = context.getBean(BackfillJob.class);
        } catch (RuntimeException e) {
            LoggerFactory.getLogger(PosAdapterApplication.class).error("The application could not start: {}",
                    e.getMessage());
            return 2;
        }
        return job.run(shutdown::stopRequested);
    }
}
