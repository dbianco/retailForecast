# Review — plan — 2026-12-29

verdict: ISSUES
round: 1

## Summary
The plan covers the F21 entry and its claims about the existing tests and dashboard hold up in the code, but the new publish-rate panel cannot show data during the drills, which SC-007 requires.

## Findings
- category: coherence
  severity: blocking
  detail: research.md R7 puts a "publish rate" panel on the new kafka-lab.json, and SC-007 says "Each new dashboard panel shows data during the drills". contracts/metrics.md lists no publish metric for the lab exporter, and the only existing source (retail-core.json, rate(retail_adapter_events_published_total[1m])) comes from the adapter, while R5 has the drills publish with a small Python producer, so the panel stays empty during every drill (and throughput does not show the broker-restart or stuck-consumer publishing). Choose one and write it down: a publish rate derived from broker end offsets by the lab exporter (add the metric to contracts/metrics.md), or no new panel and rely on the existing one as FR-018 allows, saying that drill records do not move it.
- category: coherence
  severity: warn
  detail: research.md R4 has every drill start by "commits the current end offsets for retail-practice". Any record the walker's group had not read yet is then skipped, neither consumed nor dead-lettered, against the wording of SC-005 ("No record is lost in any drill"). State this in contracts/drills.md and the guide, or use a separate group or refuse to start when the group has lag.
- category: gaps
  severity: warn
  detail: research.md R6 runs kafka_lab_exporter.py "in the image of the F13 lag exporter", but observability/local/exporters/Dockerfile copies only lag_exporter.py. The plan should say the override mounts the script and sets the command (or that the Dockerfile changes), and that the exporter reaches the broker on the DOCKER listener host.docker.internal:${KAFKA_DOCKER_PORT:-9094}; neither is stated.
- category: gaps
  severity: warn
  detail: contracts/drills.md makes "no other producer is publishing" a precondition with exit 2, but no artifact says how a drill detects it (for example, end offsets unchanged over a short interval).
- category: coverage
  severity: warn
  detail: F21 says "add to the F13 dashboard"; the plan uses a second dashboard in the same Grafana and says so under "Readings of the spec to confirm at review". The reason holds (test_the_dashboard_has_the_five_panels_with_the_main_ones_first pins retail-core.json), so this reading is acceptable if the guide and monitoring.md tell the walker where the second dashboard is, since the Grafana home page stays retail-core. The other reading (FR-025 accepting the alert demo) is consistent with FR-021.

## Checklist
- Coverage of F21 entry: PASS
- Coherence with prior artifacts: FAIL
- No implementation detail in spec: n/a
- No open gaps for next stage: PASS
