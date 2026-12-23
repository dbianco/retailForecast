package com.retailforecast.pos;

import java.io.IOException;
import java.net.URI;
import java.net.URISyntaxException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.Arrays;
import java.util.List;
import java.util.Set;

import com.retailforecast.forecast.EndpointUrl;
import com.retailforecast.pos.source.SalesCsvReader;
import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * The environment variables as they arrive (see application.yml). Everything is a string, so a wrong value is
 * reported by {@link #validate()} with the variable's name instead of failing the Spring context.
 */
@ConfigurationProperties("adapter")
public record AdapterProperties(
        String seed,
        String rateEventsPerSec,
        String fromDate,
        String toDate,
        String dataDir,
        String bootstrapServers,
        String topic,
        String schemaRegistryUrl,
        String kafkaApiKey,
        String kafkaApiSecret,
        String schemaRegistryApiKey,
        String schemaRegistryApiSecret,
        String metricsPort,
        String metricsAddress,
        String metricsLingerSeconds,
        String enrichForecast,
        String topicForecast,
        String forecastEndpointUrl,
        String forecastEndpointToken) {

    private static final Set<String> LOCAL_HOSTS = Set.of("localhost", "127.0.0.1", "[::1]");

    /** Validated settings. {@code cloud} means SASL over TLS and no schema registration. */
    public record Settings(
            long seed,
            long ratePerSecond,
            LocalDate from,
            LocalDate to,
            Path dataDir,
            String bootstrapServers,
            String topic,
            String schemaRegistryUrl,
            boolean cloud,
            String kafkaApiKey,
            String kafkaApiSecret,
            String schemaRegistryApiKey,
            String schemaRegistryApiSecret,
            int metricsPort,
            String metricsAddress,
            Duration metricsLinger,
            Enrichment enrichment) {

        /** Removes every credential from a text that is about to be logged. */
        public String redact(String text) {
            String result = String.valueOf(text);
            for (String secret : Arrays.asList(kafkaApiKey, kafkaApiSecret, schemaRegistryApiKey,
                    schemaRegistryApiSecret, enrichment == null ? null : enrichment.endpoint().token())) {
                if (secret != null) {
                    result = result.replace(secret, "***");
                }
            }
            return result;
        }

        @Override
        public String toString() {
            return "Settings[seed=%d, ratePerSecond=%d, from=%s, to=%s, topic=%s, cloud=%s]"
                    .formatted(seed, ratePerSecond, from, to, topic, cloud);
        }
    }

    /** Present only when {@code ADAPTER_ENRICH_FORECAST} is {@code true}. */
    public record Enrichment(String topic, EndpointUrl endpoint) {
    }

    @Override
    public String toString() {
        return "AdapterProperties[values not shown]";
    }

    public Settings validate() {
        long parsedSeed = number("ADAPTER_SEED", seed, 42);
        long rate = number("ADAPTER_RATE_EVENTS_PER_SEC", rateEventsPerSec, 0);
        if (rate < 0) {
            throw new ConfigurationException("ADAPTER_RATE_EVENTS_PER_SEC must be 0 (unlimited) or positive");
        }
        LocalDate from = date("ADAPTER_FROM_DATE", fromDate, LocalDate.of(2026, 11, 24));
        LocalDate to = date("ADAPTER_TO_DATE", toDate, LocalDate.of(2026, 11, 30));
        if (from.isAfter(to)) {
            throw new ConfigurationException("ADAPTER_FROM_DATE " + from + " is after ADAPTER_TO_DATE " + to);
        }
        Path directory = Path.of(or(dataDir, "data/sales"));
        checkRange(directory, from, to);

        String servers = or(bootstrapServers, "localhost:9092");
        String registry = or(schemaRegistryUrl, "http://localhost:8081");
        long port = number("ADAPTER_METRICS_PORT", metricsPort, 9404);
        if (port < 0 || port > 65_535) {
            throw new ConfigurationException("ADAPTER_METRICS_PORT must be 0 (disabled) or a port up to 65535");
        }
        long linger = number("ADAPTER_METRICS_LINGER_SECONDS", metricsLingerSeconds, 0);
        if (linger < 0 || linger > 86_400) {
            throw new ConfigurationException("ADAPTER_METRICS_LINGER_SECONDS must be between 0 and 86400");
        }

        boolean anyKey = Arrays.asList(kafkaApiKey, kafkaApiSecret, schemaRegistryApiKey, schemaRegistryApiSecret)
                .stream().anyMatch(AdapterProperties::isSet);
        boolean cloud = anyKey || !isLocal(servers);
        if (cloud) {
            require("KAFKA_BOOTSTRAP_SERVERS", bootstrapServers);
            require("KAFKA_API_KEY", kafkaApiKey);
            require("KAFKA_API_SECRET", kafkaApiSecret);
            require("SCHEMA_REGISTRY_URL", schemaRegistryUrl);
            require("SCHEMA_REGISTRY_API_KEY", schemaRegistryApiKey);
            require("SCHEMA_REGISTRY_API_SECRET", schemaRegistryApiSecret);
            requireHttps(registry);
        }
        String resolvedAddress = or(metricsAddress, "127.0.0.1");
        if (!isValidHostAddress(resolvedAddress)) {
            throw new ConfigurationException(
                    "ADAPTER_METRICS_ADDRESS must be an IPv4/IPv6 literal or a host label (letters, digits, dot, hyphen): "
                            + resolvedAddress);
        }
        String salesTopic = or(topic, "retail.sales.line.v1");
        return new Settings(parsedSeed, rate, from, to, directory, servers, salesTopic,
                registry, cloud, cloud ? kafkaApiKey : null, cloud ? kafkaApiSecret : null,
                cloud ? schemaRegistryApiKey : null, cloud ? schemaRegistryApiSecret : null,
                (int) port, resolvedAddress, Duration.ofSeconds(linger), enrichment(salesTopic));
    }

    /** The settings of the forecast enrichment (F14b); nothing of them is read while the switch is off. */
    private Enrichment enrichment(String salesTopic) {
        String enabled = or(enrichForecast, "false");
        if (enabled.equals("false")) {
            return null;
        }
        if (!enabled.equals("true")) {
            throw new ConfigurationException("ADAPTER_ENRICH_FORECAST must be true or false");
        }
        String forecastTopic = or(topicForecast, "retail.sales.forecast.v1");
        if (forecastTopic.equals(salesTopic)) {
            throw new ConfigurationException("KAFKA_TOPIC_FORECAST must differ from the sales topic");
        }
        try {
            return new Enrichment(forecastTopic, EndpointUrl.parse(forecastEndpointUrl, forecastEndpointToken));
        } catch (IllegalArgumentException e) {
            throw new ConfigurationException(e.getMessage());
        }
    }

    private static boolean isValidHostAddress(String value) {
        if (value == null || value.isBlank()) {
            return false;
        }
        // IPv6 literals usually arrive in bracketed form or as hex + colons; allow both.
        if (value.contains(":")) {
            return value.matches("^\\[?[0-9A-Fa-f:]+\\]?$");
        }
        // IPv4 literal or a DNS-safe label: letters, digits, dot, hyphen; no leading/trailing dash on a label.
        return value.matches("^[A-Za-z0-9]([A-Za-z0-9.\\-]*[A-Za-z0-9])?$");
    }

    private static void checkRange(Path directory, LocalDate from, LocalDate to) {
        if (!Files.isDirectory(directory)) {
            throw new ConfigurationException("ADAPTER_DATA_DIR is not a directory: " + directory);
        }
        List<java.time.YearMonth> months;
        try {
            months = SalesCsvReader.availableMonths(directory);
        } catch (IOException e) {
            throw new ConfigurationException("ADAPTER_DATA_DIR cannot be read: " + directory);
        }
        if (months.isEmpty()) {
            throw new ConfigurationException("ADAPTER_DATA_DIR has no sales_YYYY_MM.csv file: " + directory);
        }
        LocalDate first = months.getFirst().atDay(1);
        LocalDate last = months.getLast().atEndOfMonth();
        if (to.isBefore(first) || from.isAfter(last)) {
            throw new ConfigurationException("The range ADAPTER_FROM_DATE %s to ADAPTER_TO_DATE %s is outside the data (%s to %s)"
                    .formatted(from, to, first, last));
        }
    }

    private static void requireHttps(String url) {
        // The URL is never repeated: someone may have put a password in it.
        String problem = "SCHEMA_REGISTRY_URL must be an https URL without credentials in it";
        try {
            URI uri = new URI(url);
            if (!"https".equals(uri.getScheme()) || uri.getHost() == null || uri.getUserInfo() != null) {
                throw new ConfigurationException(problem);
            }
        } catch (URISyntaxException e) {
            throw new ConfigurationException(problem);
        }
    }

    private static boolean isLocal(String servers) {
        return Arrays.stream(servers.split(","))
                .map(server -> server.strip().replaceFirst(":\\d+$", ""))
                .allMatch(LOCAL_HOSTS::contains);
    }

    private static boolean isSet(String value) {
        return value != null && !value.isBlank();
    }

    private static String or(String value, String fallback) {
        return isSet(value) ? value.strip() : fallback;
    }

    private static void require(String variable, String value) {
        if (!isSet(value)) {
            throw new ConfigurationException(variable + " is required to publish to a cloud cluster");
        }
    }

    private static long number(String variable, String value, long fallback) {
        try {
            return Long.parseLong(or(value, Long.toString(fallback)));
        } catch (NumberFormatException e) {
            throw new ConfigurationException(variable + " must be a whole number");
        }
    }

    private static LocalDate date(String variable, String value, LocalDate fallback) {
        try {
            return LocalDate.parse(or(value, fallback.toString()));
        } catch (DateTimeParseException e) {
            throw new ConfigurationException(variable + " must be a date as yyyy-MM-dd");
        }
    }
}
