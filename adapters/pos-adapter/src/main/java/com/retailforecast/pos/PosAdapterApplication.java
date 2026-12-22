package com.retailforecast.pos;

import java.time.Duration;

import com.retailforecast.pos.run.BackfillJob;
import com.retailforecast.pos.run.ShutdownCoordinator;
import org.slf4j.LoggerFactory;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.EnableConfigurationProperties;

@SpringBootApplication
@EnableConfigurationProperties(AdapterProperties.class)
public class PosAdapterApplication {

    /** Below the 30 seconds a stop may take. */
    private static final Duration SHUTDOWN_LIMIT = Duration.ofSeconds(28);

    public static void main(String[] args) {
        var shutdown = new ShutdownCoordinator(Runtime.getRuntime()::halt, SHUTDOWN_LIMIT);
        shutdown.install();
        int exitCode = 1;
        try {
            exitCode = run(args, shutdown);
        } finally {
            shutdown.finished(exitCode);
        }
        System.exit(exitCode);
    }

    private static int run(String[] args, ShutdownCoordinator shutdown) {
        BackfillJob job;
        try {
            job = SpringApplication.run(PosAdapterApplication.class, args).getBean(BackfillJob.class);
        } catch (RuntimeException e) {
            LoggerFactory.getLogger(PosAdapterApplication.class).error("The application could not start: {}",
                    e.getMessage());
            return 2;
        }
        return job.run(shutdown::stopRequested);
    }
}
