package com.retailforecast.forecast;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.Function;
import java.util.stream.IntStream;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.retailforecast.forecast.ForecastAnswer.Forecast;
import com.retailforecast.forecast.ForecastAnswer.Refused;
import com.retailforecast.forecast.ForecastAnswer.Unavailable;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.ValueSource;

class ForecastClientTest {

    private static final ObjectMapper MAPPER = new ObjectMapper();
    private static final String DAY = "2026-12-05";

    private final AtomicLong nanos = new AtomicLong();
    private final AtomicBoolean stop = new AtomicBoolean();
    private final List<JsonNode> requests = new ArrayList<>();
    /** When each request was sent: the fake clock only moves in pauses. */
    private final List<Long> sentAt = new ArrayList<>();
    /** What the fake endpoint does with the records of a request. */
    private Function<JsonNode, HttpTransport.Reply> endpoint = ForecastClientTest::answer;
    private IOException failure;

    private final ForecastClient client = new ForecastClient((body, timeout, stopRequested) -> {
        try {
            JsonNode records = MAPPER.readTree(body).get("dataframe_records");
            requests.add(records);
            sentAt.add(nanos.get());
            if (failure != null) {
                throw failure;
            }
            return endpoint.apply(records);
        } catch (com.fasterxml.jackson.core.JsonProcessingException e) {
            throw new AssertionError(e);
        }
    }, nanos::get, duration -> nanos.addAndGet(duration.toNanos()));

    private List<Long> pausesInSeconds() {
        return IntStream.range(1, sentAt.size())
                .mapToObj(i -> Duration.ofNanos(sentAt.get(i) - sentAt.get(i - 1)).toSeconds())
                .toList();
    }

    private static HttpTransport.Reply answer(JsonNode records) {
        var predictions = new ArrayList<String>();
        for (JsonNode record : records) {
            int units = Integer.parseInt(record.get("product_id").asText().substring(1));
            predictions.add("{\"forecast_units\": %d.0, \"p10\": 0.5, \"p90\": 999.0}".formatted(units));
        }
        return new HttpTransport.Reply(200, "{\"predictions\": [" + String.join(",", predictions) + "]}");
    }

    private static HttpTransport.Reply refusal(String message) {
        return new HttpTransport.Reply(400,
                "{\"error_code\": \"INVALID_PARAMETER_VALUE\", \"message\": \"" + message + "\"}");
    }

    private static List<ForecastKey> keys(String day, int from, int count) {
        return IntStream.range(from, from + count).mapToObj(i -> new ForecastKey("S01", "P" + i, day)).toList();
    }

    private java.util.Map<ForecastKey, ForecastAnswer> lookup(List<ForecastKey> keys) {
        return client.lookup(keys, stop::get);
    }

    @Test
    void asksOneDateAndAtMostAHundredKeysAtATime() {
        var keys = new ArrayList<>(keys("2026-12-05", 0, 150));
        keys.addAll(keys("2026-12-06", 0, 3));

        var answers = lookup(keys);

        assertThat(requests).extracting(JsonNode::size).containsExactly(100, 50, 3);
        for (JsonNode request : requests) {
            assertThat(request).extracting(r -> r.get("sale_date").asText()).containsOnly(
                    request.get(0).get("sale_date").asText());
        }
        assertThat(requests.getFirst().get(0).properties()).extracting(java.util.Map.Entry::getKey)
                .containsExactly("store_id", "product_id", "sale_date");
        assertThat(answers).hasSize(153);
        assertThat(answers.get(keys.get(7))).isEqualTo(new Forecast(7.0, 0.5, 999.0));
        assertThat(client.requests()).isEqualTo(3);
    }

    @Test
    void doesNotAskForDuplicateOrCachedKeysForTwentyFourHours() {
        var key = new ForecastKey("S01", "P1", DAY);
        lookup(List.of(key, key));
        lookup(List.of(key));
        nanos.addAndGet(Duration.ofHours(24).toNanos() - 1);
        lookup(List.of(key));
        assertThat(requests).hasSize(1);
        assertThat(requests.getFirst()).hasSize(1);

        nanos.addAndGet(1);
        lookup(List.of(key));
        assertThat(requests).hasSize(2);
    }

    @Test
    void aHorizonRefusalSettlesTheWholeDate() {
        endpoint = records -> refusal("feature date out of horizon: x is not in a to b");

        var answers = lookup(keys(DAY, 0, 250));
        var later = lookup(keys(DAY, 500, 2));

        assertThat(requests).hasSize(1);
        assertThat(answers).hasSize(250);
        assertThat(answers.values()).containsOnly(new Refused(Refused.Reason.OUT_OF_WINDOW));
        assertThat(later.values()).containsOnly(new Refused(Refused.Reason.OUT_OF_WINDOW));
    }

    @Test
    void isolatesAKeyWithoutFeaturesByHalving() {
        endpoint = records -> {
            for (JsonNode record : records) {
                if (record.get("product_id").asText().equals("P5")) {
                    return refusal("no features for store_id, product_id, sale_date: S01, P5, " + DAY);
                }
            }
            return answer(records);
        };
        var keys = keys(DAY, 0, 8);

        var answers = lookup(keys);

        assertThat(answers.get(keys.get(5))).isEqualTo(new Refused(Refused.Reason.NO_FEATURES));
        assertThat(answers.values()).filteredOn(a -> a instanceof Forecast).hasSize(7);
        assertThat(requests).extracting(JsonNode::size).containsExactly(8, 4, 4, 2, 1, 1, 2);
        lookup(keys);
        assertThat(requests).hasSize(7);
    }

    @ParameterizedTest
    @CsvSource(delimiter = '|', value = {
            "400 | {\"message\": \"feature schema differs from training: missing lag_28\"}",
            "404 | nothing here",
            "200 | not json",
            "200 | {\"predictions\": []}",
            "200 | {\"predictions\": [{\"forecast_units\": 1.0, \"p10\": 0.0}]}",
            "200 | {\"predictions\": [{\"forecast_units\": \"1\", \"p10\": 0, \"p90\": 2}]}",
            "307 | moved",
    })
    void rejectsAnyOtherReplyAndStopsAsking(int status, String body) {
        endpoint = records -> new HttpTransport.Reply(status, body);

        var answers = lookup(keys(DAY, 0, 150));
        endpoint = ForecastClientTest::answer;
        var later = lookup(keys("2026-12-06", 0, 1));

        var rejected = new Unavailable(Unavailable.Reason.REJECTED, status);
        assertThat(answers).hasSize(150);
        assertThat(answers.values()).containsOnly(rejected);
        assertThat(later.values()).containsOnly(rejected);
        assertThat(requests).hasSize(1);
        assertThat(nanos).hasValue(0);
    }

    @ParameterizedTest
    @ValueSource(ints = {401, 403})
    void aRefusedTokenIsNotRetried(int status) {
        endpoint = records -> new HttpTransport.Reply(status, "no");

        var answers = lookup(keys(DAY, 0, 1));

        assertThat(answers.values()).containsOnly(new Unavailable(Unavailable.Reason.NOT_AUTHORIZED, status));
        assertThat(requests).hasSize(1);
        assertThat(nanos).hasValue(0);
    }

    @ParameterizedTest
    @ValueSource(ints = {408, 429, 500, 503})
    void retriesATemporaryStatusWithinTheBudget(int status) {
        endpoint = records -> new HttpTransport.Reply(status, "later");

        var answers = lookup(keys(DAY, 0, 150));

        assertThat(answers.values()).containsOnly(new Unavailable(Unavailable.Reason.UNREACHABLE, status));
        assertThat(pausesInSeconds()).startsWith(1L, 2L, 4L, 8L, 16L, 16L);
        assertThat(Duration.ofNanos(nanos.get())).isBetween(Duration.ofSeconds(160), Duration.ofSeconds(180));
        assertThat(client.requests()).isEqualTo(requests.size());
    }

    @Test
    void retriesAConnectionErrorAndRecovers() {
        failure = new IOException("refused");
        endpoint = ForecastClientTest::answer;
        var recovering = new ForecastClient((body, timeout, stopRequested) -> {
            if (nanos.get() < Duration.ofSeconds(3).toNanos()) {
                throw new java.net.http.HttpTimeoutException("slow");
            }
            return new HttpTransport.Reply(200, "{\"predictions\": [{\"forecast_units\": 1, \"p10\": 1, \"p90\": 1}]}");
        }, nanos::get, duration -> nanos.addAndGet(duration.toNanos()));

        var key = new ForecastKey("S01", "P1", DAY);

        assertThat(recovering.lookup(List.of(key), stop::get)).containsEntry(key, new Forecast(1, 1, 1));
        assertThat(recovering.requests()).isEqualTo(3);
    }

    @Test
    void givesNoAttemptMoreThanWhatIsLeftOfTheBudget() {
        var timeouts = new ArrayList<Duration>();
        var slow = new ForecastClient((body, timeout, stopRequested) -> {
            timeouts.add(timeout);
            nanos.addAndGet(timeout.toNanos());
            throw new java.net.http.HttpTimeoutException("slow");
        }, nanos::get, duration -> nanos.addAndGet(duration.toNanos()));

        slow.lookup(keys(DAY, 0, 1), stop::get);

        assertThat(timeouts.getFirst()).isEqualTo(Duration.ofSeconds(60));
        assertThat(Duration.ofNanos(nanos.get())).isLessThanOrEqualTo(Duration.ofSeconds(180));
    }

    @Test
    void cachedAnswersAreStillUsedAfterTheEndpointIsLost() {
        var cached = keys(DAY, 0, 1);
        lookup(cached);
        failure = new IOException("gone");
        lookup(keys(DAY, 1, 1));

        var answers = lookup(keys(DAY, 0, 2));

        assertThat(answers.get(cached.getFirst())).isInstanceOf(Forecast.class);
        assertThat(answers.values()).contains(new Unavailable(Unavailable.Reason.UNREACHABLE, 0));
    }

    @Test
    void aStopEndsAWaitAndLeavesTheKeysUnsettled() {
        failure = new IOException("refused");
        var stopping = new ForecastClient((body, timeout, stopRequested) -> {
            throw new IOException("refused");
        }, nanos::get, duration -> {
            nanos.addAndGet(duration.toNanos());
            stop.set(true);
        });

        assertThat(stopping.lookup(keys(DAY, 0, 3), stop::get)).isEmpty();
        assertThat(stopping.requests()).isEqualTo(1);
    }

    @Test
    void aStopDuringARequestLeavesTheKeysUnsettled() {
        var stopping = new ForecastClient((body, timeout, stopRequested) -> {
            throw new InterruptedException("stop requested");
        }, nanos::get, duration -> { });

        assertThat(stopping.lookup(keys(DAY, 0, 3), () -> true)).isEmpty();
    }
}
