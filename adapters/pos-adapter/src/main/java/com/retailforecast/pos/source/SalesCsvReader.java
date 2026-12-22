package com.retailforecast.pos.source;

import java.io.BufferedReader;
import java.io.IOException;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.time.YearMonth;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Stream;

/** Reads {@code sales_YYYY_MM.csv} one month at a time, so memory stays bounded. */
public class SalesCsvReader {

    private static final Pattern FILE = Pattern.compile("sales_(\\d{4})_(\\d{2})\\.csv");
    private static final String HEADER =
            "sale_date,store_id,product_id,units_sold,unit_price,discount_pct,net_revenue";

    /** What happened to the rows of the requested range, accumulated over months. */
    public static class Counters {

        private long rowsRead;
        private long skippedNoStore;
        private long skippedNegativeUnits;
        private long zeroUnits;

        public long rowsRead() {
            return rowsRead;
        }

        public long skippedNoStore() {
            return skippedNoStore;
        }

        public long skippedNegativeUnits() {
            return skippedNegativeUnits;
        }

        public long zeroUnits() {
            return zeroUnits;
        }
    }

    private final Path directory;

    public SalesCsvReader(Path directory) {
        this.directory = directory;
    }

    public static List<YearMonth> availableMonths(Path directory) throws IOException {
        try (Stream<Path> files = Files.list(directory)) {
            return files.map(file -> FILE.matcher(file.getFileName().toString()))
                    .filter(Matcher::matches)
                    .map(name -> YearMonth.of(Integer.parseInt(name.group(1)), Integer.parseInt(name.group(2))))
                    .sorted()
                    .toList();
        }
    }

    /** The months with a file that overlap the range, oldest first. */
    public List<YearMonth> months(LocalDate from, LocalDate to) {
        try {
            return availableMonths(directory).stream()
                    .filter(month -> !month.isBefore(YearMonth.from(from)) && !month.isAfter(YearMonth.from(to)))
                    .toList();
        } catch (IOException e) {
            throw new SalesDataException("Cannot list " + directory, e);
        }
    }

    /** The publishable rows of one month inside the range; rows without events are only counted. */
    public List<DailySalesRow> readMonth(YearMonth month, LocalDate from, LocalDate to, Counters counters) {
        Path file = directory.resolve(String.format(java.util.Locale.ROOT, "sales_%d_%02d.csv", month.getYear(), month.getMonthValue()));
        List<DailySalesRow> rows = new ArrayList<>();
        int number = 1;
        try (BufferedReader reader = Files.newBufferedReader(file, StandardCharsets.UTF_8)) {
            if (!HEADER.equals(reader.readLine())) {
                throw new IllegalArgumentException("unexpected header");
            }
            for (String line = reader.readLine(); line != null; line = reader.readLine()) {
                number++;
                String[] fields = line.split(",", -1);
                if (fields.length != 7) {
                    throw new IllegalArgumentException("expected 7 fields");
                }
                LocalDate date = LocalDate.parse(fields[0]);
                if (date.isBefore(from) || date.isAfter(to)) {
                    continue;
                }
                counters.rowsRead++;
                int units = Integer.parseInt(fields[3]);
                if (fields[1].isEmpty()) {
                    counters.skippedNoStore++;
                } else if (units < 0) {
                    counters.skippedNegativeUnits++;
                } else if (units == 0) {
                    counters.zeroUnits++;
                } else {
                    // UNNECESSARY: a value that does not fit the contract's scale is an error, never rounded.
                    rows.add(new DailySalesRow(date, fields[1], fields[2], units,
                            new BigDecimal(fields[4]).setScale(2, RoundingMode.UNNECESSARY),
                            new BigDecimal(fields[5]).setScale(4, RoundingMode.UNNECESSARY)));
                }
            }
        } catch (IOException | RuntimeException e) {
            throw new SalesDataException("Cannot read %s, line %d: %s".formatted(file.getFileName(), number,
                    e.getMessage()), e);
        }
        return rows;
    }
}
