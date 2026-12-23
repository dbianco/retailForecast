package com.retailforecast.pos.enrich;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutionException;

import com.retailforecast.forecast.HttpTransport;
import com.retailforecast.pos.AdapterProperties;
import com.retailforecast.pos.ConfigurationException;
import com.retailforecast.pos.TestSettings;
import com.retailforecast.pos.publish.RegistryException;
import io.confluent.kafka.schemaregistry.client.rest.exceptions.RestClientException;
import org.apache.kafka.common.errors.TopicAuthorizationException;
import org.apache.kafka.common.errors.UnknownTopicOrPartitionException;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class ForecastPreflightTest {

    @TempDir
    Path dir;

    private final FakeEndpoint endpoint = new FakeEndpoint();
    private Callable<?> topic = () -> null;
    private Callable<?> subject = () -> null;
    private boolean cloud;

    @BeforeEach
    void data() throws IOException {
        Files.writeString(dir.resolve("sales_2025_01.csv"), """
                sale_date,store_id,product_id,units_sold,unit_price,discount_pct,net_revenue
                2025-01-02,S01,P001,4,9.63,0.0,1
                2025-01-01,S02,P009,4,9.63,0.0,1
                2025-01-01,S01,P006,2,9.63,0.0,1
                2025-01-01,,P001,3,9.63,0.0,1
                """);
    }

    private AdapterProperties.Settings settings() {
        var values = new java.util.HashMap<>(Map.of("data-dir", dir.toString(), "from-date", "2025-01-01",
                "to-date", "2025-01-31", "enrich-forecast", "true",
                "forecast-endpoint-url", "http://127.0.0.1:1/invocations"));
        if (cloud) {
            values.putAll(Map.of("bootstrap-servers", "broker.example.com:9092", "kafka-api-key", "k",
                    "kafka-api-secret", "s", "schema-registry-url", "https://registry.example.com",
                    "schema-registry-api-key", "k2", "schema-registry-api-secret", "s2"));
        }
        return TestSettings.settings(values);
    }

    private void check() {
        new ForecastPreflight(settings(), topic, subject, endpoint.client()).check(() -> false);
    }

    @Test
    void asksForTheFirstStoreProductAndDayOfTheRange() {
        check();

        assertThat(endpoint.requests).singleElement().satisfies(records -> {
            assertThat(records).hasSize(1);
            assertThat(records.get(0).get("store_id").asText()).isEqualTo("S01");
            assertThat(records.get(0).get("product_id").asText()).isEqualTo("P006");
            assertThat(records.get(0).get("sale_date").asText()).isEqualTo("2025-01-01");
        });
    }

    @Test
    void aMissingTopicIsAConfigurationError() {
        topic = () -> {
            throw new ExecutionException(new UnknownTopicOrPartitionException("unknown"));
        };

        assertThatThrownBy(this::check).isInstanceOf(ConfigurationException.class)
                .hasMessageContaining("retail.sales.forecast.v1");
        assertThat(endpoint.requests).isEmpty();
    }

    @Test
    void anotherTopicFailureKeepsItsCause() {
        topic = () -> {
            throw new ExecutionException(new TopicAuthorizationException("denied"));
        };

        assertThatThrownBy(this::check).hasRootCauseInstanceOf(TopicAuthorizationException.class);
    }

    @Test
    void aMissingSubjectIsAConfigurationErrorInCloudModeOnly() {
        subject = () -> {
            throw new RestClientException("not found", 404, 40401);
        };
        assertThatCode(this::check).doesNotThrowAnyException();

        cloud = true;
        assertThatThrownBy(this::check).isInstanceOf(ConfigurationException.class)
                .hasMessageContaining("retail.sales.forecast.v1-value");

        subject = () -> {
            throw new RestClientException("denied", 401, 40101);
        };
        assertThatThrownBy(this::check).isInstanceOf(RegistryException.class);
    }

    @Test
    void aRefusedTokenOrAWrongPathIsAConfigurationError() {
        for (int status : new int[] {401, 403, 404}) {
            endpoint.reply = records -> new HttpTransport.Reply(status, "");

            assertThatThrownBy(this::check).as("HTTP %d", status).isInstanceOf(ConfigurationException.class)
                    .hasMessageContaining(String.valueOf(status));
        }
    }

    @Test
    void anUnreachableOrRefusingEndpointDoesNotFailPreflight() {
        endpoint.unreachable = true;
        assertThatCode(this::check).doesNotThrowAnyException();

        endpoint.unreachable = false;
        endpoint.reply = records -> new HttpTransport.Reply(400, "feature date out of horizon");
        assertThatCode(this::check).doesNotThrowAnyException();
    }
}
