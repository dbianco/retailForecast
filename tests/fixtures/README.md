# Test fixtures

A small, committed slice of the synthetic data so tests run in seconds and do not depend on
later generator changes.

| File | Content |
| --- | --- |
| `stores.csv` | 2 stores: S01 (AMBA) and S04 (Centro) |
| `products.csv` | 3 products: P001, P002, P003 |
| `sales.csv` | 120 consecutive days (2026-05-22 to 2026-09-18) x 2 x 3 = 720 rows, no deliberate bad rows |
| `promotions.csv` | Every promotion of those 3 products that ends on or after the window start: chain-wide, region-limited and some starting after the last sale date |

Provenance: `python tests/fixtures/build_fixtures.py` rebuilds them from `src/generate_data_lib.py`
with the default seed. The window was chosen so that no deliberately bad row falls inside it (the
script fails loudly if one does). Do not edit `data/`; it is the full sample dataset.
