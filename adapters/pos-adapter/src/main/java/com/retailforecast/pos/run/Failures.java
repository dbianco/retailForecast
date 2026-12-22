package com.retailforecast.pos.run;

import com.retailforecast.pos.ConfigurationException;
import io.confluent.kafka.schemaregistry.client.rest.exceptions.RestClientException;
import org.apache.kafka.common.config.ConfigException;
import org.apache.kafka.common.errors.AuthenticationException;
import org.apache.kafka.common.errors.AuthorizationException;

/** Tells a configuration or credentials problem (exit 2) from a delivery or data problem (exit 1). */
final class Failures {

    private Failures() {
    }

    static int exitCode(Throwable failure) {
        for (Throwable cause = failure; cause != null; cause = cause.getCause()) {
            if (cause instanceof ConfigurationException || cause instanceof ConfigException
                    || cause instanceof AuthenticationException || cause instanceof AuthorizationException
                    || cause instanceof RestClientException rest
                            && (rest.getStatus() == 401 || rest.getStatus() == 403)) {
                return 2;
            }
        }
        return 1;
    }

    /** The messages of the whole chain: the outer one alone rarely names the problem. */
    static String describe(Throwable failure) {
        StringBuilder text = new StringBuilder();
        for (Throwable cause = failure; cause != null; cause = cause.getCause()) {
            if (!text.isEmpty()) {
                text.append(" <- ");
            }
            text.append(cause.getClass().getSimpleName()).append(": ").append(cause.getMessage());
        }
        return text.toString();
    }
}
