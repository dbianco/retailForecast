package com.retailforecast.pos;

import java.util.List;
import java.util.stream.Stream;

import org.springframework.boot.json.JsonWriter;
import org.springframework.boot.logging.structured.StructuredLoggingJsonMembersCustomizer;
import org.springframework.core.env.Environment;

/**
 * Masks the configured secrets in every value of every structured record (F13b), library records and stack traces
 * included. Set by {@code bootRun} as {@code logging.structured.json.customizer} when an extension is on. A value the
 * process was never given cannot be masked.
 */
public class LogRedaction implements StructuredLoggingJsonMembersCustomizer<Object> {

    private static final List<String> SECRET_NAMES = List.of("KAFKA_API_KEY", "KAFKA_API_SECRET",
            "SCHEMA_REGISTRY_API_KEY", "SCHEMA_REGISTRY_API_SECRET", "FORECAST_ENDPOINT_TOKEN", "DD_API_KEY",
            "DD_APP_KEY");

    private static final List<String> LOGGING_PACKAGES = List.of("org.springframework.", "ch.qos.logback.", "org.slf4j.");

    private final List<String> secrets;

    public LogRedaction(Environment environment) {
        secrets = SECRET_NAMES.stream()
                .flatMap(name -> Stream.ofNullable(environment.getProperty(name)))
                .filter(value -> !value.isBlank())
                .toList();
    }

    @Override
    public void customize(JsonWriter.Members<Object> members) {
        members.applyingValueProcessor(JsonWriter.ValueProcessor.of(Object.class, this::mask));
    }

    /**
     * A value without a secret is returned as it came. Containers are left to the writer, which brings their values here
     * one by one. So are the logging frameworks' own objects: the writer also passes the log event, its key-value pairs
     * and its markers for a member to leave out, and none of those may become text.
     */
    private Object mask(Object value) {
        if (value == null || value instanceof Number || value instanceof Boolean || value instanceof Iterable<?>
                || value instanceof java.util.Map<?, ?> || value.getClass().isArray() || isLoggingType(value)) {
            return value;
        }
        String text = value.toString();
        String masked = text;
        for (String secret : secrets) {
            masked = masked.replace(secret, "***");
        }
        return masked.equals(text) ? value : masked;
    }

    private static boolean isLoggingType(Object value) {
        String type = value.getClass().getName();
        return LOGGING_PACKAGES.stream().anyMatch(type::startsWith);
    }
}
