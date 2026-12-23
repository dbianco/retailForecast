package com.retailforecast.forecast;

/** What a forecast is for: one product in one store on one day ({@code saleDate} as {@code YYYY-MM-DD}). */
public record ForecastKey(String storeId, String productId, String saleDate) {
}
