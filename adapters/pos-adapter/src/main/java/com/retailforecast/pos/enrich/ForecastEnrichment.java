package com.retailforecast.pos.enrich;

import java.time.Duration;
import java.util.List;
import java.util.Optional;
import java.util.function.BooleanSupplier;

import com.retailforecast.pos.basket.SalesLine;
import com.retailforecast.pos.run.RunSummary;

/** What the run does beside the line events (F14b). {@link #NONE}, the switch off, does nothing at all. */
public interface ForecastEnrichment {

    ForecastEnrichment NONE = new ForecastEnrichment() {
    };

    /** Asks for the forecasts of one day's lines, before the first of them is published. */
    default void lookUpDay(List<SalesLine> dayLines, BooleanSupplier stopRequested) {
    }

    /** Called after the line's own event was sent. Never throws for a failure of the second topic. */
    default void publish(SalesLine line) {
    }

    /** Accepted by the second producer and neither acknowledged nor failed. */
    default long outstanding() {
        return 0;
    }

    default Optional<Exception> firstError() {
        return Optional.empty();
    }

    default void close(Duration timeout) {
    }

    /** Empty while the switch is off. */
    default Optional<RunSummary.Enrichment> counts() {
        return Optional.empty();
    }
}
