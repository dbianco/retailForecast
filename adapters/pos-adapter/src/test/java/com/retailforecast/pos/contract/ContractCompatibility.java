package com.retailforecast.pos.contract;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.stream.Stream;

import io.confluent.kafka.schemaregistry.avro.AvroSchema;
import org.apache.avro.LogicalTypes;
import org.apache.avro.Schema;

/**
 * The registry's own BACKWARD rule, plus one it does not apply: the logical type, precision and scale of a field
 * are frozen within a major version, because old readers would silently misread the values.
 */
final class ContractCompatibility {

    private ContractCompatibility() {
    }

    /** Throws when there is nothing trustworthy to compare against: the check must not pass by default. */
    static List<String> problems(Path contracts, String baselineDir) throws IOException {
        if (baselineDir == null || baselineDir.isBlank()) {
            throw new IllegalStateException("CONTRACT_BASELINE_DIR is not set");
        }
        Path baseline = Path.of(baselineDir);
        if (!Files.isRegularFile(baseline.resolve("extracted.ok"))) {
            throw new IllegalStateException("No extracted.ok in " + baseline + ": the baseline was not extracted");
        }
        List<Path> previous;
        try (Stream<Path> files = Files.list(baseline)) {
            previous = files.filter(f -> f.toString().endsWith(".avsc")).sorted().toList();
        }
        List<String> problems = new ArrayList<>();
        for (Path file : previous) {
            String name = file.getFileName().toString();
            Path current = contracts.resolve(name);
            if (!Files.isRegularFile(current)) {
                problems.add(name + " is on the base branch and missing now; a breaking change is a new version file");
                continue;
            }
            var oldSchema = new AvroSchema(Files.readString(file));
            var newSchema = new AvroSchema(Files.readString(current));
            newSchema.isBackwardCompatible(oldSchema).forEach(error -> problems.add(name + ": " + error));
            frozenTypes(name, "", oldSchema.rawSchema(), newSchema.rawSchema(), problems);
        }
        return problems;
    }

    private static void frozenTypes(String file, String path, Schema before, Schema after, List<String> problems) {
        if (!Objects.equals(logical(before), logical(after))) {
            problems.add("%s: logical type of %s changed from %s to %s".formatted(file, path, logical(before),
                    logical(after)));
        }
        if (before.getType() == Schema.Type.RECORD && after.getType() == Schema.Type.RECORD) {
            for (Schema.Field field : before.getFields()) {
                Schema.Field now = after.getField(field.name());
                if (now == null) {
                    // A matching field may exist in the new schema under an Avro alias (a rename): resolve it by
                    // scanning the new schema's fields for one whose aliases include this field's name. Without this
                    // step a rename that also changed decimal(10,2) precision/scale would slip past the check.
                    for (Schema.Field candidate : after.getFields()) {
                        if (candidate.aliases().contains(field.name())) {
                            now = candidate;
                            break;
                        }
                    }
                }
                if (now != null) {
                    frozenTypes(file, path + "/" + field.name(), field.schema(), now.schema(), problems);
                }
            }
        }
        if (before.getType() == Schema.Type.UNION && after.getType() == Schema.Type.UNION) {
            // Recurse into union branches so a nullable decimal (union {null, decimal(5,4)}) is still
            // compared for a precision/scale change. Pair non-null branches by their Avro type name.
            var beforeBranches = before.getTypes().stream()
                    .filter(s -> s.getType() != Schema.Type.NULL)
                    .collect(java.util.stream.Collectors.toMap(s -> s.getType().getName(), s -> s, (a, b) -> a));
            for (Schema branchAfter : after.getTypes()) {
                if (branchAfter.getType() == Schema.Type.NULL) {
                    continue;
                }
                Schema branchBefore = beforeBranches.get(branchAfter.getType().getName());
                if (branchBefore != null) {
                    frozenTypes(file, path + "/" + branchAfter.getType().getName(), branchBefore, branchAfter, problems);
                }
            }
        }
    }

    private static String logical(Schema schema) {
        var type = schema.getLogicalType();
        if (type instanceof LogicalTypes.Decimal decimal) {
            return "decimal(%d,%d)".formatted(decimal.getPrecision(), decimal.getScale());
        }
        return type == null ? null : type.getName();
    }
}
