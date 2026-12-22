"""Screen of the forecast review app (F9). Rules and validation live in ``review_service``; this file only shows them.

The user is resolved from the token Databricks Apps forwards, on every interaction.

Streamlit runs the whole script again on a click, with fresh data. So a write is a click callback whose arguments were bound
when the button was drawn: the version, forecast run and request identifier sent back are those the planner saw.
"""
from __future__ import annotations

import logging
import uuid

import streamlit as st

import change_store
import lakehouse
from review_service import (
    ADJUST,
    APPROVE,
    APPROVED,
    MAX_REASON_LENGTH,
    OPEN,
    AdjustRequest,
    ApproveRequest,
    ReviewError,
    ReviewService,
)

LOG = logging.getLogger(__name__)
FLASH = "flash"


@st.cache_resource
def changes():
    """One pool per app process. A failed start is not cached, so the next interaction tries again."""
    store = change_store.PostgresChangeStore(change_store.lakebase_pool())
    store.ensure_schema()
    return store


def request_id(*key) -> str:
    """One identifier per form: it stays while the line is at the same version and run, so a double click saves once."""
    return st.session_state.setdefault(f"request:{'|'.join(map(str, key))}", str(uuid.uuid4()))


def build_writer():
    """A service on the token of this interaction, without the forecast cache: the one writes use."""
    source = lakehouse.from_environment(st.context.headers.get("X-Forwarded-Access-Token"))
    return source, ReviewService(source, changes())


def submit(action: str, fields: dict, widget: str) -> None:
    """Click callback. ``fields`` were bound when the button was drawn."""
    try:
        _, writer = build_writer()
        user = writer.resolve_user()
        if action == ADJUST:
            record = writer.adjust(user, AdjustRequest(new_value=st.session_state[f"value:{widget}"],
                                                       reason=st.session_state[f"reason:{widget}"], **fields))
        else:
            record = writer.approve(user, ApproveRequest(**fields))
    except ReviewError as error:
        st.session_state[FLASH] = ("error", str(error))
    except Exception:
        LOG.exception("the change could not be saved")
        st.session_state[FLASH] = ("error", "The app is unavailable or waking up. Nothing was confirmed as saved: reload.")
    else:
        st.session_state[FLASH] = ("success", f"Saved: {record.category}, value {record.new_value}.")
    st.session_state.pop("forecast_cache", None)


def show_history(line) -> None:
    with st.expander(f"History ({len(line.history)})"):
        for record in line.history:
            what = f"adjusted {record.original_value} to {record.new_value}" if record.action == ADJUST \
                else f"approved {record.new_value}"
            st.text(f"{record.created_at:%Y-%m-%d %H:%M} UTC  {record.created_by} {what} (model {record.model_value})"
                    + (f": {record.reason}" if record.reason else ""))


def show_line(line) -> None:
    st.subheader(line.category)
    model, interval, b2b, current, status = st.columns(5)
    model.metric("Model forecast", f"{line.model_value}")
    interval.metric("Low to high", f"{line.low} to {line.high}", help="Approximate, wider than a weekly interval.")
    b2b.metric("Known B2B units", f"{line.b2b_units}", help="Shown beside the retail forecast, never added to it.")
    current.metric("Current value", f"{line.current_value}")
    status.metric("Status", line.status)

    adjustments = [r for r in line.history if r.action == ADJUST]
    if line.status != APPROVED and adjustments and adjustments[-1].model_value != line.model_value:
        st.warning(f"The model value changed from {adjustments[-1].model_value}, at the last adjustment, to "
                   f"{line.model_value}.")
    if line.status != OPEN and not line.low <= line.current_value <= line.high:
        st.warning(f"The current value {line.current_value} is outside the low to high range.")
    if line.history:
        show_history(line)
    if line.status == APPROVED:
        return

    widget = f"{line.store_id}|{line.week_start}|{line.category}"
    shown = (widget, line.version, line.forecast_run_id)
    fields = dict(store_id=line.store_id, category=line.category, week_start=line.week_start, shown_version=line.version,
                  shown_run_id=line.forecast_run_id)
    with st.form(f"adjust:{widget}", clear_on_submit=False):
        st.text_input("New value (whole number)", key=f"value:{widget}")
        st.text_area("Reason", key=f"reason:{widget}", max_chars=MAX_REASON_LENGTH)
        st.form_submit_button("Save adjustment", on_click=submit,
                              args=(ADJUST, {**fields, "request_id": request_id(ADJUST, *shown)}, widget))
    st.button("Approve current value", key=f"approve:{widget}",
              help="A decimal model value is rounded half up. An approved line cannot change.",
              on_click=submit, args=(APPROVE, {**fields, "request_id": request_id(APPROVE, *shown)}, widget))


def main() -> None:
    st.set_page_config(page_title="Forecast review", layout="wide")
    st.title("Forecast review and approval")
    if FLASH in st.session_state:
        kind, message = st.session_state.pop(FLASH)
        getattr(st, kind)(message)

    try:
        source, uncached = build_writer()
        user = uncached.resolve_user()
        cache = st.session_state.setdefault("forecast_cache", {})
        reader = ReviewService(lakehouse.CachedForecast(source, cache, user.user_name), changes())

        stores = reader.list_stores(user)
        if not stores:
            st.info("You have no stores. Ask an administrator to add you to a retail group.")
            return
        names = {s.store_id: f"{s.store_id} {s.store_name} ({s.region})" for s in stores}
        store_id = st.selectbox("Store", list(names), format_func=names.get)
        weeks = reader.list_weeks(user, store_id)
        if not weeks:
            st.info("There is no reviewable week: the latest forecast covers no complete upcoming week.")
            return
        week_start = st.selectbox("Week starting", weeks, format_func=lambda d: d.isoformat())
        for line in reader.get_lines(user, store_id, week_start):
            show_line(line)
    except ReviewError as error:
        st.error(str(error))
    except Exception:  # e.g. the database token or endpoint at start: no details on screen
        LOG.exception("the screen could not be built")
        st.error("The app is unavailable or waking up. Try again in a moment.")


main()
