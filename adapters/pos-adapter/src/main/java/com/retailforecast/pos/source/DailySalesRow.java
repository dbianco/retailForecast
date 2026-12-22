package com.retailforecast.pos.source;

import java.math.BigDecimal;
import java.time.LocalDate;

/** One valid source row: a store, a product and a day. */
public record DailySalesRow(LocalDate saleDate, String storeId, String productId, int unitsSold,
        BigDecimal unitPrice, BigDecimal discountPct) {
}
