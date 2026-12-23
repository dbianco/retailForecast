package com.retailforecast.pos.enrich;

import static org.assertj.core.api.Assertions.assertThat;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;

import com.retailforecast.forecast.HttpTransport;
import com.retailforecast.pos.basket.SalesLine;
import com.retailforecast.pos.run.RunSummary;
import org.apache.avro.generic.GenericRecord;
import org.apache.kafka.clients.producer.Callback;
import org.apache.kafka.clients.producer.MockProducer;
import org.apache.kafka.clients.producer.ProducerRecord;
import org.apache.kafka.clients.producer.RecordMetadata;
import org.apache.kafka.common.errors.SerializationException;
import org.apache.kafka.common.errors.TimeoutException;
import org.apache.kafka.common.serialization.Serializer;
import org.apache.kafka.common.serialization.StringSerializer;
import org.junit.jupiter.api.Test;

class ForecastEnrichmentTest {

    private static final Serializer<GenericRecord> VALUES = (topic, record) -> new byte[0];
    private static final Instant TS = Instant.parse("2026-11-24T20:59:59Z");

    private final FakeEndpoint endpoint = new FakeEndpoint();

    private static SalesLine line(String product, String basket) {
        return new SalesLine("S01", product, basket, 1, new BigDecimal("1.00"), new BigDecimal("0.0000"), TS);
    }

    private static final List<SalesLine> DAY = List.of(line("P001", "b1"), line("P001", "b2"), line("P002", "b1"));

    private MockProducer<String, GenericRecord> producer(boolean autoComplete) {
        return new MockProducer<>(autoComplete, new StringSerializer(), VALUES);
    }

    private RunSummary.Enrichment enrich(ForecastEnrichment enrichment) {
        enrichment.lookUpDay(DAY, () -> false);
        DAY.forEach(enrichment::publish);
        return enrichment.counts().orElseThrow();
    }

    private ForecastEnrichment enrichment(MockProducer<String, GenericRecord> producer) {
        return new KafkaForecastEnrichment(endpoint.client(), producer, "forecasts", "standin");
    }

    @Test
    void publishesOneEventPerLineAndAsksForARepeatedKeyOnce() {
        var producer = producer(true);

        var counts = enrich(enrichment(producer));

        assertThat(endpoint.requests).hasSize(1);
        assertThat(endpoint.requests.getFirst()).hasSize(2);
        assertThat(producer.history()).extracting(ProducerRecord::key).containsExactly("b1", "b2", "b1");
        assertThat(producer.history()).extracting(ProducerRecord::topic).containsOnly("forecasts");
        GenericRecord event = producer.history().getFirst().value();
        assertThat(event.getSchema().getName()).isEqualTo("SalesForecast");
        assertThat(event.get("store_id")).isEqualTo("S01");
        assertThat(event.get("product_id")).isEqualTo("P001");
        assertThat(event.get("basket_id")).isEqualTo("b1");
        assertThat(event.get("sale_date")).isEqualTo("2026-11-24");
        assertThat(event.get("event_ts")).isEqualTo(TS);
        assertThat(event.get("forecast_units")).isEqualTo(12.3);
        assertThat(event.get("p10")).isEqualTo(7.0);
        assertThat(event.get("p90")).isEqualTo(18.5);
        assertThat(event.get("forecast_source")).isEqualTo("standin");
        assertThat(counts).isEqualTo(new RunSummary.Enrichment(1, 3, 0, 0, 0, 0, 0, 0));
        assertThat(counts.failed()).isFalse();
    }

    @Test
    void countsLinesWithoutAForecastByReason() {
        endpoint.reply = records -> new HttpTransport.Reply(400, "feature date out of horizon");
        assertThat(enrich(enrichment(producer(true)))).isEqualTo(new RunSummary.Enrichment(1, 0, 0, 3, 0, 0, 0, 0))
                .matches(counts -> !counts.failed());

        endpoint.reply = records -> new HttpTransport.Reply(400, "no features for store_id, product_id, sale_date");
        assertThat(enrich(enrichment(producer(true)))).isEqualTo(new RunSummary.Enrichment(3, 0, 0, 0, 3, 0, 0, 0))
                .matches(RunSummary.Enrichment::failed);

        endpoint.reply = records -> new HttpTransport.Reply(401, "");
        assertThat(enrich(enrichment(producer(true)))).isEqualTo(new RunSummary.Enrichment(1, 0, 0, 0, 0, 0, 3, 0));

        endpoint.reply = records -> new HttpTransport.Reply(404, "");
        assertThat(enrich(enrichment(producer(true)))).isEqualTo(new RunSummary.Enrichment(1, 0, 0, 0, 0, 0, 0, 3));

        endpoint.reply = null;
        endpoint.unreachable = true;
        var counts = enrich(enrichment(producer(true)));
        assertThat(counts.notEnrichedUnreachable()).isEqualTo(3);
        assertThat(counts.failed()).isTrue();
    }

    @Test
    void aSynchronousErrorStopsEnrichedSendingOnly() {
        var producer = new MockProducer<String, GenericRecord>(true, new StringSerializer(), VALUES) {
            int sends;

            @Override
            public synchronized java.util.concurrent.Future<RecordMetadata> send(
                    ProducerRecord<String, GenericRecord> record, Callback callback) {
                sends++;
                throw new SerializationException("registry down");
            }
        };
        var enrichment = enrichment(producer);

        var counts = enrich(enrichment);

        assertThat(producer.sends).isEqualTo(1);
        assertThat(counts).isEqualTo(new RunSummary.Enrichment(1, 0, 3, 0, 0, 0, 0, 0));
        assertThat(enrichment.outstanding()).isZero();
        assertThat(enrichment.firstError()).containsInstanceOf(SerializationException.class);
    }

    @Test
    void aFailedCallbackStopsEnrichedSendingAndCountsTheRest() {
        var producer = producer(false);
        var enrichment = enrichment(producer);
        enrichment.lookUpDay(DAY, () -> false);
        enrichment.publish(DAY.get(0));
        producer.errorNext(new TimeoutException("expired"));
        enrichment.publish(DAY.get(1));
        enrichment.publish(DAY.get(2));

        assertThat(producer.history()).hasSize(1);
        assertThat(enrichment.counts().orElseThrow().eventsFailed()).isEqualTo(3);
    }

    @Test
    void unacknowledgedEventsCountAsFailed() {
        var enrichment = enrichment(producer(false));

        var counts = enrich(enrichment);

        assertThat(enrichment.outstanding()).isEqualTo(3);
        assertThat(counts.eventsPublished()).isZero();
        assertThat(counts.eventsFailed()).isEqualTo(3);
    }

    @Test
    void theNoOpDoesNothing() {
        ForecastEnrichment.NONE.lookUpDay(DAY, () -> false);
        ForecastEnrichment.NONE.publish(DAY.getFirst());

        assertThat(ForecastEnrichment.NONE.counts()).isEmpty();
        assertThat(endpoint.requests).isEmpty();
    }
}
