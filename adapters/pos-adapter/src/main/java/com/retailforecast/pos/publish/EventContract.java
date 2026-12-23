package com.retailforecast.pos.publish;

import java.io.IOException;
import java.io.InputStream;

import org.apache.avro.Schema;

/** The canonical schema, packaged from {@code contracts/events/} by the build. */
public final class EventContract {

    public static final Schema SCHEMA = load("/contracts/retail.sales.line.v1.avsc");
    /** The enriched event (F14b). */
    public static final Schema FORECAST_SCHEMA = load("/contracts/retail.sales.forecast.v1.avsc");

    private EventContract() {
    }

    private static Schema load(String resource) {
        try (InputStream in = EventContract.class.getResourceAsStream(resource)) {
            if (in == null) {
                throw new IllegalStateException("Missing resource " + resource);
            }
            return new Schema.Parser().parse(in);
        } catch (IOException e) {
            throw new IllegalStateException("Cannot read " + resource, e);
        }
    }
}
