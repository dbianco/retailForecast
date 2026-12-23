package com.retailforecast.pos;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.FileTime;
import java.time.Instant;

/**
 * Makes appended log records visible to the collector's container while the adapter still has the file open (F13b).
 * Docker Desktop on macOS shows a container the old size of a bind-mounted file until the writer closes it or the file's
 * attributes change, so this renews the modification time after the file grew. On other systems it changes nothing.
 */
final class LogFileRefresh {

    private static final long PERIOD_MS = 1_000;

    private final Path file;
    private long seenSize;

    LogFileRefresh(Path file) {
        this.file = file;
    }

    /** A daemon thread: it never delays the end of a run, and the close at exit shows what is left. */
    void start() {
        var thread = new Thread(() -> {
            try {
                while (true) {
                    refresh();
                    Thread.sleep(PERIOD_MS);
                }
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }, "log-file-refresh");
        thread.setDaemon(true);
        thread.start();
    }

    void refresh() {
        try {
            long size = Files.size(file);
            if (size != seenSize) {
                Files.setLastModifiedTime(file, FileTime.from(Instant.now()));
                seenSize = size;
            }
        } catch (IOException e) {
            // No file yet, or it cannot be touched: the records still arrive when the run ends.
        }
    }
}
