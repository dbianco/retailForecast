package com.retailforecast.pos.basket;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Collectors;

import com.retailforecast.pos.source.DailySalesRow;
import org.junit.jupiter.api.Test;

class BasketBuilderTest {

    private static final LocalDate DAY = LocalDate.of(2026, 11, 24);

    private static DailySalesRow row(LocalDate date, String store, String product, int units) {
        return new DailySalesRow(date, store, product, units, new BigDecimal("9.63"), new BigDecimal("0.1500"));
    }

    private static List<DailySalesRow> day(LocalDate date) {
        return List.of(row(date, "S01", "P002", 3), row(date, "S01", "P001", 42), row(date, "S01", "P003", 1));
    }

    private final BasketBuilder builder = new BasketBuilder(42);

    @Test
    void splitsEveryRowIntoQuantitiesOfOneToFourThatAddUp() {
        var lines = builder.build(day(DAY));

        assertThat(lines).allSatisfy(line -> assertThat(line.qty()).isBetween(1, 4));
        var units = lines.stream().collect(Collectors.groupingBy(SalesLine::productId,
                Collectors.summingInt(SalesLine::qty)));
        assertThat(units).containsEntry("P001", 42).containsEntry("P002", 3).containsEntry("P003", 1);
    }

    @Test
    void putsAProductAtMostOnceInABasketAndNumbersBasketsWithoutGaps() {
        var lines = builder.build(day(DAY));

        assertThat(lines.stream().map(line -> line.basketId() + "|" + line.productId())).doesNotHaveDuplicates();
        var ids = lines.stream().map(SalesLine::basketId).distinct().toList();
        for (int i = 0; i < ids.size(); i++) {
            assertThat(ids.get(i)).isEqualTo("S01-20261124-%04d".formatted(i + 1));
        }
    }

    @Test
    void ordersByBasketThenProduct() {
        var keys = builder.build(day(DAY)).stream().map(line -> line.basketId() + "|" + line.productId()).toList();

        assertThat(keys).isSorted();
    }

    @Test
    void spreadsBasketTimesOverTheBusinessDay() {
        var lines = builder.build(day(DAY));

        Instant open = DAY.atTime(LocalTime.of(9, 0)).toInstant(ZoneOffset.UTC);
        Instant close = DAY.atTime(LocalTime.of(21, 0)).toInstant(ZoneOffset.UTC);
        assertThat(lines.getFirst().eventTs()).isEqualTo(open);
        assertThat(lines).allSatisfy(line -> assertThat(line.eventTs()).isBetween(open, close).isBefore(close));
        assertThat(lines.stream().collect(Collectors.groupingBy(SalesLine::basketId,
                Collectors.mapping(SalesLine::eventTs, Collectors.toSet()))).values())
                .allSatisfy(times -> assertThat(times).hasSize(1));
    }

    @Test
    void keepsStoreAndPriceFieldsFromTheRow() {
        assertThat(builder.build(day(DAY))).allSatisfy(line -> {
            assertThat(line.storeId()).isEqualTo("S01");
            assertThat(line.unitPrice()).isEqualTo(new BigDecimal("9.63"));
            assertThat(line.discountPct()).isEqualTo(new BigDecimal("0.1500"));
        });
    }

    @Test
    void givesTheSameDayTheSameEventsInAnyRangeAndAnyInputOrder() {
        var alone = builder.build(day(DAY));
        var reversed = new ArrayList<>(day(DAY));
        java.util.Collections.reverse(reversed);
        var wider = new ArrayList<>(day(DAY.minusDays(1)));
        wider.addAll(reversed);
        wider.addAll(day(DAY.plusDays(1)));

        assertThat(builder.build(day(DAY))).isEqualTo(alone);
        assertThat(builder.build(wider).stream()
                .filter(line -> line.basketId().startsWith("S01-20261124"))).containsExactlyElementsOf(alone);
    }

    @Test
    void changesGroupingWithTheSeed() {
        assertThat(new BasketBuilder(43).build(day(DAY))).isNotEqualTo(builder.build(day(DAY)));
    }

    @Test
    void ordersByDateThenStore() {
        var lines = builder.build(List.of(row(DAY.plusDays(1), "S01", "P001", 1), row(DAY, "S02", "P001", 1),
                row(DAY, "S01", "P001", 1)));

        assertThat(lines).extracting(SalesLine::basketId)
                .containsExactly("S01-20261124-0001", "S02-20261124-0001", "S01-20261125-0001");
    }

    @Test
    void matchesTheGoldenOutput() throws IOException {
        String actual = builder.build(day(DAY)).stream()
                .map(line -> String.join(",", line.basketId(), line.productId(), Integer.toString(line.qty()),
                        line.eventTs().toString()))
                .collect(Collectors.joining("\n", "", "\n"));

        try (var golden = getClass().getResourceAsStream("/golden/s01-2026-11-24-seed42.csv")) {
            assertThat(golden).as("golden file; actual output:%n%s", actual).isNotNull();
            assertThat(actual).isEqualTo(new String(golden.readAllBytes(), StandardCharsets.UTF_8));
        }
    }
}
