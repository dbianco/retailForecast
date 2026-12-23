package com.retailforecast.pos.tools;

import java.time.Duration;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Set;

import io.confluent.kafka.serializers.KafkaAvroDeserializer;
import org.apache.avro.Schema;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.consumer.KafkaConsumer;
import org.apache.kafka.common.KafkaException;
import org.apache.kafka.common.PartitionInfo;
import org.apache.kafka.common.TopicPartition;
import org.apache.kafka.common.serialization.StringDeserializer;

/**
 * Prints events of the LOCAL broker with the decimals as numbers, which the console consumer cannot do. It reads
 * without a consumer group, so it leaves nothing behind. Arguments: how many events to print (default 10) and the
 * topic (default the sales topic). With a topic, the fields are those of each record's own schema.
 */
public final class PrintEvents {

    private static final List<String> FIELDS = List.of("store_id", "product_id", "basket_id", "qty",
            "unit_price", "discount_pct", "event_ts");

    private PrintEvents() {
    }

    public static void main(String[] args) {
        int max = args.length > 0 ? Integer.parseInt(args[0]) : 10;
        String servers = env("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092");
        boolean otherTopic = args.length > 1;
        String topic = otherTopic ? args[1] : env("KAFKA_TOPIC_SALES", "retail.sales.line.v1");
        if (!Arrays.stream(servers.split(","))
                .allMatch(s -> Set.of("localhost", "127.0.0.1").contains(s.replaceFirst(":\\d+$", "")))) {
            System.err.println("printEvents reads the local stack only; KAFKA_BOOTSTRAP_SERVERS is " + servers);
            System.exit(2);
        }
        Map<String, Object> config = Map.of("bootstrap.servers", servers,
                "key.deserializer", StringDeserializer.class,
                "value.deserializer", KafkaAvroDeserializer.class,
                "schema.registry.url", env("SCHEMA_REGISTRY_URL", "http://localhost:8081"),
                "avro.use.logical.type.converters", true,
                "enable.auto.commit", false);
        try (var consumer = new KafkaConsumer<String, GenericRecord>(config)) {
            var partitions = consumer.partitionsFor(topic).stream().map(PartitionInfo::partition)
                    .map(p -> new TopicPartition(topic, p)).toList();
            consumer.assign(partitions);
            consumer.seekToBeginning(partitions);
            int printed = 0;
            for (var records = consumer.poll(Duration.ofSeconds(5)); !records.isEmpty() && printed < max;
                    records = consumer.poll(Duration.ofSeconds(5))) {
                for (var record : records) {
                    if (printed == max) {
                        break;
                    }
                    var line = new StringBuilder();
                    var fields = otherTopic
                            ? record.value().getSchema().getFields().stream().map(Schema.Field::name).toList()
                            : FIELDS;
                    for (String field : fields) {
                        line.append(field).append('=').append(record.value().get(field)).append(' ');
                    }
                    System.out.println(line.toString().strip());
                    printed++;
                }
            }
            System.out.println(printed + " event(s) printed");
        } catch (KafkaException e) {
            System.err.println("Cannot read " + topic + " at " + servers + ": " + e.getMessage());
            System.exit(1);
        }
    }

    private static String env(String name, String fallback) {
        String value = System.getenv(name);
        if (value == null || value.isBlank()) {
            value = DOTENV.get(name);
        }
        return value == null || value.isBlank() ? fallback : value;
    }

    private static final java.util.Map<String, String> DOTENV = loadDotenv();

    private static java.util.Map<String, String> loadDotenv() {
        // PrintEvents is a plain `main`, not a Spring app, so Spring's `spring.config.import` wiring
        // does not reach it. Read the root `.env` the adapter and application.yml both load, so an
        // override of KAFKA_BOOTSTRAP_SERVERS or SCHEMA_REGISTRY_URL in that file is honoured here
        // too (otherwise printEvents silently reads localhost:9092 while the live adapter reads the
        // override and the two disagree).
        java.util.Map<String, String> values = new java.util.HashMap<>();
        java.nio.file.Path envFile = java.nio.file.Paths.get(System.getProperty("user.dir"), ".env");
        if (!java.nio.file.Files.isRegularFile(envFile)) {
            return java.util.Map.copyOf(values);
        }
        try (var reader = java.nio.file.Files.newBufferedReader(envFile, java.nio.charset.StandardCharsets.UTF_8)) {
            String line;
            while ((line = reader.readLine()) != null) {
                String trimmed = line.strip();
                if (trimmed.isEmpty() || trimmed.startsWith("#")) {
                    continue;
                }
                int eq = trimmed.indexOf('=');
                if (eq > 0) {
                    String key = trimmed.substring(0, eq).strip();
                    String value = trimmed.substring(eq + 1).strip();
                    if (value.length() >= 2 && (value.startsWith("\"") && value.endsWith("\""))) {
                        value = value.substring(1, value.length() - 1);
                    }
                    values.put(key, value);
                }
            }
        } catch (java.io.IOException ignored) {
            // Silent fallback to env-only; the adapter's own error path surfaces real misconfiguration.
        }
        return java.util.Map.copyOf(values);
    }
}
