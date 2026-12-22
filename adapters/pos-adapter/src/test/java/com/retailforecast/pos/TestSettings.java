package com.retailforecast.pos;

import java.util.HashMap;
import java.util.Map;

import org.springframework.boot.context.properties.bind.Binder;
import org.springframework.boot.context.properties.source.MapConfigurationPropertySource;

/** Builds properties from a map, without the environment or any .env file. */
public final class TestSettings {

    private TestSettings() {
    }

    public static AdapterProperties properties(Map<String, String> values) {
        Map<String, String> prefixed = new HashMap<>();
        values.forEach((name, value) -> prefixed.put("adapter." + name, value));
        return new Binder(new MapConfigurationPropertySource(prefixed))
                .bindOrCreate("adapter", AdapterProperties.class);
    }

    public static AdapterProperties.Settings settings(Map<String, String> values) {
        return properties(values).validate();
    }
}
