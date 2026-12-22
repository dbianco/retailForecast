package com.retailforecast.pos.source;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.io.IOException;
import java.math.BigDecimal;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.time.YearMonth;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class SalesCsvReaderTest {

    private static final String HEADER = "sale_date,store_id,product_id,units_sold,unit_price,discount_pct,net_revenue\n";

    @TempDir
    Path dir;

    private void month(String name, String rows) throws IOException {
        Files.writeString(dir.resolve("sales_" + name + ".csv"), HEADER + rows);
    }

    @Test
    void listsOnlyTheMonthsOfTheRangeInOrder() throws IOException {
        month("2025_02", "");
        month("2025_01", "");
        month("2025_03", "");

        var reader = new SalesCsvReader(dir);

        assertThat(reader.months(LocalDate.of(2025, 2, 10), LocalDate.of(2025, 3, 1)))
                .containsExactly(YearMonth.of(2025, 2), YearMonth.of(2025, 3));
    }

    @Test
    void readsOneMonthAndCountsWhatItSkips() throws IOException {
        month("2025_01", """
                2025-01-01,S01,P001,42,9.63,0.0,404.46
                2025-01-01,,P002,3,9.63,0.0,28.89
                2025-01-01,S01,P003,-2,9.63,0.0,-19.26
                2025-01-01,S01,P004,0,9.63,0.15,0.0
                2025-01-01,,P005,-1,9.63,0.0,-9.63
                2025-01-02,S01,P001,1,9.63,0.0,9.63
                """);
        var counters = new SalesCsvReader.Counters();

        var rows = new SalesCsvReader(dir).readMonth(YearMonth.of(2025, 1),
                LocalDate.of(2025, 1, 1), LocalDate.of(2025, 1, 1), counters);

        assertThat(rows).containsExactly(new DailySalesRow(LocalDate.of(2025, 1, 1), "S01", "P001", 42,
                new BigDecimal("9.63"), new BigDecimal("0.0000")));
        assertThat(counters.rowsRead()).isEqualTo(5);
        assertThat(counters.skippedNoStore()).isEqualTo(2);
        assertThat(counters.skippedNegativeUnits()).isEqualTo(1);
        assertThat(counters.zeroUnits()).isEqualTo(1);
    }

    @Test
    void failsNamingTheFileAndLineOfAnUnparsableValue() throws IOException {
        month("2025_01", """
                2025-01-01,S01,P001,42,9.63,0.0,404.46
                2025-01-01,S01,P002,many,9.63,0.0,1
                """);

        assertThatThrownBy(() -> new SalesCsvReader(dir).readMonth(YearMonth.of(2025, 1),
                LocalDate.of(2025, 1, 1), LocalDate.of(2025, 1, 31), new SalesCsvReader.Counters()))
                .isInstanceOf(SalesDataException.class)
                .hasMessageContaining("sales_2025_01.csv")
                .hasMessageContaining("line 3");
    }

    @Test
    void failsOnAPriceThatDoesNotFitTheContractScale() throws IOException {
        month("2025_01", "2025-01-01,S01,P001,1,9.631,0.0,9.63\n");

        assertThatThrownBy(() -> new SalesCsvReader(dir).readMonth(YearMonth.of(2025, 1),
                LocalDate.of(2025, 1, 1), LocalDate.of(2025, 1, 31), new SalesCsvReader.Counters()))
                .isInstanceOf(SalesDataException.class)
                .hasMessageContaining("line 2");
    }
}
