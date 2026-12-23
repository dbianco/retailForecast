package com.retailforecast.pos;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;

import java.nio.charset.StandardCharsets;
import java.util.List;

import ch.qos.logback.classic.Level;
import ch.qos.logback.classic.LoggerContext;
import ch.qos.logback.classic.spi.LoggingEvent;
import ch.qos.logback.classic.util.LogbackMDCAdapter;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.slf4j.event.KeyValuePair;
import org.springframework.boot.logging.logback.StructuredLogEncoder;
import org.springframework.core.env.Environment;
import org.springframework.mock.env.MockEnvironment;

/** The masking of every written record (F13b), through Spring Boot's own structured encoder. */
class LogRedactionTest {

    private static final List<String> NAMES = List.of("KAFKA_API_KEY", "KAFKA_API_SECRET", "SCHEMA_REGISTRY_API_KEY",
            "SCHEMA_REGISTRY_API_SECRET", "FORECAST_ENDPOINT_TOKEN", "DD_API_KEY", "DD_APP_KEY");

    private static String substitute(String name) {
        return "substitute-" + name.toLowerCase(java.util.Locale.ROOT) + "-value";
    }

    private static MockEnvironment environment() {
        var environment = new MockEnvironment()
                .withProperty("logging.structured.json.customizer", LogRedaction.class.getName());
        NAMES.forEach(name -> environment.setProperty(name, substitute(name)));
        return environment;
    }

    private static String encode(MockEnvironment environment, String message, Object argument, Object keyValue,
            Throwable failure) {
        var context = new LoggerContext();
        context.putObject(Environment.class.getName(), environment);
        context.setMDCAdapter(new LogbackMDCAdapter());
        var encoder = new StructuredLogEncoder();
        encoder.setContext(context);
        encoder.setFormat("logstash");
        encoder.setCharset(StandardCharsets.UTF_8);
        encoder.start();
        var event = new LoggingEvent("test", context.getLogger("org.apache.kafka.clients.FakeLibrary"), Level.ERROR,
                message, failure, new Object[] { argument });
        event.addKeyValuePair(new KeyValuePair("detail", keyValue));
        String record = new String(encoder.encode(event), StandardCharsets.UTF_8);
        assertOneJsonObject(record);
        return record;
    }

    private static void assertOneJsonObject(String record) {
        var mapper = new ObjectMapper().enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS);
        assertThatCode(() -> mapper.readTree(record)).as(record).doesNotThrowAnyException();
    }

    @Test
    void everySecretIsMaskedInTheMessageArgumentsKeyValuesAndStackTrace() {
        for (String name : NAMES) {
            String secret = substitute(name);

            String record = encode(environment(), "message " + secret + " {}", secret, "value " + secret,
                    new IllegalStateException("cause " + secret));

            assertThat(record).as(name).doesNotContain(secret).contains("message *** ***").contains("value ***")
                    .contains("cause ***").contains("stack_trace");
        }
    }

    @Test
    void anObjectKeyValueIsMaskedInItsText() {
        String secret = substitute("DD_API_KEY");
        Object holder = new Object() {
            @Override
            public String toString() {
                return "holder of " + secret;
            }
        };

        String record = encode(environment(), "m {}", 1, holder, null);

        assertThat(record).doesNotContain(secret).contains("holder of ***");
    }

    @Test
    void numbersStayNumbersAndEmptyValuesReplaceNothing() {
        var environment = new MockEnvironment()
                .withProperty("logging.structured.json.customizer", LogRedaction.class.getName())
                .withProperty("KAFKA_API_KEY", "").withProperty("KAFKA_API_SECRET", "   ");

        String record = encode(environment, "plain   text {}", "kept", 42, null);

        assertThat(record).contains("\"message\":\"plain   text kept\"").contains("\"detail\":42").doesNotContain("***");
    }
}
