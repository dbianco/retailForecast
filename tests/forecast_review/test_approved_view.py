"""The view ``forecast_review.approved_line`` on a real Postgres."""
from decimal import Decimal

import pytest
from fakes import WEEK, FakeLakehouse, adjust_request, approve_request

pytest.importorskip("psycopg")

from approval_sync_lib import SOURCE_COLUMNS  # noqa: E402
from review_service import ReviewService  # noqa: E402


def view_rows(pool):
    with pool.connection() as connection:
        cursor = connection.execute("SELECT * FROM forecast_review.approved_line ORDER BY category")
        columns = [c.name for c in cursor.description]
        return columns, [dict(zip(columns, row)) for row in cursor.fetchall()]


def test_the_columns_are_those_of_the_target_table(changes, pool):
    assert tuple(view_rows(pool)[0]) == SOURCE_COLUMNS


def test_one_row_per_approved_line_with_the_latest_adjustment(changes, pool):
    service = ReviewService(FakeLakehouse(), changes)
    user = service.resolve_user()
    service.adjust(user, adjust_request(new_value=130, reason="first"))
    service.adjust(user, adjust_request(new_value=140, reason="second", shown_version=1))
    assert view_rows(pool)[1] == []  # adjusted but not approved
    approval = service.approve(user, approve_request(shown_version=2))
    [row] = view_rows(pool)[1]
    latest = changes.records("S04", WEEK)[1]
    assert (row["approved_value"], row["was_adjusted"], row["latest_reason"]) == (140, True, "second")
    assert (row["adjusted_by"], row["adjusted_at"]) == (latest.created_by, latest.created_at)
    assert (row["approved_by"], row["approved_at"]) == (approval.created_by, approval.created_at)
    assert (row["model_value"], row["forecast_p10"], row["forecast_p90"]) == (float(Decimal("120.4")), 90.0, 160.0)

    service.approve(user, approve_request(category="Almacen"))
    almacen, bebidas = view_rows(pool)[1]
    assert (almacen["approved_value"], almacen["was_adjusted"], almacen["latest_reason"], almacen["adjusted_by"]) == (
        200, False, None, None)
    assert bebidas == row
