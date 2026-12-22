package com.retailforecast.pos.publish;

/** The schema registry answered with an error. */
public class RegistryException extends RuntimeException {

    public RegistryException(Throwable cause) {
        super("The schema registry refused the request: " + cause.getMessage(), cause);
    }
}
