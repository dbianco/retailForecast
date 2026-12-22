package com.retailforecast.pos.publish;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.math.BigDecimal;
import java.time.Duration;
import java.time.Instant;
import java.util.concurrent.atomic.AtomicReference;

import com.retailforecast.pos.TestSettings;
import com.retailforecast.pos.basket.SalesLine;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.MockProducer;
import org.apache.kafka.common.serialization.Serializer;
import org.apache.kafka.common.serialization.StringSerializer;
import org.junit.jupiter.api.Test;

class EventPublisherTest {

    private static final SalesLine LINE = new SalesLine("S01", "P001", "S01-20261124-0001", 2,
            new BigDecimal("9.63"), new BigDecimal("0.0000"), Instant.parse("2026-11-24T09:00:00Z"));

    private static final Serializer<GenericRecord> VALUES = (topic, record) -> new byte[0];

    private final AtomicReference<Duration> closedWith = new AtomicReference<>();

    private MockProducer<String, GenericRecord> producer(boolean autoComplete) {
        return new MockProducer<>(autoComplete, new StringSerializer(), VALUES) {
            @Override
            public void flush() {
                throw new AssertionError("flush has no time limit and must not be called");
            }

            @Override
            public void close(Duration timeout) {
                closedWith.set(timeout);
            }
        };
    }

    @Test
    void publishesTheRecordKeyedByBasketWithDecimalsAtTheContractScale() {
        var producer = producer(true);
        var publisher = new EventPublisher(producer, "topic");

        publisher.publish(LINE);

        var sent = producer.history().getFirst();
        assertThat(sent.topic()).isEqualTo("topic");
        assertThat(sent.key()).isEqualTo("S01-20261124-0001");
        assertThat(sent.value().get("store_id")).isEqualTo("S01");
        assertThat(sent.value().get("product_id")).isEqualTo("P001");
        assertThat(sent.value().get("basket_id")).isEqualTo("S01-20261124-0001");
        assertThat(sent.value().get("qty")).isEqualTo(2);
        assertThat(sent.value().get("unit_price")).isEqualTo(new BigDecimal("9.63"));
        assertThat(sent.value().get("discount_pct")).isEqualTo(new BigDecimal("0.0000"));
        assertThat(sent.value().get("event_ts")).isEqualTo(LINE.eventTs());
        assertThat(publisher.acknowledged()).isEqualTo(1);
        assertThat(publisher.outstanding()).isZero();
    }

    @Test
    void refusesToSendAfterTheFirstError() {
        var producer = producer(false);
        var publisher = new EventPublisher(producer, "topic");
        publisher.publish(LINE);
        publisher.publish(LINE);
        producer.errorNext(new IllegalStateException("broker gone"));

        assertThatThrownBy(() -> publisher.publish(LINE)).isInstanceOf(PublishException.class)
                .hasRootCauseMessage("broker gone");
        assertThat(publisher.failed()).isEqualTo(1);
        assertThat(publisher.outstanding()).isEqualTo(1);
        assertThat(producer.history()).hasSize(2);
    }

    @Test
    void reportsTheEarliestDayThatIsNotConfirmed() {
        var producer = producer(false);
        var publisher = new EventPublisher(producer, "topic");
        publisher.publish(LINE);
        producer.errorNext(new IllegalStateException("broker gone"));

        assertThat(publisher.earliestUnconfirmedDay()).hasValue(java.time.LocalDate.of(2026, 11, 24));
    }

    @Test
    void closesWithinTheGivenTime() {
        var publisher = new EventPublisher(producer(true), "topic");

        publisher.close(Duration.ofSeconds(15));

        assertThat(closedWith.get()).isEqualTo(Duration.ofSeconds(15));
    }

    @Test
    void configuresALocalProducerForSafeDelivery() {
        var config = EventPublisher.producerConfig(TestSettings.settings(java.util.Map.of()));

        assertThat(config).containsEntry("acks", "all")
                .containsEntry("enable.idempotence", true)
                .containsEntry("max.block.ms", 10_000)
                .containsEntry("delivery.timeout.ms", 60_000)
                .containsEntry("auto.register.schemas", true)
                .containsEntry("avro.use.logical.type.converters", true)
                .doesNotContainKeys("security.protocol", "sasl.jaas.config");
    }
}
