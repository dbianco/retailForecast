package com.retailforecast.pos;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.LocalDate;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class AdapterPropertiesTest {

    @Test
    void usesLocalModeDefaultsWhenNothingIsSet() {
        var settings = TestSettings.settings(Map.of());

        assertThat(settings.cloud()).isFalse();
        assertThat(settings.seed()).isEqualTo(42);
        assertThat(settings.ratePerSecond()).isZero();
        assertThat(settings.from()).isEqualTo(LocalDate.of(2026, 11, 24));
        assertThat(settings.to()).isEqualTo(LocalDate.of(2026, 11, 30));
        assertThat(settings.dataDir()).isEqualTo(Path.of("data/sales"));
        assertThat(settings.bootstrapServers()).isEqualTo("localhost:9092");
        assertThat(settings.topic()).isEqualTo("retail.sales.line.v1");
        assertThat(settings.schemaRegistryUrl()).isEqualTo("http://localhost:8081");
    }

    @Test
    void treatsBlankValuesAsNotSet() {
        var settings = TestSettings.settings(Map.of("bootstrap-servers", "", "kafka-api-key", " "));

        assertThat(settings.cloud()).isFalse();
        assertThat(settings.bootstrapServers()).isEqualTo("localhost:9092");
    }

    @Test
    void readsTheRunInputs() {
        var settings = TestSettings.settings(Map.of("seed", "7", "rate-events-per-sec", "100",
                "from-date", "2025-03-01", "to-date", "2025-03-01"));

        assertThat(settings.seed()).isEqualTo(7);
        assertThat(settings.ratePerSecond()).isEqualTo(100);
        assertThat(settings.from()).isEqualTo(settings.to()).isEqualTo(LocalDate.of(2025, 3, 1));
    }

    @Test
    void servesMetricsOnLoopbackWithoutLingerByDefault() {
        var settings = TestSettings.settings(Map.of());

        assertThat(settings.metricsPort()).isEqualTo(9404);
        assertThat(settings.metricsAddress()).isEqualTo("127.0.0.1");
        assertThat(settings.metricsLinger()).isZero();
    }

    @Test
    void readsTheMetricsSettings() {
        var settings = TestSettings.settings(Map.of("metrics-port", "0", "metrics-address", "172.17.0.1",
                "metrics-linger-seconds", "15"));

        assertThat(settings.metricsPort()).isZero();
        assertThat(settings.metricsAddress()).isEqualTo("172.17.0.1");
        assertThat(settings.metricsLinger()).isEqualTo(Duration.ofSeconds(15));
    }

    @Test
    void rejectsAnInvalidMetricsPortOrLinger() {
        assertRejected(Map.of("metrics-port", "http"), "ADAPTER_METRICS_PORT");
        assertRejected(Map.of("metrics-port", "65536"), "ADAPTER_METRICS_PORT");
        assertRejected(Map.of("metrics-port", "-1"), "ADAPTER_METRICS_PORT");
        assertRejected(Map.of("metrics-linger-seconds", "-1"), "ADAPTER_METRICS_LINGER_SECONDS");
        assertRejected(Map.of("metrics-linger-seconds", "soon"), "ADAPTER_METRICS_LINGER_SECONDS");
    }

    @Test
    void rejectsAReversedRange() {
        assertRejected(Map.of("from-date", "2026-11-30", "to-date", "2026-11-01"), "ADAPTER_FROM_DATE");
    }

    @Test
    void rejectsARangeEntirelyOutsideTheData() {
        assertRejected(Map.of("from-date", "2024-01-01", "to-date", "2024-12-31"), "outside the data");
        assertRejected(Map.of("from-date", "2027-01-01", "to-date", "2027-01-02"), "outside the data");
    }

    @Test
    void acceptsARangeThatOnlyOverlapsTheData() {
        var settings = TestSettings.settings(Map.of("from-date", "2024-12-01", "to-date", "2025-01-02"));

        assertThat(settings.from()).isEqualTo(LocalDate.of(2024, 12, 1));
    }

    @Test
    void rejectsUnparsableValues() {
        assertRejected(Map.of("seed", "abc"), "ADAPTER_SEED");
        assertRejected(Map.of("rate-events-per-sec", "-1"), "ADAPTER_RATE_EVENTS_PER_SEC");
        assertRejected(Map.of("from-date", "24/11/2026"), "ADAPTER_FROM_DATE");
    }

    @Test
    void rejectsADataDirectoryWithoutSalesFiles(@TempDir Path empty) throws IOException {
        Files.writeString(empty.resolve("notes.txt"), "x");

        assertRejected(Map.of("data-dir", empty.toString()), "ADAPTER_DATA_DIR");
        assertRejected(Map.of("data-dir", empty.resolve("missing").toString()), "ADAPTER_DATA_DIR");
    }

    private static final String STANDIN = "http://127.0.0.1:8077/invocations";

    @Test
    void enrichmentIsOffWhenUnsetOrFalseAndItsSettingsAreNotRead() {
        assertThat(TestSettings.settings(Map.of()).enrichment()).isNull();
        for (String off : new String[] {"", "false"}) {
            var settings = TestSettings.settings(Map.of("enrich-forecast", off,
                    "forecast-endpoint-url", "http://elsewhere.example.com/x",
                    "topic-forecast", "retail.sales.line.v1"));

            assertThat(settings.enrichment()).as(off).isNull();
        }
    }

    @Test
    void rejectsAnyOtherValueOfTheSwitch() {
        for (String value : new String[] {"yes", "1", "TRUE"}) {
            assertRejected(Map.of("enrich-forecast", value), "ADAPTER_ENRICH_FORECAST");
        }
    }

    @Test
    void readsTheEnrichmentSettings() {
        var settings = TestSettings.settings(Map.of("enrich-forecast", "true", "forecast-endpoint-url", STANDIN));

        assertThat(settings.enrichment().topic()).isEqualTo("retail.sales.forecast.v1");
        assertThat(settings.enrichment().endpoint().source()).isEqualTo("standin");
        assertThat(TestSettings.settings(Map.of("enrich-forecast", "true", "forecast-endpoint-url", STANDIN,
                "topic-forecast", "other")).enrichment().topic()).isEqualTo("other");
    }

    @Test
    void rejectsIncompleteEnrichmentSettings() {
        assertRejected(Map.of("enrich-forecast", "true"), "FORECAST_ENDPOINT_URL");
        assertRejected(Map.of("enrich-forecast", "true", "forecast-endpoint-url", "http://example.com/x"),
                "FORECAST_ENDPOINT_URL");
        assertRejected(Map.of("enrich-forecast", "true", "forecast-endpoint-url", "https://example.com/x"),
                "FORECAST_ENDPOINT_TOKEN");
        assertRejected(Map.of("enrich-forecast", "true", "forecast-endpoint-url", STANDIN,
                "topic-forecast", "retail.sales.line.v1"), "KAFKA_TOPIC_FORECAST");
    }

    @Test
    void neverShowsTheForecastToken() {
        Map<String, String> values = Map.of("enrich-forecast", "true",
                "forecast-endpoint-url", "https://example.com/x", "forecast-endpoint-token", "tok-123");
        var properties = TestSettings.properties(values);
        var settings = properties.validate();

        assertThat(settings.redact("Bearer tok-123")).isEqualTo("Bearer ***");
        assertThat(properties.toString()).doesNotContain("tok-123");
        assertThat(settings.toString()).doesNotContain("tok-123");
        assertThat(settings.enrichment().toString()).doesNotContain("tok-123");
    }

    @Test
    void applicationYmlMapsTheEnrichmentVariables() throws IOException {
        String yml = Files.readString(Path.of("adapters/pos-adapter/src/main/resources/application.yml"));

        assertThat(yml).contains("enrich-forecast: \"${ADAPTER_ENRICH_FORECAST:}\"",
                "topic-forecast: \"${KAFKA_TOPIC_FORECAST:}\"",
                "forecast-endpoint-url: \"${FORECAST_ENDPOINT_URL:}\"",
                "forecast-endpoint-token: \"${FORECAST_ENDPOINT_TOKEN:}\"");
    }

    private static void assertRejected(Map<String, String> values, String message) {
        assertThatThrownBy(() -> TestSettings.settings(values))
                .isInstanceOf(ConfigurationException.class)
                .hasMessageContaining(message);
    }
}
