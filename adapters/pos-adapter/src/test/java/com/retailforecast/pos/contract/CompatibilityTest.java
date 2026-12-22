package com.retailforecast.pos.contract;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/** The contracts must stay readable by consumers of the version on the base branch (BACKWARD). */
class CompatibilityTest {

    private static final Path CONTRACTS = Path.of("contracts/events");
    private static final String NAME = "retail.sales.line.v1.avsc";

    @Test
    void isCompatibleWithTheBaseBranch() throws IOException {
        String baseline = System.getenv("CONTRACT_BASELINE_DIR");
        boolean ci = "true".equals(System.getenv("CI"));
        assumeTrue(ci || (baseline != null && !baseline.isBlank()),
                "CONTRACT_BASELINE_DIR is not set: the base branch comparison is skipped");

        assertThat(ContractCompatibility.problems(CONTRACTS, baseline)).isEmpty();
    }

    @TempDir
    Path dir;

    private Path current;
    private Path baseline;

    private void fixtures(String change) throws IOException {
        current = Files.createDirectories(dir.resolve("current"));
        baseline = Files.createDirectories(dir.resolve("baseline"));
        String original = Files.readString(CONTRACTS.resolve(NAME));
        Files.writeString(baseline.resolve(NAME), original);
        Files.writeString(baseline.resolve("extracted.ok"), "");
        Files.writeString(current.resolve(NAME), change(original, change));
    }

    private static String change(String schema, String change) {
        String field = "{\"name\": \"event_ts\",";
        return switch (change) {
            case "none" -> schema;
            case "required" -> schema.replace(field, "{\"name\": \"channel\", \"type\": \"string\"},\n    " + field);
            case "optional" -> schema.replace(field,
                    "{\"name\": \"channel\", \"type\": [\"null\", \"string\"], \"default\": null},\n    " + field);
            case "scale" -> schema.replace("\"precision\": 10, \"scale\": 2", "\"precision\": 10, \"scale\": 3");
            case "precision" -> schema.replace("\"precision\": 10, \"scale\": 2", "\"precision\": 12, \"scale\": 2");
            case "logical" -> schema.replace("timestamp-millis", "timestamp-micros");
            default -> throw new IllegalArgumentException(change);
        };
    }

    @Test
    void acceptsAnOptionalField() throws IOException {
        fixtures("optional");

        assertThat(ContractCompatibility.problems(current, baseline.toString())).isEmpty();
    }

    @Test
    void rejectsARequiredFieldWithoutDefault() throws IOException {
        fixtures("required");

        assertThat(ContractCompatibility.problems(current, baseline.toString())).isNotEmpty();
    }

    @Test
    void rejectsAChangeOfScalePrecisionOrLogicalType() throws IOException {
        for (String change : new String[] {"scale", "precision", "logical"}) {
            fixtures(change);

            assertThat(ContractCompatibility.problems(current, baseline.toString())).as(change)
                    .anySatisfy(problem -> assertThat(problem).contains("logical type"));
        }
    }

    @Test
    void rejectsARemovedContract() throws IOException {
        fixtures("none");
        Files.delete(current.resolve(NAME));

        assertThat(ContractCompatibility.problems(current, baseline.toString()))
                .anySatisfy(problem -> assertThat(problem).contains("missing"));
    }

    @Test
    void acceptsAContractThatIsNewOnThisBranch() throws IOException {
        fixtures("none");
        Files.delete(baseline.resolve(NAME));

        assertThat(ContractCompatibility.problems(current, baseline.toString())).isEmpty();
    }

    @Test
    void failsClosedWhenTheBaselineWasNotExtracted() throws IOException {
        fixtures("none");
        Files.delete(baseline.resolve("extracted.ok"));

        assertThatThrownBy(() -> ContractCompatibility.problems(current, baseline.toString()))
                .hasMessageContaining("extracted.ok");
        assertThatThrownBy(() -> ContractCompatibility.problems(current, dir.resolve("nowhere").toString()))
                .hasMessageContaining("nowhere");
        assertThatThrownBy(() -> ContractCompatibility.problems(current, null))
                .hasMessageContaining("CONTRACT_BASELINE_DIR");
        assertThatThrownBy(() -> ContractCompatibility.problems(current, " "))
                .hasMessageContaining("CONTRACT_BASELINE_DIR");
    }
}
