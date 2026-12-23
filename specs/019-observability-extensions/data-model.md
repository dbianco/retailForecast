# Data model: Observability Extensions

No table or view is created. These are the records that move.

| Entity | Fields | Rules |
| --- | --- | --- |
| Extension selection | `none`, `local`, `datadog` | default `none`; anything else refused |
| Log record | logstash JSON: `@timestamp`, `level`, `logger_name`, `thread_name`, `message`, key-values, `stack_trace` | every string masked before it is written; labels in Loki and Datadog: `service=pos-adapter` only |
| Span `sales.publish` | start, end, `messaging.destination.name`, status, `error.type` (exception class name) | root; ends at the broker's answer; no key, value or message text |
| Span `sales.send` | start, end | child; the `producer.send` call |
| Trace bound | first publish, then at most 1 per second, at most 500 per run | both paths |
| Lag sample | `retail.stream.offset_age_seconds`, `retail.stream.records_waiting`; tag `source:local`; unix time | from F12's object; unknown is not sent, never 0 |
| Adapter counters (hosted) | events published total, events failed total | read by the Agent from the adapter every 5 s, not from Prometheus; kept as cumulative gauges so the first sample counts |
| Job sample | `retail.jobs.export_heartbeat` (always 1), `.last_run_success` (0/1), `.last_run_duration_seconds`, `.stream_offset_age_seconds`; tag `job` | at least the heartbeat per run; unknown not sent |
| Hosted definition | dashboard (title), monitor (name, tag `managed_by:retail-f13b`) | matched by name; two matches change nothing |

Monitor states: OK → Alert when the maximum age of the last minute is above 300; Alert → OK when it falls, or when
there is no data (`resolve`, gate D3).
