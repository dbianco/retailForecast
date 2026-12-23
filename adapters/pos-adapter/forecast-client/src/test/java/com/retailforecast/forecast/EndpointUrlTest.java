package com.retailforecast.forecast;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

class EndpointUrlTest {

    private static final String TOKEN = "s3cret-token";

    @ParameterizedTest
    @ValueSource(strings = {"http://localhost:8077/invocations", "http://127.0.0.1:8077/invocations",
            "http://[::1]:8077/invocations", "https://localhost/invocations"})
    void aLoopbackHostNeedsNoTokenAndIsTheStandIn(String url) {
        var endpoint = EndpointUrl.parse(url, null);

        assertThat(endpoint.source()).isEqualTo("standin");
        assertThat(endpoint.token()).isNull();
    }

    @Test
    void anyOtherHostIsTheEndpointAndNeedsHttpsAndAToken() {
        var endpoint = EndpointUrl.parse(" https://adb.example.com/serving-endpoints/x/invocations ", " " + TOKEN + " ");

        assertThat(endpoint.source()).isEqualTo("endpoint");
        assertThat(endpoint.token()).isEqualTo(TOKEN);
        assertThat(endpoint.toString()).doesNotContain(TOKEN);
        assertThatThrownBy(() -> EndpointUrl.parse("https://adb.example.com/invocations", " "))
                .hasMessageContaining("FORECAST_ENDPOINT_TOKEN");
    }

    @ParameterizedTest
    @ValueSource(strings = {"http://adb.example.com/invocations", "ftp://localhost/x", "localhost:8077/invocations",
            "https://user:pw-in-url@adb.example.com/x", "http://user@localhost/x", "http://127.0.0.1.example.com/x",
            "https:///invocations", "not a url pw-in-url"})
    void rejectsAUrlWithoutRepeatingItOrTheToken(String url) {
        assertThatThrownBy(() -> EndpointUrl.parse(url, TOKEN))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("FORECAST_ENDPOINT_URL")
                .hasMessageNotContaining("pw-in-url")
                .hasMessageNotContaining(TOKEN);
    }

    @Test
    void requiresAUrl() {
        assertThatThrownBy(() -> EndpointUrl.parse(null, TOKEN)).hasMessageContaining("FORECAST_ENDPOINT_URL");
        assertThatThrownBy(() -> EndpointUrl.parse("", TOKEN)).hasMessageContaining("FORECAST_ENDPOINT_URL");
    }

    @Test
    void rejectsATokenThatCannotBeAHeaderWithoutRepeatingIt() {
        assertThatThrownBy(() -> EndpointUrl.parse("http://localhost/x", "abc\ndef"))
                .hasMessageContaining("FORECAST_ENDPOINT_TOKEN")
                .hasMessageNotContaining("abc");
    }
}
