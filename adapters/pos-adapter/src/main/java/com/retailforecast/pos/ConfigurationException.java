package com.retailforecast.pos;

/** A setting is missing or wrong. The message names the variable, never a secret value. */
public class ConfigurationException extends RuntimeException {

    public ConfigurationException(String message) {
        super(message);
    }
}
