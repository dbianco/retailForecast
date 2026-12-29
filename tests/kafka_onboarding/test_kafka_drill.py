"""The drill runner (F21, contracts/drills.md, research R4, R5, R8) with fake services, cluster and consumers."""
from __future__ import annotations

import pytest

import kafka_drill as drill
import kafka_lab_lib as lib


class FakeServices:
    def __init__(self, healthy=("kafka", "schema-registry")):
        self.up = set(healthy)
        self.calls = []

    def healthy(self, name):
        return name in self.up

    def stop(self, name):
        self.calls.append(("stop", name))
        self.up.discard(name)

    def start(self, name):
        self.calls.append(("start", name))
        self.up.add(name)

    def logs(self, name):
        return ""


class FakeCluster:
    def __init__(self, ends=None, committed=None, low=None, members=None, drift=False):
        self.ends = ends if ends is not None else {p: 10 for p in range(6)}
        self.low = low if low is not None else {p: 0 for p in range(6)}
        self.commits = committed if committed is not None else {p: None for p in range(6)}
        self.member_map = members or {}
        self.drift = drift
        self.committed_calls = []
        self.reads = 0

    def end_offsets(self, topic):
        self.reads += 1
        if self.drift and self.reads % 2 == 0:
            return {p: o + 1 for p, o in self.ends.items()}
        return dict(self.ends)

    def low_offsets(self, topic):
        return dict(self.low)

    def committed(self, group, topic):
        return dict(self.commits)

    def commit_offsets(self, group, topic, offsets):
        self.committed_calls.append(dict(offsets))
        self.commits.update(offsets)

    def members(self, group):
        return self.member_map


class FakeProc:
    def __init__(self):
        self.stopped = False

    def stop(self):
        self.stopped = True


def make_lab(services=None, cluster=None, steps=None):
    services = services or FakeServices()
    cluster = cluster or FakeCluster()
    lab = drill.Lab(settings=lib.local_settings({}), services=services, cluster=cluster, spawn=lambda *a, **k: None,
                    sleep=lambda s: None)
    return lab, services, cluster, lab.transcript


def test_an_unhealthy_service_exits_2_with_the_command_to_start_it():
    lab, *_ = make_lab(services=FakeServices(healthy=("kafka",)))

    with pytest.raises(drill.Precondition) as caught:
        drill.check_preconditions(lab)

    message = str(caught.value)
    assert "schema-registry" in message and "docker compose -f docker-compose.kafka.yml up -d --wait" in message


def test_a_group_with_an_active_member_exits_2():
    lab, *_ = make_lab(cluster=FakeCluster(members={"lab-a": [0, 1]}))

    with pytest.raises(drill.Precondition, match="active member"):
        drill.check_preconditions(lab)


def test_another_producer_publishing_exits_2():
    lab, *_ = make_lab(cluster=FakeCluster(drift=True))

    with pytest.raises(drill.Precondition, match="publishing"):
        drill.check_preconditions(lab)


def test_a_group_that_never_committed_gets_the_end_offsets_committed():
    lab, _, cluster, _ = make_lab()

    drill.check_preconditions(lab)

    assert cluster.committed_calls == [{p: 10 for p in range(6)}]


def test_a_committed_partition_with_lag_exits_2():
    commits = {p: 10 for p in range(6)}
    commits[3] = 7
    lab, *_ = make_lab(cluster=FakeCluster(committed=commits))

    with pytest.raises(drill.Precondition, match="partition 3"):
        drill.check_preconditions(lab)


def test_an_uncommitted_partition_with_records_in_a_group_that_committed_elsewhere_exits_2():
    commits = {p: 10 for p in range(6)}
    commits[5] = None
    lab, *_ = make_lab(cluster=FakeCluster(committed=commits))

    with pytest.raises(drill.Precondition, match="partition 5"):
        drill.check_preconditions(lab)


def test_an_empty_uncommitted_partition_gets_its_end_offset_and_nothing_unread_is_skipped():
    commits = {p: 10 for p in range(6)}
    commits[5] = None
    cluster = FakeCluster(committed=commits, ends={**{p: 10 for p in range(5)}, 5: 0}, low={p: 0 for p in range(6)})
    lab, *_ = make_lab(cluster=cluster)

    drill.check_preconditions(lab)

    assert cluster.committed_calls == [{5: 0}]


def test_a_fully_committed_group_needs_no_commit():
    cluster = FakeCluster(committed={p: 10 for p in range(6)})
    lab, *_ = make_lab(cluster=cluster)

    drill.check_preconditions(lab)

    assert cluster.committed_calls == []


def run_with(step, tmp_path, expected="line one\n", services=None, cluster=None):
    lab, services, cluster, lines = make_lab(services, cluster or FakeCluster(committed={p: 10 for p in range(6)}))
    drills = {"demo": drill.DrillSpec(step, "demo drill leaves nothing")}
    expected_dir = tmp_path / "expected"
    expected_dir.mkdir(exist_ok=True)
    if expected is not None:
        (expected_dir / "demo.expected.txt").write_text(expected)
    code = drill.run_drill("demo", lab, drills, expected_dir=expected_dir, actual_dir=tmp_path / "actual", wait=False)
    return code, lab, services, lines


def test_a_matching_transcript_exits_0_and_is_written_to_the_actual_file(tmp_path):
    code, *_ = run_with(lambda lab: lab.say("line one"), tmp_path)

    assert code == 0
    assert (tmp_path / "actual" / "demo.actual.txt").read_text() == "line one\n"


def test_a_mismatch_exits_1_and_prints_the_difference(tmp_path, capsys):
    code, *_ = run_with(lambda lab: lab.say("line two"), tmp_path)

    assert code == 1
    out = capsys.readouterr().out
    assert "-line one" in out and "+line two" in out


def test_variable_output_does_not_make_the_comparison_fail(tmp_path):
    code, *_ = run_with(lambda lab: lab.say("joined at 12:01:02 offset=41 on 127.0.0.1:19092"), tmp_path,
                        expected="joined at <time> offset=<n> on 127.0.0.1:<port>\n")

    assert code == 0


def test_a_stopped_service_is_started_again_when_a_step_raises(tmp_path):
    def step(lab):
        lab.stop_service("schema-registry")
        raise RuntimeError("boom")

    code, _, services, _ = run_with(step, tmp_path)

    assert code == 1
    assert services.calls == [("stop", "schema-registry"), ("start", "schema-registry")]


def test_a_service_the_step_started_again_is_not_started_twice(tmp_path):
    def step(lab):
        lab.stop_service("kafka")
        lab.start_service("kafka")

    _, _, services, _ = run_with(step, tmp_path, expected="")

    assert services.calls == [("stop", "kafka"), ("start", "kafka")]


def test_lab_consumers_are_stopped_at_the_end_even_when_the_step_fails(tmp_path):
    procs = []

    def step(lab):
        proc = FakeProc()
        procs.append(proc)
        lab.track(proc)
        raise RuntimeError("boom")

    run_with(step, tmp_path)

    assert procs[0].stopped


def test_a_precondition_failure_exits_2_without_running_the_step(tmp_path, capsys):
    ran = []
    code, *_ = run_with(lambda lab: ran.append(1), tmp_path, services=FakeServices(healthy=()))

    assert code == 2 and ran == []
    assert "docker compose" in capsys.readouterr().err


def test_a_missing_expected_file_exits_1(tmp_path, capsys):
    code, *_ = run_with(lambda lab: lab.say("x"), tmp_path, expected=None)

    assert code == 1
    assert "expected" in capsys.readouterr().err


def test_the_leaves_behind_message_is_printed(tmp_path, capsys):
    run_with(lambda lab: lab.say("line one"), tmp_path)

    assert "demo drill leaves nothing" in capsys.readouterr().out


def test_only_loopback_and_the_local_compose_file_are_used_with_cloud_variables_set(monkeypatch):
    env = {"KAFKA_BOOTSTRAP_SERVERS": "pkc.confluent.cloud:9092", "KAFKA_API_KEY": "k", "KAFKA_API_SECRET": "s",
           "SCHEMA_REGISTRY_URL": "https://psrc.confluent.cloud", "PATH": "/bin"}

    settings = drill.settings_from(env)
    child = drill.child_env(env)

    assert settings.bootstrap.startswith("127.0.0.1:") and settings.registry_url.startswith("http://127.0.0.1:")
    cloud = ("KAFKA_BOOTSTRAP_SERVERS", "KAFKA_API_KEY", "KAFKA_API_SECRET", "SCHEMA_REGISTRY_URL")
    assert not any(name in child for name in cloud)
    assert child["PATH"] == "/bin"
    assert drill.compose_command("stop", "kafka")[:3] == ["docker", "compose", "-f"]
    assert drill.compose_command("stop", "kafka")[3].endswith("docker-compose.kafka.yml")


def test_the_four_drills_are_registered():
    assert set(drill.DRILLS) == {"stuck-consumer", "poison-message", "registry-down", "broker-restart"}


def test_an_unknown_drill_name_exits_2(capsys):
    assert drill.main(["nope"]) == 2


def test_main_turns_sigterm_into_an_interrupt_so_services_are_restored(monkeypatch):
    import signal

    handlers = {}
    monkeypatch.setattr(signal, "signal", lambda signum, handler: handlers.setdefault(signum, handler))
    monkeypatch.setattr(drill, "run_drill", lambda *args, **kwargs: 0)

    assert drill.main(["stuck-consumer"]) == 0
    with pytest.raises(KeyboardInterrupt):
        handlers[signal.SIGTERM](signal.SIGTERM, None)


def test_an_unreadable_group_state_is_not_an_empty_group(monkeypatch):
    from confluent_kafka import KafkaError, KafkaException
    from confluent_kafka import admin as admin_module

    class Future:
        def __init__(self, error):
            self.error = error

        def result(self, timeout=None):
            raise KafkaException(self.error)

    def admin_with(code):
        class Admin:
            def __init__(self, *args, **kwargs):
                pass

            def describe_consumer_groups(self, groups):
                return {groups[0]: Future(KafkaError(code))}

        return Admin

    cluster = drill.Cluster(lib.local_settings({}))
    monkeypatch.setattr(admin_module, "AdminClient", admin_with(KafkaError.GROUP_ID_NOT_FOUND))
    assert cluster.members("retail-practice") == {}
    monkeypatch.setattr(admin_module, "AdminClient", admin_with(KafkaError._TRANSPORT))
    with pytest.raises(drill.Precondition):
        cluster.members("retail-practice")
