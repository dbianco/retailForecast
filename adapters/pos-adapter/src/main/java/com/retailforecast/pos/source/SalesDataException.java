package com.retailforecast.pos.source;

/** A source file cannot be read; the message names the file and, for a bad value, the line. */
public class SalesDataException extends RuntimeException {

    public SalesDataException(String message, Throwable cause) {
        super(message, cause);
    }
}
