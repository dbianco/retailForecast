package com.retailforecast.forecast;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.retailforecast.forecast.ForecastAnswer.Forecast;
import com.retailforecast.forecast.ForecastAnswer.Refused;
import com.retailforecast.forecast.ForecastAnswer.Unavailable;
import org.junit.jupiter.api.Test;

/** The client against the fixture that a pytest keeps equal to {@code src/serving_lib.py}. */
class ContractFixtureTest {

    private static final ObjectMapper MAPPER = new ObjectMapper();

    private static JsonNode fixture() throws IOException {
        return MAPPER.readTree(Path.of("tests/fixtures/forecast_endpoint_contract.json").toFile());
    }

    private final List<String> sent = new ArrayList<>();

    private ForecastAnswer ask(int status, String body) throws IOException {
        JsonNode record = fixture().get("request").get("dataframe_records").get(0);
        var key = new ForecastKey(record.get("store_id").asText(), record.get("product_id").asText(),
                record.get("sale_date").asText());
        var client = new ForecastClient((request, timeout, stop) -> {
            sent.add(request);
            return new HttpTransport.Reply(status, body);
        }, System::nanoTime, duration -> { });
        return client.lookup(List.of(key), () -> false).get(key);
    }

    @Test
    void writesTheRequestAndReadsTheResponse() throws IOException {
        var answer = ask(200, fixture().get("response").toString());

        JsonNode prediction = fixture().get("response").get("predictions").get(0);
        assertThat(MAPPER.readTree(sent.getFirst())).isEqualTo(fixture().get("request"));
        assertThat(answer).isEqualTo(new Forecast(prediction.get("forecast_units").asDouble(),
                prediction.get("p10").asDouble(), prediction.get("p90").asDouble()));
    }

    @Test
    void classifiesEveryRefusal() throws IOException {
        var refusals = fixture().get("refusals");
        for (var entry : refusals.properties()) {
            var body = MAPPER.createObjectNode().put("error_code", "INVALID_PARAMETER_VALUE")
                    .put("message", "Model error: " + entry.getValue().asText()).toString();
            ForecastAnswer expected = switch (entry.getKey()) {
                case "out_of_horizon" -> new Refused(Refused.Reason.OUT_OF_WINDOW);
                case "no_features" -> new Refused(Refused.Reason.NO_FEATURES);
                case "missing_field", "bad_date", "schema_differs" ->
                        new Unavailable(Unavailable.Reason.REJECTED, 400);
                default -> throw new AssertionError("A refusal the client does not know: " + entry.getKey());
            };

            assertThat(ask(400, body)).as(entry.getKey()).isEqualTo(expected);
        }
    }
}
