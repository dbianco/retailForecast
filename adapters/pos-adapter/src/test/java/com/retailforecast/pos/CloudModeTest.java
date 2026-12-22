package com.retailforecast.pos;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Duration;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import com.retailforecast.pos.publish.EventPublisher;
import com.retailforecast.pos.run.BackfillJob;
import org.apache.kafka.clients.producer.KafkaProducer;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;

@ExtendWith(OutputCaptureExtension.class)
class CloudModeTest {

    private static final List<String> SECRETS =
            List.of("fakeKafkaKey", "fake\"Kafka\\Secret", "fakeRegistryKey", "fakeRegistrySecret");

    private static Map<String, String> cloud() {
        var values = new HashMap<String, String>();
        values.put("bootstrap-servers", "broker.invalid:9092");
        values.put("schema-registry-url", "https://registry.invalid");
        values.put("kafka-api-key", SECRETS.get(0));
        values.put("kafka-api-secret", SECRETS.get(1));
        values.put("schema-registry-api-key", SECRETS.get(2));
        values.put("schema-registry-api-secret", SECRETS.get(3));
        return values;
    }

    @Test
    void isSelectedByARemoteBrokerOrByAnyKey() {
        assertThat(TestSettings.settings(cloud()).cloud()).isTrue();
        assertThatThrownBy(() -> TestSettings.settings(Map.of("bootstrap-servers", "broker.invalid:9092")))
                .hasMessageContaining("KAFKA_API_KEY");
        assertThatThrownBy(() -> TestSettings.settings(Map.of("kafka-api-key", "k")))
                .hasMessageContaining("KAFKA_BOOTSTRAP_SERVERS");
        assertThat(TestSettings.settings(Map.of("bootstrap-servers", "127.0.0.1:9092,localhost:9093")).cloud())
                .isFalse();
    }

    @Test
    void namesEveryMissingVariableWithoutAnySecretValue() {
        var variables = Map.of("bootstrap-servers", "KAFKA_BOOTSTRAP_SERVERS",
                "schema-registry-url", "SCHEMA_REGISTRY_URL", "kafka-api-key", "KAFKA_API_KEY",
                "kafka-api-secret", "KAFKA_API_SECRET", "schema-registry-api-key", "SCHEMA_REGISTRY_API_KEY",
                "schema-registry-api-secret", "SCHEMA_REGISTRY_API_SECRET");
        variables.forEach((property, variable) -> {
            var values = cloud();
            values.remove(property);

            assertThatThrownBy(() -> TestSettings.settings(values))
                    .isInstanceOf(ConfigurationException.class)
                    .hasMessageContaining(variable)
                    .satisfies(error -> SECRETS.forEach(s -> assertThat(error.getMessage()).doesNotContain(s)));
        });
    }

    @Test
    void requiresAnEncryptedRegistry() {
        var values = cloud();
        values.put("schema-registry-url", "http://registry.invalid");

        assertThatThrownBy(() -> TestSettings.settings(values)).hasMessageContaining("https");
    }

    @Test
    void reportsAMalformedRegistryUrlWithoutRepeatingIt() {
        var values = cloud();
        values.put("schema-registry-url", "https://user:pass word@registry.invalid");

        assertThatThrownBy(() -> TestSettings.settings(values))
                .isInstanceOf(ConfigurationException.class)
                .hasMessageContaining("SCHEMA_REGISTRY_URL")
                .satisfies(error -> assertThat(error.getMessage()).doesNotContain("pass word"));
    }

    @Test
    void configuresSaslOverTlsWithoutSchemaRegistration() {
        var config = EventPublisher.producerConfig(TestSettings.settings(cloud()));

        assertThat(config).containsEntry("security.protocol", "SASL_SSL")
                .containsEntry("sasl.mechanism", "PLAIN")
                .containsEntry("auto.register.schemas", false)
                .containsEntry("basic.auth.credentials.source", "USER_INFO")
                .containsEntry("basic.auth.user.info", "fakeRegistryKey:fakeRegistrySecret")
                .containsEntry("sasl.jaas.config",
                        "org.apache.kafka.common.security.plain.PlainLoginModule required "
                                + "username=\"fakeKafkaKey\" password=\"fake\\\"Kafka\\\\Secret\";");
    }

    @Test
    void hidesSecretsFromTheSettingsText() {
        var properties = TestSettings.properties(cloud());

        SECRETS.forEach(secret -> assertThat(properties.toString() + properties.validate()).doesNotContain(secret));
    }

    @Test
    void logsNoSecretAtStartupOrOnFailure(CapturedOutput output) {
        var values = cloud();
        values.put("bootstrap-servers", "127.0.0.1:1");
        new KafkaProducer<String, Object>(EventPublisher.producerConfig(TestSettings.settings(values)))
                .close(Duration.ZERO);

        int exitCode = new BackfillJob(TestSettings.properties(cloud())).run(() -> false);

        assertThat(exitCode).isEqualTo(2);
        assertThat(output.getAll()).contains("broker.invalid");
        SECRETS.forEach(secret -> assertThat(output.getAll()).doesNotContain(secret));
    }
}
