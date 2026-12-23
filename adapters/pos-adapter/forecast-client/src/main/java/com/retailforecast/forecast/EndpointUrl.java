package com.retailforecast.forecast;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.Set;

/**
 * The invocations URL and its token. {@code https} is required for every host but the local machine, and the token for
 * every host but the local machine. No message repeats the URL or the token.
 */
public record EndpointUrl(URI uri, String token, boolean loopback) {

    private static final Set<String> LOCAL_HOSTS = Set.of("localhost", "127.0.0.1", "[::1]");
    private static final String URL_PROBLEM =
            "FORECAST_ENDPOINT_URL must be an https URL (http only for this machine) without credentials in it";

    public static EndpointUrl parse(String url, String token) {
        if (url == null || url.isBlank()) {
            throw new IllegalArgumentException("FORECAST_ENDPOINT_URL is required to add forecasts");
        }
        URI uri;
        try {
            uri = new URI(url.strip());
        } catch (URISyntaxException e) {
            throw new IllegalArgumentException(URL_PROBLEM);
        }
        String host = uri.getHost();
        boolean loopback = host != null && LOCAL_HOSTS.contains(host.toLowerCase(java.util.Locale.ROOT));
        boolean schemeAllowed = "https".equalsIgnoreCase(uri.getScheme())
                || loopback && "http".equalsIgnoreCase(uri.getScheme());
        if (host == null || uri.getUserInfo() != null || !schemeAllowed) {
            throw new IllegalArgumentException(URL_PROBLEM);
        }
        String secret = token == null || token.isBlank() ? null : token.strip();
        if (secret != null && !secret.chars().allMatch(c -> c > 0x20 && c < 0x7f)) {
            throw new IllegalArgumentException("FORECAST_ENDPOINT_TOKEN must be printable characters without spaces");
        }
        if (secret == null && !loopback) {
            throw new IllegalArgumentException("FORECAST_ENDPOINT_TOKEN is required for an endpoint on another machine");
        }
        return new EndpointUrl(uri, secret, loopback);
    }

    /** The {@code forecast_source} of answers from this URL: a local answer never passes as the served model's. */
    public String source() {
        return loopback ? "standin" : "endpoint";
    }

    @Override
    public String toString() {
        return "EndpointUrl[source=" + source() + "]";
    }
}
