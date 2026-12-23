package com.retailforecast.forecast;

/** What the endpoint said about a key. */
public sealed interface ForecastAnswer {

    /** Units of one product in one store for one whole day, with their range. */
    record Forecast(double forecastUnits, double p10, double p90) implements ForecastAnswer {
    }

    /** The endpoint has no forecast for this key. */
    record Refused(Reason reason) implements ForecastAnswer {

        public enum Reason {
            OUT_OF_WINDOW, NO_FEATURES
        }
    }

    /** The endpoint could not be asked. {@code status} is the HTTP status, 0 when there was no reply. */
    record Unavailable(Reason reason, int status) implements ForecastAnswer {

        public enum Reason {
            UNREACHABLE, NOT_AUTHORIZED, REJECTED
        }
    }
}
