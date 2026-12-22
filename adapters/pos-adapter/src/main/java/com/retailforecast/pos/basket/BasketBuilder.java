package com.retailforecast.pos.basket;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.stream.IntStream;

import com.retailforecast.pos.source.DailySalesRow;

/**
 * Splits daily rows into synthetic baskets. Pure and deterministic: each store and day has its own generator, so
 * any date range gives the same events for a day. Changing this algorithm changes what {@code basket_id} contains.
 */
public class BasketBuilder {

    private static final int MAX_QTY = 4;
    private static final LocalTime OPENING = LocalTime.of(9, 0);
    private static final long OPEN_MILLIS = Duration.ofHours(12).toMillis();

    private final long seed;

    public BasketBuilder(long seed) {
        this.seed = seed;
    }

    private record StoreDay(LocalDate date, String storeId) {
    }

    /** Events ordered by date, store, basket and product. Rows must have positive units. */
    public List<SalesLine> build(List<DailySalesRow> rows) {
        Map<StoreDay, List<DailySalesRow>> days = new LinkedHashMap<>();
        rows.stream()
                .sorted(Comparator.comparing(DailySalesRow::saleDate)
                        .thenComparing(DailySalesRow::storeId)
                        .thenComparing(DailySalesRow::productId))
                .forEach(row -> days.computeIfAbsent(new StoreDay(row.saleDate(), row.storeId()),
                        key -> new ArrayList<>()).add(row));
        List<SalesLine> lines = new ArrayList<>();
        days.forEach((day, dayRows) -> addBaskets(day, dayRows, lines));
        return lines;
    }

    private void addBaskets(StoreDay day, List<DailySalesRow> rows, List<SalesLine> lines) {
        Random random = new Random(seedFor(day));
        List<List<Integer>> chunks = new ArrayList<>();
        int baskets = 0;
        for (DailySalesRow row : rows) {
            List<Integer> quantities = new ArrayList<>();
            for (int left = row.unitsSold(); left > 0;) {
                int qty = Math.min(left, 1 + random.nextInt(MAX_QTY));
                quantities.add(qty);
                left -= qty;
            }
            chunks.add(quantities);
            baskets = Math.max(baskets, quantities.size());
        }

        List<List<SalesLine>> content = IntStream.range(0, baskets)
                .<List<SalesLine>>mapToObj(i -> new ArrayList<>()).toList();
        String prefix = day.storeId() + "-" + day.date().format(DateTimeFormatter.BASIC_ISO_DATE) + "-";
        Instant opening = day.date().atTime(OPENING).toInstant(ZoneOffset.UTC);
        int[] slots = IntStream.range(0, baskets).toArray();
        for (int i = 0; i < rows.size(); i++) {
            DailySalesRow row = rows.get(i);
            List<Integer> quantities = chunks.get(i);
            // A partial shuffle picks distinct baskets, so a product appears at most once in each.
            for (int j = 0; j < quantities.size(); j++) {
                int pick = j + random.nextInt(slots.length - j);
                int basket = slots[pick];
                slots[pick] = slots[j];
                slots[j] = basket;
                content.get(basket).add(new SalesLine(row.storeId(), row.productId(),
                        prefix + String.format(java.util.Locale.ROOT, "%04d", basket + 1),
                        quantities.get(j), row.unitPrice(),
                        row.discountPct(), opening.plusMillis(basket * OPEN_MILLIS / baskets)));
            }
        }
        content.forEach(lines::addAll);
    }

    private long seedFor(StoreDay day) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256")
                    .digest((seed + "|" + day.date() + "|" + day.storeId()).getBytes(StandardCharsets.UTF_8));
            return ByteBuffer.wrap(digest).getLong();
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 is required of every Java runtime", e);
        }
    }
}
