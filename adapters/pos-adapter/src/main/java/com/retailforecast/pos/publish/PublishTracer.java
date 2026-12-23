package com.retailforecast.pos.publish;

import java.time.Duration;
import java.util.function.LongSupplier;

import io.opentelemetry.api.GlobalOpenTelemetry;
import io.opentelemetry.api.common.AttributeKey;
import io.opentelemetry.api.trace.Span;
import io.opentelemetry.api.trace.StatusCode;
import io.opentelemetry.api.trace.Tracer;
import io.opentelemetry.context.Context;

/**
 * The adapter's own two spans of a publish (F13b): {@code sales.publish} until the broker answers, with the child
 * {@code sales.send} around the producer call. Only fixed values go in: no key, value or message text. The first publish
 * is traced, then at most one a second and {@value #MAXIMUM_TRACES} a run. Without a Java agent the spans are no-ops.
 * Used from the publishing thread; {@link Publish#end} may run on the producer's thread.
 */
final class PublishTracer {

    static final int MAXIMUM_TRACES = 500;
    private static final long GAP_NANOS = Duration.ofSeconds(1).toNanos();
    private static final AttributeKey<String> DESTINATION = AttributeKey.stringKey("messaging.destination.name");
    private static final AttributeKey<String> ERROR_TYPE = AttributeKey.stringKey("error.type");

    /** One publish, traced or not. */
    interface Publish {

        Publish UNTRACED = new Publish() {
            @Override
            public void send(Runnable send) {
                send.run();
            }

            @Override
            public void end(Exception failure) {
                // nothing was started
            }
        };

        void send(Runnable send);

        /** The broker's answer: {@code failure} is null when it accepted the record. */
        void end(Exception failure);
    }

    private final Tracer tracer;
    private final String topic;
    private final LongSupplier nanos;
    private int traced;
    private long lastTraced;

    PublishTracer(Tracer tracer, String topic, LongSupplier nanos) {
        this.tracer = tracer;
        this.topic = topic;
        this.nanos = nanos;
    }

    static PublishTracer global(String topic) {
        return new PublishTracer(GlobalOpenTelemetry.getTracer("pos-adapter"), topic, System::nanoTime);
    }

    Publish start() {
        long now = nanos.getAsLong();
        if (traced >= MAXIMUM_TRACES || (traced > 0 && now - lastTraced < GAP_NANOS)) {
            return Publish.UNTRACED;
        }
        traced++;
        lastTraced = now;
        Span root = tracer.spanBuilder("sales.publish").setNoParent().setAttribute(DESTINATION, topic).startSpan();
        return new Publish() {
            @Override
            public void send(Runnable send) {
                Span child = tracer.spanBuilder("sales.send").setParent(Context.root().with(root)).startSpan();
                try {
                    send.run();
                } finally {
                    child.end();
                }
            }

            @Override
            public void end(Exception failure) {
                if (failure != null) {
                    root.setStatus(StatusCode.ERROR);
                    root.setAttribute(ERROR_TYPE, failure.getClass().getName());
                }
                root.end();
            }
        };
    }
}
