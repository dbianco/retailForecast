# Contract: demo screen (`apps/forecast_demo/`)

Start: `python apps/forecast_demo/standin.py`, then
`FORECAST_ENDPOINT_URL=http://127.0.0.1:8077/invocations streamlit run apps/forecast_demo/app.py`. Without the setting, a
URL in the root `.env` (the F14 workspace one) would be used.

## Form

Store and product (lists from `data/stores` and `data/products`), day (date input, default 2026-11-24, any date
allowed), one button. The values are sent through the click callback, and the result shows the key it was asked for.

## Result

| Case | Shown |
| --- | --- |
| forecast | point forecast, range `p10` to `p90`, "units for the whole day" |
| stand-in answered | warning: "Stand-in answer, not the champion model" |
| out of window or no features | the refusal in words; no number |
| 401, 403 | "the token was rejected or has expired"; no number |
| endpoint not reachable | how to start the stand-in, or to check the URL; no number. One attempt, 60 s timeout |
| bad setting | the setting's name, never its value if secret |

The demo does not retry: a timeout, 429 or 5xx gives a message and no number, and the user submits again (the retry of
FR-007 is the adapter client's).

## Feature row (only after a forecast)

- Stand-in: "Stand-in row, built from the committed sample data".
- Real endpoint: "Offline row of `pos_forecast_features` for the same key. It is not the row the endpoint looked up and
  can differ between a table build and its publish."
- Unavailable (not configured, host does not match the profile, no permission, no row, read failed): the forecast stays and the row is reported as
  unavailable with that reason. No value is filled in.

## Code split

`demo_service.py` holds the rules and messages, `demo_sources.py` the two HTTP calls and the warehouse read,
`demo_settings.py` the settings; `app.py` only shows and is excluded from coverage, with one `AppTest` screen test.
Databricks libraries are imported only on the workspace path.
