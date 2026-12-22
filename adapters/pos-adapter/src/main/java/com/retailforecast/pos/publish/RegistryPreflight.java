package com.retailforecast.pos.publish;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import com.retailforecast.pos.AdapterProperties.Settings;
import com.retailforecast.pos.ConfigurationException;
import io.confluent.kafka.schemaregistry.avro.AvroSchema;
import io.confluent.kafka.schemaregistry.avro.AvroSchemaProvider;
import io.confluent.kafka.schemaregistry.client.CachedSchemaRegistryClient;
import io.confluent.kafka.schemaregistry.client.rest.exceptions.RestClientException;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.Producer;

/** Fails fast, before any data is read, when the broker, the registry or the credentials are wrong. */
public class RegistryPreflight {

    private final Settings settings;

    public RegistryPreflight(Settings settings) {
        this.settings = settings;
    }

    public void check(Producer<String, GenericRecord> producer) {
        producer.partitionsFor(settings.topic());
        Map<String, Object> config = new HashMap<>(Map.of("http.connect.timeout.ms", 5_000,
                "http.read.timeout.ms", 5_000));
        if (settings.cloud()) {
            config.putAll(EventPublisher.registryAuth(settings));
        }
        String subject = settings.topic() + "-value";
        try (var registry = new CachedSchemaRegistryClient(settings.schemaRegistryUrl(), 10,
                List.of(new AvroSchemaProvider()), config)) {
            if (settings.cloud()) {
                registry.getVersion(subject, new AvroSchema(EventContract.SCHEMA));
            } else {
                registry.getAllSubjects();
            }
        } catch (RestClientException e) {
            if (e.getStatus() == 404) {
                throw new ConfigurationException("The contract is not registered under subject " + subject
                        + "; an administrator registers it (see the adapter README)");
            }
            throw new RegistryException(e);
        } catch (IOException e) {
            throw new UncheckedIOException("The schema registry cannot be reached", e);
        }
    }
}
