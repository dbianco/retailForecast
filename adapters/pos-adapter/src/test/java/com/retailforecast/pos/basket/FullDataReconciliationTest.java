package com.retailforecast.pos.basket;

import static org.assertj.core.api.Assertions.assertThat;

import java.nio.file.Path;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;

import com.retailforecast.pos.source.DailySalesRow;
import com.retailforecast.pos.source.SalesCsvReader;
import org.junit.jupiter.api.Test;

/** Over all of the committed data (about 2.5 million events), one month at a time. */
class FullDataReconciliationTest {

    @Test
    void reconcilesEveryStoreProductAndDayAndKeepsThePublicationOrder() {
        var reader = new SalesCsvReader(Path.of("data/sales"));
        var builder = new BasketBuilder(42);
        var counters = new SalesCsvReader.Counters();
        var from = LocalDate.of(2025, 1, 1);
        var to = LocalDate.of(2026, 11, 30);
        var mismatches = new ArrayList<String>();
        var outOfOrder = new ArrayList<String>();
        String previous = "";
        long rows = 0;

        for (var month : reader.months(from, to)) {
            var source = reader.readMonth(month, from, to, counters);
            Map<String, Integer> expected = new HashMap<>();
            for (DailySalesRow row : source) {
                expected.merge(key(row.saleDate(), row.storeId(), row.productId()), row.unitsSold(), Integer::sum);
                rows++;
            }
            Map<String, Integer> actual = new HashMap<>();
            for (SalesLine line : builder.build(source)) {
                var day = LocalDate.ofInstant(line.eventTs(), java.time.ZoneOffset.UTC);
                actual.merge(key(day, line.storeId(), line.productId()), line.qty(), Integer::sum);
                String order = day + "|" + line.basketId() + "|" + line.productId();
                if (order.compareTo(previous) <= 0) {
                    outOfOrder.add(order);
                }
                previous = order;
            }
            expected.forEach((k, units) -> {
                if (!units.equals(actual.get(k))) {
                    mismatches.add(k);
                }
            });
            assertThat(actual.keySet()).isEqualTo(expected.keySet());
        }

        assertThat(mismatches).isEmpty();
        assertThat(outOfOrder).isEmpty();
        assertThat(rows).isGreaterThan(300_000);
        assertThat(counters.rowsRead()).isEqualTo(335_520);
        assertThat(counters.skippedNoStore()).isEqualTo(167);
        assertThat(counters.skippedNegativeUnits()).isEqualTo(168);
        assertThat(counters.zeroUnits()).isEqualTo(4_888);
    }

    private static String key(LocalDate date, String store, String product) {
        return date + "|" + store + "|" + product;
    }
}
