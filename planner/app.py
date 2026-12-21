import os
from urllib.parse import urlparse

import psycopg
import streamlit as st
from databricks import sql

st.title("Weekly demand review")
token = st.context.headers.get("X-Forwarded-Access-Token")
if not token:
    st.error("Open this app through Databricks with user authorization enabled.")
    st.stop()

host = urlparse(
    "https://" + os.environ["DATABRICKS_HOST"].removeprefix("https://")
).hostname
with sql.connect(
    server_hostname=host, http_path=os.environ["SQL_PATH"], access_token=token
) as warehouse:
    with warehouse.cursor() as cursor:
        cursor.execute(
            "SELECT current_user(), is_account_group_member('retail-planners')"
        )
        actor, planner = cursor.fetchone()
        if not planner:
            st.error("Planner access required.")
            st.stop()
        store = st.selectbox("Store", [f"S{i:02}" for i in range(1, 13)])
        cursor.execute(
            """
            SELECT category, CAST(date_trunc('week',sale_date) AS DATE) AS week,
                   sum(forecast_units), sum(forecast_p10), sum(forecast_p90)
            FROM workspace.retail_demo.gold_demand_forecast
            WHERE store_id = ? GROUP BY 1,2 ORDER BY 1,2
        """,
            [store],
        )
        options = cursor.fetchall()
if not options:
    st.info("No forecast for this store.")
    st.stop()
category, week, original, low, high = st.selectbox(
    "Category and week", options, format_func=lambda row: f"{row[0]} · {row[1]}"
)
st.metric("Forecast", f"{original:,.1f}", help="Sum of daily forecasts")
st.caption(f"Summed daily bounds {low:,.1f} – {high:,.1f}")
key = (store, category, week)
with psycopg.connect(os.environ["PG_DSN"], sslmode="require") as db:
    last = db.execute(
        """SELECT adjusted, approved, actor FROM forecast_events
        WHERE store_id=%s AND category=%s AND week=%s ORDER BY id DESC LIMIT 1""",
        key,
    ).fetchone()
    if last and last[1]:
        st.success(f"Approved by {last[2]} · {last[0]} units")
        st.stop()
    with st.form(str(key)):
        value = st.number_input(
            "Adjusted units", 0.0, 100000000.0, float(last[0] if last else original)
        )
        reason = st.text_input("Reason", max_chars=500).strip()
        approve = st.checkbox("Approve and lock this week")
        if st.form_submit_button("Record decision"):
            if not reason or not 0 <= value <= 100000000:
                st.error("Provide a reason and valid quantity.")
            else:
                db.execute(
                    """INSERT INTO forecast_events
                    (store_id,category,week,original,adjusted,reason,actor,approved)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (*key, float(original), value, reason, actor, approve),
                )
                db.commit()
                st.rerun()
