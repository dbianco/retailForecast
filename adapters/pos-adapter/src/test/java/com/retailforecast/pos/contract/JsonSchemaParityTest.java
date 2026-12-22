package com.retailforecast.pos.contract;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.nio.file.Path;
import java.util.regex.Pattern;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.apache.avro.LogicalTypes;
import org.apache.avro.Schema;
import org.junit.jupiter.api.Test;

/** The committed JSON Schema copy must say what the Avro contract says. */
class JsonSchemaParityTest {

    private static final ObjectMapper MAPPER = new ObjectMapper();
    private static final Path AVRO = Path.of("contracts/events/retail.sales.line.v1.avsc");
    private static final Path JSON = Path.of("contracts/events/retail.sales.line.v1.schema.json");

    @Test
    void matchesTheSchemaDerivedFromAvro() throws IOException {
        assertThat(MAPPER.readTree(JSON.toFile())).isEqualTo(derive(new Schema.Parser().parse(AVRO.toFile())));
    }

    @Test
    void encodesPrecisionAndScaleInTheDecimalPattern() throws IOException {
        JsonNode properties = MAPPER.readTree(JSON.toFile()).get("properties");
        var discount = Pattern.compile(properties.get("discount_pct").get("pattern").asText());
        var price = Pattern.compile(properties.get("unit_price").get("pattern").asText());

        assertThat(discount.matcher("0.1500").matches()).isTrue();
        assertThat(discount.matcher("0.15").matches()).isFalse();
        assertThat(discount.matcher("10.0000").matches()).isFalse();
        assertThat(price.matcher("12345678.90").matches()).isTrue();
        assertThat(price.matcher("123456789.00").matches()).isFalse();
    }

    private static ObjectNode derive(Schema record) {
        ObjectNode root = MAPPER.createObjectNode();
        root.put("$schema", "https://json-schema.org/draft/2020-12/schema");
        root.put("title", record.getFullName());
        root.put("description", record.getDoc());
        root.put("type", "object");
        var required = root.putArray("required");
        ObjectNode properties = root.putObject("properties");
        for (Schema.Field field : record.getFields()) {
            required.add(field.name());
            ObjectNode property = properties.putObject(field.name());
            describe(field.schema(), property);
            if (field.doc() != null) {
                property.put("description", field.doc());
            }
        }
        return root;
    }

    private static void describe(Schema type, ObjectNode property) {
        if (type.getLogicalType() instanceof LogicalTypes.Decimal decimal) {
            property.put("type", "string");
            property.put("pattern", "^-?(0|[1-9][0-9]{0,%d})\\.[0-9]{%d}$"
                    .formatted(decimal.getPrecision() - decimal.getScale() - 1, decimal.getScale()));
        } else if (type.getLogicalType() != null && type.getLogicalType().getName().equals("timestamp-millis")) {
            property.put("type", "string");
            property.put("format", "date-time");
        } else if (type.getLogicalType() == null && type.getType() == Schema.Type.STRING) {
            property.put("type", "string");
        } else if (type.getLogicalType() == null && type.getType() == Schema.Type.INT) {
            property.put("type", "integer");
        } else {
            // A new kind of field needs a decision about its JSON form.
            throw new AssertionError("No JSON mapping for " + type);
        }
    }
}
