package com.retailforecast.pos.enrich;

import java.io.IOException;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.BooleanSupplier;
import java.util.function.Function;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.retailforecast.forecast.ForecastClient;
import com.retailforecast.forecast.HttpTransport;

/** A transport that answers like the endpoint, and a client over it whose clock only moves in pauses. */
public class FakeEndpoint implements HttpTransport {

    private static final ObjectMapper MAPPER = new ObjectMapper();

    public final List<JsonNode> requests = new ArrayList<>();
    /** Null answers every record; otherwise the reply to give for the records. */
    public Function<JsonNode, Reply> reply;
    public boolean unreachable;
    private final AtomicLong nanos = new AtomicLong();

    public ForecastClient client() {
        return new ForecastClient(this, nanos::get, duration -> nanos.addAndGet(duration.toNanos()));
    }

    @Override
    public Reply post(String body, Duration timeout, BooleanSupplier stopRequested) throws IOException {
        try {
            JsonNode records = MAPPER.readTree(body).get("dataframe_records");
            requests.add(records);
            if (unreachable) {
                throw new IOException("connection refused");
            }
            if (reply != null) {
                return reply.apply(records);
            }
            var predictions = MAPPER.createObjectNode();
            var list = predictions.putArray("predictions");
            records.forEach(record -> list.addObject().put("forecast_units", 12.3).put("p10", 7.0).put("p90", 18.5));
            return new Reply(200, predictions.toString());
        } catch (JsonProcessingException e) {
            throw new AssertionError(e);
        }
    }
}
