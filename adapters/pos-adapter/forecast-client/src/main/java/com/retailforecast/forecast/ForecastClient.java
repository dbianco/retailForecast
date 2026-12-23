package com.retailforecast.forecast;

import java.io.IOException;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.retailforecast.forecast.ForecastAnswer.Forecast;
import com.retailforecast.forecast.ForecastAnswer.Refused;
import com.retailforecast.forecast.ForecastAnswer.Unavailable;

/**
 * Asks the F14 endpoint for forecasts: batches of one date, a 24 hour cache of forecasts and refusals, bounded retries.
 * After one call ends unavailable it stops calling for good; cached answers are still given. Not thread safe.
 */
public class ForecastClient {

    static final int BATCH_SIZE = 100;
    private static final Duration CACHE_TIME = Duration.ofHours(24);
    private static final Duration REQUEST_TIMEOUT = Duration.ofSeconds(60);
    private static final Duration RETRY_BUDGET = Duration.ofSeconds(180);
    private static final Duration LONGEST_PAUSE = Duration.ofSeconds(16);
    private static final Duration STOP_POLL = Duration.ofMillis(100);
    private static final String OUT_OF_HORIZON = "feature date out of horizon";
    private static final String NO_FEATURES = "no features for store_id, product_id, sale_date";
    private static final ObjectMapper MAPPER = new ObjectMapper();

    private record Cached(ForecastAnswer answer, long storedAt) {
    }

    private final HttpTransport transport;
    private final LongSupplier nanos;
    private final Pause pause;
    private final Map<ForecastKey, Cached> cache = new HashMap<>();
    /** Dates the endpoint refused as outside its window, with the time of the refusal. */
    private final Map<String, Long> outOfWindow = new HashMap<>();
    private Unavailable open;
    private long requests;

    public ForecastClient(HttpTransport transport, LongSupplier nanos, Pause pause) {
        this.transport = transport;
        this.nanos = nanos;
        this.pause = pause;
    }

    /** HTTP requests sent so far, retries included. */
    public long requests() {
        return requests;
    }

    /** An answer for every key, except the keys still unsettled when a stop arrives: they are absent. */
    public Map<ForecastKey, ForecastAnswer> lookup(Collection<ForecastKey> keys, BooleanSupplier stopRequested) {
        Map<ForecastKey, ForecastAnswer> answers = new LinkedHashMap<>();
        Map<String, List<ForecastKey>> unknownByDate = new LinkedHashMap<>();
        for (ForecastKey key : new LinkedHashSet<>(keys)) {
            ForecastAnswer known = cached(key);
            if (known != null) {
                answers.put(key, known);
            } else {
                unknownByDate.computeIfAbsent(key.saleDate(), date -> new ArrayList<>()).add(key);
            }
        }
        try {
            for (List<ForecastKey> sameDate : unknownByDate.values()) {
                for (int from = 0; from < sameDate.size(); from += BATCH_SIZE) {
                    ask(sameDate.subList(from, Math.min(from + BATCH_SIZE, sameDate.size())), answers, stopRequested);
                }
            }
        } catch (InterruptedException e) {
            // A stop: what is left stays unsettled. A real interrupt is passed on to the caller.
            if (!stopRequested.getAsBoolean()) {
                Thread.currentThread().interrupt();
            }
        }
        return answers;
    }

    private ForecastAnswer cached(ForecastKey key) {
        Long refusedAt = outOfWindow.get(key.saleDate());
        if (refusedAt != null && fresh(refusedAt)) {
            return new Refused(Refused.Reason.OUT_OF_WINDOW);
        }
        Cached entry = cache.get(key);
        return entry != null && fresh(entry.storedAt()) ? entry.answer() : null;
    }

    private boolean fresh(long storedAt) {
        return nanos.getAsLong() - storedAt < CACHE_TIME.toNanos();
    }

    private void ask(List<ForecastKey> batch, Map<ForecastKey, ForecastAnswer> answers,
            BooleanSupplier stopRequested) throws InterruptedException {
        if (cached(batch.getFirst()) instanceof Refused refused && refused.reason() == Refused.Reason.OUT_OF_WINDOW) {
            batch.forEach(key -> answers.put(key, refused));
            return;
        }
        if (open != null) {
            batch.forEach(key -> answers.put(key, open));
            return;
        }
        HttpTransport.Reply reply = post(body(batch), stopRequested);
        if (reply == null) {
            batch.forEach(key -> answers.put(key, open));
        } else if (reply.status() == 200 && forecasts(reply.body(), batch.size()) instanceof List<Forecast> found) {
            for (int i = 0; i < batch.size(); i++) {
                store(batch.get(i), found.get(i), answers);
            }
        } else if (reply.status() == 400 && reply.body().contains(OUT_OF_HORIZON)) {
            outOfWindow.put(batch.getFirst().saleDate(), nanos.getAsLong());
            batch.forEach(key -> answers.put(key, new Refused(Refused.Reason.OUT_OF_WINDOW)));
        } else if (reply.status() == 400 && reply.body().contains(NO_FEATURES)) {
            if (batch.size() == 1) {
                store(batch.getFirst(), new Refused(Refused.Reason.NO_FEATURES), answers);
            } else {
                int half = batch.size() / 2;
                ask(batch.subList(0, half), answers, stopRequested);
                ask(batch.subList(half, batch.size()), answers, stopRequested);
            }
        } else {
            boolean auth = reply.status() == 401 || reply.status() == 403;
            open = new Unavailable(auth ? Unavailable.Reason.NOT_AUTHORIZED : Unavailable.Reason.REJECTED,
                    reply.status());
            batch.forEach(key -> answers.put(key, open));
        }
    }

    private void store(ForecastKey key, ForecastAnswer answer, Map<ForecastKey, ForecastAnswer> answers) {
        cache.put(key, new Cached(answer, nanos.getAsLong()));
        answers.put(key, answer);
    }

    /** The first reply that is not temporary; null, with the client open, when the retry budget is spent. */
    private HttpTransport.Reply post(String body, BooleanSupplier stopRequested) throws InterruptedException {
        long start = nanos.getAsLong();
        Duration next = Duration.ofSeconds(1);
        while (true) {
            if (stopRequested.getAsBoolean()) {
                throw new InterruptedException("stop requested");
            }
            Duration left = RETRY_BUDGET.minusNanos(nanos.getAsLong() - start);
            int status = 0;
            requests++;
            try {
                var reply = transport.post(body, left.compareTo(REQUEST_TIMEOUT) < 0 ? left : REQUEST_TIMEOUT,
                        stopRequested);
                status = reply.status();
                if (status != 408 && status != 429 && status < 500) {
                    return reply;
                }
            } catch (IOException e) {
                // No reply: temporary.
            }
            if (RETRY_BUDGET.minusNanos(nanos.getAsLong() - start).compareTo(next) <= 0) {
                open = new Unavailable(Unavailable.Reason.UNREACHABLE, status);
                return null;
            }
            waitFor(next, stopRequested);
            next = next.multipliedBy(2).compareTo(LONGEST_PAUSE) < 0 ? next.multipliedBy(2) : LONGEST_PAUSE;
        }
    }

    private void waitFor(Duration duration, BooleanSupplier stopRequested) throws InterruptedException {
        long end = nanos.getAsLong() + duration.toNanos();
        for (long left = duration.toNanos(); left > 0; left = end - nanos.getAsLong()) {
            if (stopRequested.getAsBoolean()) {
                throw new InterruptedException("stop requested");
            }
            pause.sleep(Duration.ofNanos(Math.min(left, STOP_POLL.toNanos())));
        }
    }

    private static String body(List<ForecastKey> batch) {
        ObjectNode root = MAPPER.createObjectNode();
        ArrayNode records = root.putArray("dataframe_records");
        for (ForecastKey key : batch) {
            records.addObject().put("store_id", key.storeId()).put("product_id", key.productId())
                    .put("sale_date", key.saleDate());
        }
        return root.toString();
    }

    /** The predictions in request order, or null when the reply is not the one the contract promises. */
    private static List<Forecast> forecasts(String body, int expected) {
        JsonNode predictions;
        try {
            predictions = MAPPER.readTree(body).path("predictions");
        } catch (JsonProcessingException e) {
            return null;
        }
        if (!predictions.isArray() || predictions.size() != expected) {
            return null;
        }
        List<Forecast> found = new ArrayList<>(expected);
        for (JsonNode prediction : predictions) {
            JsonNode units = prediction.path("forecast_units");
            JsonNode low = prediction.path("p10");
            JsonNode high = prediction.path("p90");
            if (!units.isNumber() || !low.isNumber() || !high.isNumber()) {
                return null;
            }
            found.add(new Forecast(units.asDouble(), low.asDouble(), high.asDouble()));
        }
        return found;
    }
}
