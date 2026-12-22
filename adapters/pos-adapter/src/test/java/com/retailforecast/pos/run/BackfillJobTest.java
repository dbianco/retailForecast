package com.retailforecast.pos.run;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;

import com.retailforecast.pos.TestSettings;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.MockProducer;
import org.apache.kafka.common.errors.SaslAuthenticationException;
import org.apache.kafka.common.serialization.Serializer;
import org.apache.kafka.common.serialization.StringSerializer;
import org.junit.jupiter.api.Test;

class BackfillJobTest {

    private static final Serializer<GenericRecord> VALUES = (topic, record) -> new byte[0];

    @Test
    void theLingerKeepsTheExitCodeOfTheRunAndEndsOnAStop() throws IOException {
        int port;
        try (var socket = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))) {
            port = socket.getLocalPort();
        }
        var properties = TestSettings.properties(Map.of("metrics-port", String.valueOf(port),
                "metrics-linger-seconds", "3600"));
        var checks = new AtomicInteger();

        // The preflight refuses the credentials (exit 2); the stop arrives while the endpoint lingers.
        int exitCode = new BackfillJob(properties).run(properties.validate(),
                () -> new MockProducer<>(true, new StringSerializer(), VALUES),
                producer -> {
                    throw new SaslAuthenticationException("refused");
                },
                () -> checks.incrementAndGet() > 5);

        assertThat(exitCode).isEqualTo(2);
    }
}
