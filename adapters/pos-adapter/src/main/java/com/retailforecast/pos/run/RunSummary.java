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
        int exitCode,
        Enrichment enrichment) {

    public enum Outcome {
        DONE, INTERRUPTED, FAILED
    }

    /** The counters of the forecast enrichment (F14b); the summary has none while the switch is off. */
    public record Enrichment(
            long forecastRequests,
            long eventsPublished,
            long eventsFailed,
            long notEnrichedOutOfWindow,
            long notEnrichedNoFeatures,
            long notEnrichedUnreachable,
            long notEnrichedAuth,
            long notEnrichedRejected) {

        /** Whether the run exits 1; lines outside the served window are expected and do not count. */
        public boolean failed() {
            return eventsFailed + notEnrichedNoFeatures + notEnrichedUnreachable + notEnrichedAuth
                    + notEnrichedRejected > 0;
        }
    }
}
