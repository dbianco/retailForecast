# Contract: alert and webhook

## Rule

```yaml
alert: retail_stream_lag_exceeds_5m
expr: retail_stream_newest_record_age_seconds > 300
labels: {severity: warning}
annotations: {value: "{{ $value }}"}
```

No `for`. Scrape and evaluation interval 5 s. Alertmanager: `group_wait` 0 s, `group_interval` 10 s, `repeat_interval`
4 h, `send_resolved: true`. No other rule.

## Receiver

`POST /alerts`, Alertmanager webhook payload, basic auth (`alertmanager` / `WEBHOOK_PASSWORD`).

| Case | Answer |
| --- | --- |
| accepted | 200, one JSON log line per alert ([fields](../data-model.md)) |
| missing or wrong credentials | 401, logged without the header |
| body over 1 MiB or not the expected JSON | 413 / 400 |

The receiver refuses to start without a password.
