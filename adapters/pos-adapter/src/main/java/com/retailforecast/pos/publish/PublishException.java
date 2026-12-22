package com.retailforecast.pos.publish;

/** An earlier event could not be delivered, so the run stops. */
public class PublishException extends RuntimeException {

    public PublishException(Throwable cause) {
        super("An event could not be delivered: " + cause.getMessage(), cause);
    }
}
