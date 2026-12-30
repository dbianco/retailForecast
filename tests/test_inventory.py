"""Generator inventory (F6 US1; FR-001 to FR-007): default seed and hand-built fixtures (quickstart §2).

Days are 0-based: day 0 is the first day of the sales period. Day states follow data-model §3, and the expected
delivery days are computed here from research R2's anchors and R3's drop rule, independently of the generator.
The generator runs once, in its own subprocess, into a temp folder (research R15); F1's `runs` fixture in
tests/test_generator.py is not used.
"""
import gzip
import importlib.util
import math
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "src" / "01_generate_data.py"
DATA = ROOT / "data"
STORES, PRODUCTS, DAYS = 12, 40, 699
COLUMNS = ["stock_date", "store_id", "product_id", "opening_stock", "units_received", "units_sold",
           "closing_stock", "is_stockout"]
MONTHS = [f"{y}_{m:02d}" for y in (2025, 2026) for m in range(1, 13)][:23]


def load_generator():
    """Import src/01_generate_data.py without running main() (research R5)."""
    spec = importlib.util.spec_from_file_location("generate_data_f6", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def gen():
    return load_generator()


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    """One default-seed generator run into a temp folder (never into data/)."""
    out = tmp_path_factory.mktemp("inventory") / "run"
    subprocess.run([sys.executable, str(SCRIPT), str(out)], cwd=out.parent, check=True, capture_output=True)
    return out


@pytest.fixture(scope="module")
def inventory(generated):
    frames = [pd.read_csv(generated / "inventory" / f"inventory_{m}.csv.gz", dtype={"store_id": str})
              for m in MONTHS]
    return pd.concat(frames, ignore_index=True)


@pytest.fixture(scope="module")
def cube(inventory):
    """Each inventory column as a (days, stores, products) array; rows are sorted by date, store, product."""
    return {c: inventory[c].to_numpy().reshape(DAYS, STORES, PRODUCTS) for c in COLUMNS[3:]}


@pytest.fixture(scope="module")
def cycles():
    """data-model §4: cycle_days and phase redrawn here from their own stream (research R4)."""
    rng6 = np.random.default_rng([42, 6])
    cycle_days = rng6.integers(2, 8, size=(STORES, PRODUCTS))
    phase = rng6.integers(0, cycle_days)
    return cycle_days, phase


# ---------------------------------------------------------------------------------------------
# Independent model of the day states (data-model §3) and the delivery set (data-model V8)
# ---------------------------------------------------------------------------------------------


def stretches(flagged):
    """(a, b, followed_by_run) for each maximal run of unflagged days."""
    n, t = len(flagged), 0
    while t < n:
        if flagged[t]:
            t += 1
            continue
        a = t
        while t < n and not flagged[t]:
            t += 1
        yield a, t - 1, t - 1 < n - 1


def expected_pair(units, flagged, cycle, phase):
    """Day states, expected delivery days and R3 skips for one pair.

    Returns (states, deliveries, skipped, stretch_info). `skipped` holds (day, end, kept real days of D*).
    """
    prefix = np.concatenate([[0], np.cumsum(units)])

    def sold(x, y):
        return int(prefix[y + 1] - prefix[x]) if y >= x else 0

    states = np.array(["flagged" if f else "" for f in flagged], dtype=object)
    deliveries, skipped, info = set(), [], []
    for a, b, followed in stretches(flagged):
        if followed:
            sales_days = [d for d in range(a, b + 1) if units[d] > 0]
            if not sales_days:
                states[a:b + 1] = "alltail"
                info.append((a, b, None, set()))
                continue
            end = sales_days[-1]
            states[a:end] = "normal"
            states[end] = "sellout"
            states[end + 1:b + 1] = "tail"
        else:
            end = b
            states[a:b + 1] = "normal"
        is_cycle = [d for d in range(a, end + 1) if (d - phase) % cycle == 0]
        if a == 0:
            seq = [("opening", 0)] + [("cycle", d) for d in is_cycle]
        else:
            seq = [("recovery", a)] + [("cycle", d) for d in is_cycle if d > a]
        dropped = []
        if followed:
            while True:
                k = len(seq)
                offending = [i for i in range(1, k) if sold(seq[i][1], end) < k - i + 1]
                if not offending:
                    break
                i = max(offending, key=lambda j: seq[j][1])  # the offending day closest to the sell-out day
                dropped.append(seq.pop(i)[1])
        real = {d for kind, d in seq if kind != "opening"}
        for c in dropped:
            skipped.append((c, end, real, sold(c, end)))
        deliveries |= real
        info.append((a, b, end, real))
    return states, deliveries, skipped, info


def assert_pair(opening, received, sold, closing, stockout, flagged, cycle, phase, label=""):
    """Assert data-model §3 day states, V2-V8 and the day 0 rules for one pair; return the expected model."""
    states, deliveries, skipped, info = expected_pair(sold, flagged, cycle, phase)
    n = len(sold)
    assert (stockout.astype(bool) == np.asarray(flagged, bool)).all(), label
    assert (closing == opening + received - sold).all(), label
    assert (opening[1:] == closing[:-1]).all(), label
    assert (np.stack([opening, received, sold, closing]) >= 0).all(), label
    for t in range(n):
        st = states[t]
        if st == "flagged":
            assert (closing[t], received[t], sold[t]) == (0, 0, 0), (label, t, st)
        elif st == "sellout":
            assert closing[t] == 0 and sold[t] > 0, (label, t, st)
        elif st in ("tail", "alltail"):
            assert (closing[t], received[t], sold[t]) == (0, 0, 0), (label, t, st)
        else:
            assert st == "normal" and closing[t] > 0, (label, t, st)
    assert set(np.flatnonzero(received > 0).tolist()) == deliveries, label
    for c, end, real, sold_from_c in skipped:
        assert sold_from_c <= len([d for d in real if d > c]) + 1, (label, c)
    first_has_sales = states[0] in ("normal", "sellout")
    assert (opening[0] > 0) == first_has_sales, label
    return states, deliveries, skipped, info


# ---------------------------------------------------------------------------------------------
# Default seed (quickstart §2)
# ---------------------------------------------------------------------------------------------


def test_inventory_files_and_columns(generated, inventory):
    files = sorted(p.name for p in (generated / "inventory").iterdir())
    assert files == [f"inventory_{m}.csv.gz" for m in MONTHS]
    sales = sorted(p.stem.replace("sales_", "") for p in (generated / "sales").glob("sales_*.csv"))
    assert sales == MONTHS
    for m in ("2025_01", "2026_11"):
        frame = pd.read_csv(generated / "inventory" / f"inventory_{m}.csv.gz", dtype={"store_id": str})
        assert list(frame.columns) == COLUMNS
        assert frame["stock_date"].str[:7].eq(m.replace("_", "-")).all()
    assert list(inventory.columns) == COLUMNS
    key = inventory[["stock_date", "store_id", "product_id"]]
    assert key.equals(key.sort_values(["stock_date", "store_id", "product_id"]).reset_index(drop=True))


def test_one_row_per_store_product_and_day(inventory):
    """V1."""
    assert len(inventory) == 335_520
    assert not inventory.duplicated(["stock_date", "store_id", "product_id"]).any()
    assert inventory["stock_date"].nunique() == DAYS
    assert inventory.groupby(["store_id", "product_id"]).size().eq(DAYS).all()
    assert inventory["stock_date"].min() == "2025-01-01" and inventory["stock_date"].max() == "2026-11-30"


def test_flagged_days_have_no_stock_sales_or_receipts(inventory):
    """V4, V10 (SC-001, SC-002)."""
    flagged = inventory[inventory.is_stockout == 1]
    assert set(inventory.is_stockout.unique()) <= {0, 1}
    assert len(flagged) == 3_342
    assert 0.008 <= len(flagged) / len(inventory) <= 0.012
    assert (flagged[["closing_stock", "units_sold", "units_received"]] == 0).all().all()


def test_no_negative_values_and_balance_holds(cube):
    """V2, V3."""
    for name in ("opening_stock", "units_received", "units_sold", "closing_stock"):
        assert (cube[name] >= 0).all(), name
    assert (cube["closing_stock"] == cube["opening_stock"] + cube["units_received"] - cube["units_sold"]).all()
    assert (cube["opening_stock"][1:] == cube["closing_stock"][:-1]).all()


def test_units_sold_match_sales_files(generated, inventory):
    """V9: equal on 335,185 rows; on the 335 corrupted sales rows the inventory keeps the true value."""
    sales = pd.concat([pd.read_csv(generated / "sales" / f"sales_{m}.csv", dtype={"store_id": str})
                       for m in MONTHS], ignore_index=True)
    assert len(sales) == len(inventory)
    assert (sales["sale_date"] == inventory["stock_date"]).all()
    assert (sales["product_id"] == inventory["product_id"]).all()
    present = sales["store_id"].notna()
    assert (sales.loc[present, "store_id"] == inventory.loc[present, "store_id"]).all()
    equal = (sales["units_sold"] == inventory["units_sold"]) & present
    assert equal.sum() == 335_185
    corrupted = ~equal
    assert corrupted.sum() == 335
    assert (~present[corrupted] | (sales.loc[corrupted, "units_sold"] < 0)).all()
    assert (inventory.loc[corrupted, "units_sold"] >= 0).all()
    assert inventory.loc[corrupted, "store_id"].notna().all()


@pytest.fixture(scope="module")
def seeded_model(cube, cycles):
    """The independent model applied to every pair of the default-seed run (asserting each pair on the way)."""
    cycle_days, phase = cycles
    result = {}
    for s in range(STORES):
        for p in range(PRODUCTS):
            cols = {c: cube[c][:, s, p] for c in cube}
            result[s, p] = assert_pair(cols["opening_stock"], cols["units_received"], cols["units_sold"],
                                       cols["closing_stock"], cols["is_stockout"], cols["is_stockout"] == 1,
                                       int(cycle_days[s, p]), int(phase[s, p]), label=(s, p))
    return result


def test_day_states_tail_days(seeded_model, cube):
    """V5, V6: zero stock only on flagged and tail days; 3,323 tail days = 3,306 sell-out + 17 zero-sales."""
    counts = {"sellout": 0, "tail": 0, "alltail": 0}
    for states, *_ in seeded_model.values():
        for st in counts:
            counts[st] += int((states == st).sum())
    assert counts["sellout"] == 3_306
    assert counts["tail"] + counts["alltail"] == 17
    assert sum(counts.values()) == 3_323
    zero_unflagged = (cube["closing_stock"] == 0) & (cube["is_stockout"] == 0)
    assert int(zero_unflagged.sum()) == 3_323


def test_no_receipts_on_tail_days(seeded_model, cube):
    """V6: no receipt on a tail day after the sell-out day or in an all-tail stretch."""
    for (s, p), (states, *_rest) in seeded_model.items():
        tail = np.isin(states, ["tail", "alltail"])
        assert (cube["units_received"][tail, s, p] == 0).all(), (s, p)


def test_recovery_delivery_after_every_run(seeded_model, cube):
    """V7, SC-002: a delivery on the first unflagged day after every run, unless that stretch is all tail."""
    missing, checked = 0, 0
    for (s, p), (_states, _deliveries, _skipped, info) in seeded_model.items():
        for a, _b, end, _real in info:
            if a == 0 or end is None:
                continue
            checked += 1
            missing += int(cube["units_received"][a, s, p] <= 0)
    assert checked > 3_000
    assert missing == 0


def test_delivery_days_follow_the_cycle_and_r3(seeded_model, cube):
    """V8: per stretch the delivery days equal R2/R3's set (asserted per pair); 10 skips, 92,561 deliveries."""
    skipped = [c for (_s, _d, sk, _i) in seeded_model.values() for c in sk]
    assert len(skipped) == 10
    assert all(day > 0 for day, *_ in skipped)  # none on day 0
    received = cube["units_received"]
    assert int((received > 0).sum()) == 92_561
    gaps = []
    for s in range(STORES):
        for p in range(PRODUCTS):
            gaps.extend(np.diff(np.flatnonzero(received[:, s, p] > 0)).tolist())
    assert np.median(gaps) == 3


def test_day_0_receipts_and_opening_stock(cube, cycles):
    """V8 day 0 assertions: a receipt on day 0 exactly on unflagged cycle days kept by R3; opening stock rules."""
    cycle_days, phase = cycles
    flagged0 = cube["is_stockout"][0] == 1
    cycle0 = phase == 0
    received0 = cube["units_received"][0] > 0
    opening0 = cube["opening_stock"][0]
    assert int(flagged0.sum()) == 3
    assert int((~flagged0 & cycle0).sum()) == 134
    assert received0[~flagged0 & cycle0].all()
    assert int((~flagged0 & ~cycle0).sum()) == 343
    assert not received0[~flagged0 & ~cycle0].any()
    assert not received0[flagged0].any()
    assert int((opening0 > 0).sum()) == 477
    assert (opening0[flagged0] == 0).all()


def test_runs_are_byte_identical_to_committed_data(generated):
    """FR-007, SC-003: inventory equals the committed data/inventory/; existing outputs are unchanged.

    The gzip bytes must match. On a mismatch the decompressed CSV is compared too, so the failure says whether the
    data changed or only the compressor (zlib build) did (contracts/inventory-files.md).
    """
    mismatched = []
    for m in MONTHS:
        name = f"inventory/inventory_{m}.csv.gz"
        assert (DATA / name).is_file(), name
        run_bytes, committed_bytes = (generated / name).read_bytes(), (DATA / name).read_bytes()
        assert gzip.decompress(run_bytes) == gzip.decompress(committed_bytes), f"{name}: decompressed CSV differs"
        if run_bytes != committed_bytes:
            mismatched.append(name)
    assert not mismatched, (f"compressed bytes differ but the decompressed CSV is identical for {mismatched}: "
                            f"the zlib build differs (zlib {zlib.ZLIB_RUNTIME_VERSION}), not the data")
    assert sorted(p.name for p in (DATA / "inventory").iterdir()) == [f"inventory_{m}.csv.gz" for m in MONTHS]
    for name in ["stores/stores.csv", "products/products.csv", "promotions/promotions.csv",
                 *[f"sales/sales_{m}.csv" for m in MONTHS]]:
        assert (generated / name).read_bytes() == (DATA / name).read_bytes(), name
    for folder in ("odoo_reconcile/snapshots", "odoo_reconcile/approvals"):
        assert (generated / folder).is_dir() and list((generated / folder).iterdir()) == [], folder


# ---------------------------------------------------------------------------------------------
# Hand-built fixtures (quickstart §2 "Small fixture"): build_inventory on one pair over about 20 days
# ---------------------------------------------------------------------------------------------

N = 20


def run_fixture(gen, units, flagged_days=(), cycle=3, phase=0, mu=2.0):
    """build_inventory on one pair; returns per-day arrays and the independent model (asserted)."""
    units = np.array(units, dtype=np.int64)
    n = len(units)
    flagged = np.zeros(n, dtype=bool)
    flagged[list(flagged_days)] = True
    assert (units[flagged] == 0).all(), "fixture: a flagged day sells nothing"
    mu_arr = np.full(n, float(mu)) if np.isscalar(mu) else np.array(mu, dtype=float)
    dates = pd.date_range("2025-01-01", periods=n, freq="D")
    frame = gen.build_inventory(units[:, None, None], flagged[:, None, None], mu_arr[:, None, None],
                                np.array([[cycle]]), np.array([[phase]]), dates, ["S01"], ["P001"])
    assert list(frame.columns) == COLUMNS
    assert len(frame) == n
    assert (frame["stock_date"] == dates.strftime("%Y-%m-%d")).all()
    day = {c: frame[c].to_numpy() for c in COLUMNS[3:]}
    model = assert_pair(day["opening_stock"], day["units_received"], day["units_sold"], day["closing_stock"],
                        day["is_stockout"], flagged, cycle, phase)
    return day, model


def flat(value=2, n=N):
    return [value] * n


def with_zero(units, days):
    units = list(units)
    for d in days:
        units[d] = 0
    return units


def test_fixture_01_first_day_flagged(gen):
    day, (states, *_rest) = run_fixture(gen, with_zero(flat(), [0, 10]), flagged_days=[0, 10], cycle=3, phase=1)
    assert day["opening_stock"][0] == 0 and day["units_received"][0] == 0
    assert day["units_received"][1] > 0  # recovery on the first unflagged day
    assert states[0] == "flagged"


def test_fixture_02_first_day_flagged_and_a_cycle_day(gen):
    day, _ = run_fixture(gen, with_zero(flat(), [0, 12]), flagged_days=[0, 12], cycle=3, phase=0)
    assert day["opening_stock"][0] == 0
    assert day["units_received"][0] == 0
    assert day["units_received"][1] > 0


def test_fixture_03_first_stretch_all_tail(gen):
    day, (states, *_rest) = run_fixture(gen, with_zero(flat(), [0, 1, 2, 3]), flagged_days=[3], cycle=4, phase=1)
    assert day["opening_stock"][0] == 0
    assert list(states[:3]) == ["alltail"] * 3
    assert (day["units_received"][:3] == 0).all() and (day["closing_stock"][:3] == 0).all()
    assert day["units_received"][4] > 0


def test_fixture_04_first_stretch_all_tail_with_day_0_a_cycle_day(gen):
    day, (states, *_rest) = run_fixture(gen, with_zero(flat(), [0, 1, 2, 3]), flagged_days=[3], cycle=2, phase=0)
    assert day["opening_stock"][0] == 0
    assert list(states[:3]) == ["alltail"] * 3
    assert (day["units_received"][:3] == 0).all()  # cycle days 0 and 2 receive nothing


def test_fixture_05_day_0_a_cycle_day_with_sales_before_the_first_run(gen):
    day, (states, *_rest) = run_fixture(gen, with_zero(flat(), [10]), flagged_days=[10], cycle=3, phase=0, mu=2.0)
    assert day["opening_stock"][0] == math.ceil(gen.SAFETY_DAYS * 2.0)  # the anchor over an empty range, uncapped
    assert day["opening_stock"][0] >= 1
    assert day["units_received"][0] > 0
    assert states[9] == "sellout" and day["closing_stock"][9] == 0


def test_fixture_06_day_0_unflagged_but_not_a_cycle_day(gen):
    day, _ = run_fixture(gen, with_zero(flat(), [10]), flagged_days=[10], cycle=3, phase=2)
    assert day["units_received"][0] == 0 and day["units_received"][1] == 0
    assert day["opening_stock"][0] >= 1
    assert (day["closing_stock"][:2] >= 1).all()  # covers sales up to the day before the first cycle day
    assert day["units_received"][2] > 0


def test_fixture_07_day_0_sell_out_day_selling_1_unit(gen):
    units = with_zero(flat(), [1])
    units[0] = 1
    day, (states, _deliveries, skipped, _info) = run_fixture(gen, units, flagged_days=[1], cycle=3, phase=0)
    assert states[0] == "sellout"
    assert day["opening_stock"][0] == 1 and day["units_received"][0] == 0 and day["closing_stock"][0] == 0
    assert [c for c, *_ in skipped] == [0]  # day 0 dropped by R3 (FR-006(a2))


def test_fixture_08_day_0_sell_out_day_selling_2_or_more_units(gen):
    units = with_zero(flat(), [1])
    units[0] = 3
    day, (states, *_rest) = run_fixture(gen, units, flagged_days=[1], cycle=3, phase=0)
    assert states[0] == "sellout"
    assert day["opening_stock"][0] >= 1 and day["units_received"][0] >= 1
    assert day["closing_stock"][0] == 0


def test_fixture_09_no_flagged_day(gen):
    day, (states, deliveries, *_rest) = run_fixture(gen, with_zero(flat(), [4]), cycle=3, phase=0)
    assert set(states) == {"normal"}
    assert day["units_received"][0] > 0
    assert (day["closing_stock"] >= 1).all()
    assert deliveries == set(range(0, N, 3))


def test_fixture_10_consecutive_flagged_days(gen):
    day, (states, *_rest) = run_fixture(gen, with_zero(flat(), [5, 6, 7]), flagged_days=[5, 6, 7], cycle=4, phase=1)
    assert list(states[5:8]) == ["flagged"] * 3
    assert day["units_received"][8] > 0
    assert states[4] == "sellout"


def test_fixture_11_stretch_with_no_sales_between_two_runs(gen):
    units = with_zero(flat(), [5, 6, 7, 8, 9])
    day, (states, *_rest) = run_fixture(gen, units, flagged_days=[5, 9], cycle=2, phase=0)
    assert list(states[6:9]) == ["alltail"] * 3
    assert (day["units_received"][6:9] == 0).all() and (day["closing_stock"][6:9] == 0).all()
    assert day["units_received"][10] > 0


def test_fixture_12_zero_sales_noise_day_outside_a_tail(gen):
    day, (states, *_rest) = run_fixture(gen, with_zero(flat(), [3, 12]), flagged_days=[12], cycle=5, phase=1)
    assert states[3] == "normal"
    assert day["closing_stock"][3] > 0  # an ordinary zero-sales day keeps stock


def test_fixture_13_cycle_day_on_a_flagged_day(gen):
    day, (states, *_rest) = run_fixture(gen, with_zero(flat(), [6]), flagged_days=[6], cycle=3, phase=0)
    assert states[6] == "flagged" and (6 - 0) % 3 == 0
    assert day["units_received"][6] == 0
    assert day["units_received"][7] > 0


def test_fixture_14_cycle_day_on_a_tail_day_after_the_sell_out_day(gen):
    units = with_zero(flat(), [7, 8, 9])
    day, (states, *_rest) = run_fixture(gen, units, flagged_days=[9], cycle=4, phase=0)
    assert states[6] == "sellout" and list(states[7:9]) == ["tail", "tail"]
    assert day["units_received"][8] == 0  # day 8 is a cycle day in the tail


def test_fixture_15_cycle_day_on_the_sell_out_day_selling_1_unit(gen):
    units = with_zero(flat(), [4, 9])
    units[8] = 1
    day, (states, _deliveries, skipped, _info) = run_fixture(gen, units, flagged_days=[4, 9], cycle=4, phase=0)
    assert states[8] == "sellout"
    assert [c for c, *_ in skipped] == [8]  # FR-006(a2)
    assert day["units_received"][8] == 0 and day["closing_stock"][8] == 0
    assert day["closing_stock"][7] >= 1
    assert day["units_received"][5] > 0  # recovery


def test_fixture_16_two_offending_days_only_the_one_closest_to_the_sell_out_day_is_skipped(gen):
    units = with_zero(flat(), [9, 12, 14])
    units[11], units[13] = 1, 1
    day, (states, _deliveries, skipped, _info) = run_fixture(gen, units, flagged_days=[9, 14], cycle=2, phase=1)
    assert states[13] == "sellout"
    assert [c for c, *_ in skipped] == [13]
    assert day["units_received"][11] > 0 and day["units_received"][13] == 0
    assert day["units_received"][10] > 0


def test_fixture_17_recovery_on_a_cycle_day(gen):
    day, (_states, deliveries, *_rest) = run_fixture(gen, with_zero(flat(), [5]), flagged_days=[5], cycle=3, phase=0)
    assert day["units_received"][6] > 0  # recovery and cycle day 6: one delivery
    assert 6 in deliveries and sorted(d for d in deliveries if 5 < d < 9) == [6]


def test_fixture_18_recovery_the_day_after_a_cycle_day(gen):
    day, _ = run_fixture(gen, with_zero(flat(), [5]), flagged_days=[5], cycle=2, phase=1)
    assert day["units_received"][5] == 0  # cycle day 5 is flagged
    assert day["units_received"][6] > 0  # recovery
    assert day["units_received"][7] > 0  # next cycle day


def test_fixture_19_buffer_capped_by_sales_left_before_the_sell_out_day(gen):
    units = flat(2)
    for d in range(6, 10):
        units[d] = 1
    units = with_zero(units, [5, 10])
    day, (states, *_rest) = run_fixture(gen, units, flagged_days=[5, 10], cycle=4, phase=0, mu=10.0)
    assert states[9] == "sellout"
    assert day["units_received"][6] == 3  # target 60 capped at S(6, 9) - 1 = 3
    assert day["units_received"][8] == 1  # the last delivery stays >= 1
    assert day["closing_stock"][9] == 0


def test_fixture_20_last_day_flagged(gen):
    day, (states, *_rest) = run_fixture(gen, with_zero(flat(), [N - 1]), flagged_days=[N - 1], cycle=3, phase=1)
    assert states[N - 1] == "flagged" and day["closing_stock"][N - 1] == 0
    assert states[N - 2] == "sellout" and day["closing_stock"][N - 2] == 0


def test_build_inventory_has_no_side_effects(gen, tmp_path, monkeypatch):
    """Importing the module and calling build_inventory writes nothing (research R5)."""
    monkeypatch.chdir(tmp_path)
    run_fixture(gen, flat())
    load_generator()
    assert list(tmp_path.iterdir()) == []


def test_delivery_cycles_are_drawn_from_their_own_stream(gen, cycles):
    """data-model §4, R4: two vectorized calls on rng([SEED, 6]); 134 pairs have day 0 as a cycle day."""
    cycle_days, phase = gen.draw_delivery_cycles(STORES, PRODUCTS)
    assert (cycle_days == cycles[0]).all() and (phase == cycles[1]).all()
    assert cycle_days.min() >= 2 and cycle_days.max() <= 7
    assert ((phase >= 0) & (phase < cycle_days)).all()
    assert gen.SAFETY_DAYS == 4 and gen.INVENTORY_SEED_KEY == 6
