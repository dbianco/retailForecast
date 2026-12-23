package com.retailforecast.pos;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.FileTime;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/** The modification time is renewed only when the log file grew, so that a container sees what was appended. */
class LogFileRefreshTest {

    private static final FileTime OLD = FileTime.fromMillis(1_000_000);

    @TempDir
    Path folder;

    @Test
    void renewsTheTimeOnlyAfterTheFileGrew() throws IOException {
        Path file = Files.writeString(folder.resolve("adapter.log"), "one\n");
        var refresh = new LogFileRefresh(file);

        Files.setLastModifiedTime(file, OLD);
        refresh.refresh();
        assertThat(Files.getLastModifiedTime(file)).isGreaterThan(OLD);

        Files.setLastModifiedTime(file, OLD);
        refresh.refresh();
        assertThat(Files.getLastModifiedTime(file)).isEqualTo(OLD);

        Files.writeString(file, "two\n", StandardOpenOption.APPEND);
        Files.setLastModifiedTime(file, OLD);
        refresh.refresh();
        assertThat(Files.getLastModifiedTime(file)).isGreaterThan(OLD);
    }

    @Test
    void aMissingFileIsNotAnError() {
        var refresh = new LogFileRefresh(folder.resolve("absent.log"));

        refresh.refresh();

        assertThat(folder.resolve("absent.log")).doesNotExist();
    }
}
