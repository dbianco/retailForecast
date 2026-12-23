package com.retailforecast.pos.publish;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.math.BigDecimal;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.concurrent.atomic.AtomicLong;

import com.retailforecast.pos.basket.SalesLine;
import io.opentelemetry.api.trace.SpanId;
import io.opentelemetry.api.trace.StatusCode;
import io.opentelemetry.sdk.testing.exporter.InMemorySpanExporter;
import io.opentelemetry.sdk.trace.SdkTracerProvider;
import io.opentelemetry.sdk.trace.data.SpanData;
import io.opentelemetry.sdk.trace.export.SimpleSpanProcessor;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.MockProducer;
import org.apache.kafka.common.serialization.Serializer;
import org.apache.kafka.common.serialization.StringSerializer;
import org.junit.jupiter.api.Test;

class PublishTracerTest {

    private static final String TOPIC = "retail.sales.line.v1";
    private static final Serializer<GenericRecord> VALUES = (topic, record) -> new byte[0];
    private static final long SECOND = Duration.ofSeconds(1).toNanos();

    private final InMemorySpanExporter exported = InMemorySpanExporter.create();
    private final SdkTracerProvider provider = SdkTracerProvider.builder()
            .addSpanProcessor(SimpleSpanProcessor.create(exported))
            .build();
    private final AtomicLong nanos = new AtomicLong(123);

    private PublishTracer tracer() {
        return new PublishTracer(provider.get("test"), TOPIC, nanos::get);
    }

    private static SalesLine line() {
        return new SalesLine("S01", "P001", "S01-20261124-0001", 2, new BigDecimal("9.63"), new BigDecimal("0.0000"),
                Instant.parse("2026-11-24T09:00:00Z"));
    }

    private static MockProducer<String, GenericRecord> producer(boolean autoComplete) {
        return new MockProducer<>(autoComplete, new StringSerializer(), VALUES);
    }

    private List<SpanData> spans(String name) {
        return exported.getFinishedSpanItems().stream().filter(span -> span.getName().equals(name)).toList();
    }

    @Test
    void aPublishIsARootSpanWithOneChildAndOnlyFixedAttributes() {
        var publisher = new EventPublisher(producer(true), TOPIC, tracer());

        publisher.publish(line());

        assertThat(exported.getFinishedSpanItems()).hasSize(2);
        SpanData root = spans("sales.publish").get(0);
        SpanData child = spans("sales.send").get(0);
        assertThat(root.getParentSpanId()).isEqualTo(SpanId.getInvalid());
        assertThat(child.getParentSpanId()).isEqualTo(root.getSpanId());
        assertThat(child.getTraceId()).isEqualTo(root.getTraceId());
        assertThat(root.getAttributes().asMap()).hasSize(1);
        assertThat(root.getAttributes().asMap().values()).containsExactly(TOPIC);
        assertThat(child.getAttributes().isEmpty()).isTrue();
        assertThat(root.getStatus().getStatusCode()).isEqualTo(StatusCode.UNSET);
    }

    @Test
    void theRootEndsWhenTheBrokerAnswers() {
        var producer = producer(false);
        var publisher = new EventPublisher(producer, TOPIC, tracer());

        publisher.publish(line());
        assertThat(spans("sales.send")).hasSize(1);
        assertThat(spans("sales.publish")).isEmpty();

        producer.completeNext();

        assertThat(spans("sales.publish")).hasSize(1);
    }

    @Test
    void aFailedDeliveryCarriesTheExceptionClassOnly() {
        var producer = producer(false);
        var publisher = new EventPublisher(producer, TOPIC, tracer());
        publisher.publish(line());

        producer.errorNext(new IllegalStateException("secret text with S01-20261124-0001"));

        SpanData root = spans("sales.publish").get(0);
        assertThat(root.getStatus().getStatusCode()).isEqualTo(StatusCode.ERROR);
        assertThat(root.getStatus().getDescription()).isEmpty();
        assertThat(root.getAttributes().asMap().values()).map(Object::toString)
                .containsExactlyInAnyOrder(TOPIC, IllegalStateException.class.getName());
        assertThat(root.getEvents()).isEmpty();
        assertThat(exported.getFinishedSpanItems().toString()).doesNotContain("secret text", "S01-20261124-0001");
    }

    @Test
    void aSendThatThrowsEndsBothSpansAndKeepsTheException() {
        var failure = new IllegalArgumentException("refused");
        var producer = producer(true);
        producer.sendException = failure;
        var publisher = new EventPublisher(producer, TOPIC, tracer());

        assertThatThrownBy(() -> publisher.publish(line())).isSameAs(failure);

        assertThat(spans("sales.send")).hasSize(1);
        assertThat(spans("sales.publish").get(0).getStatus().getStatusCode()).isEqualTo(StatusCode.ERROR);
        assertThat(publisher.outstanding()).isZero();
    }

    @Test
    void theFirstPublishIsTracedThenAtMostOneASecond() {
        var publisher = new EventPublisher(producer(true), TOPIC, tracer());

        publisher.publish(line());
        publisher.publish(line());
        nanos.addAndGet(SECOND - 1);
        publisher.publish(line());
        assertThat(spans("sales.publish")).hasSize(1);

        nanos.addAndGet(1);
        publisher.publish(line());

        assertThat(spans("sales.publish")).hasSize(2);
        assertThat(publisher.acknowledged()).isEqualTo(4);
    }

    @Test
    void atMostFiveHundredPublishesOfARunAreTraced() {
        var publisher = new EventPublisher(producer(true), TOPIC, tracer());

        for (int i = 0; i < 600; i++) {
            publisher.publish(line());
            nanos.addAndGet(SECOND);
        }

        assertThat(spans("sales.publish")).hasSize(500);
        assertThat(spans("sales.send")).hasSize(500);
    }

    @Test
    void tracingChangesNoRecordCountOrHeader() {
        var plain = producer(true);
        var traced = producer(true);
        var without = new EventPublisher(plain, TOPIC);
        var with = new EventPublisher(traced, TOPIC, tracer());

        without.publish(line());
        with.publish(line());

        assertThat(traced.history()).hasSize(1);
        assertThat(traced.history().get(0).headers().toArray()).isEmpty();
        assertThat(traced.history().get(0).key()).isEqualTo(plain.history().get(0).key());
        assertThat(traced.history().get(0).value()).isEqualTo(plain.history().get(0).value());
        assertThat(with.acknowledged()).isEqualTo(without.acknowledged());
    }
}
