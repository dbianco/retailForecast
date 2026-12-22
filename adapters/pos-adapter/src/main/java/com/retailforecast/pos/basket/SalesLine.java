package com.retailforecast.pos.basket;

import java.math.BigDecimal;
import java.time.Instant;

/** One product in one basket: the value of a {@code retail.sales.line.v1} event. */
public record SalesLine(String storeId, String productId, String basketId, int qty, BigDecimal unitPrice,
        BigDecimal discountPct, Instant eventTs) {
}
