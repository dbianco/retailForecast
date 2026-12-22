package com.retailforecast.pos.run;

import java.time.LocalDate;

/** The last line of a run. {@code lastDateCompleted} is the newest day with every event acknowledged. */
public record RunSummary(
        long rowsRead,
        long skippedNoStore,
        long skippedNegativeUnits,
        long zeroUnits,
        long eventsPublished,
        long eventsFailed,
        LocalDate lastDateCompleted,
        long durationMs,
        Outcome outcome,
        int exitCode) {

    public enum Outcome {
        DONE, INTERRUPTED, FAILED
    }
}
