"""OBSERVABILITY_EXT (F13b, FR-001 to FR-003): what `make f13b-up` and `f13b-down` run. No Docker, no process."""
from __future__ import annotations

import pytest

import ext

BASE = "observability/local/compose.yml"


class FakeMachine:
    def __init__(self, root, settings="", env=None, code=0):
        self.root, self.local = root, root / "observability" / "local"
        self.local.mkdir(parents=True)
        (self.local / ".env").write_text(settings)
        self.env = dict(env or {})
        self.code = code
        self.commands, self.environments = [], []
        self.log_folder_existed = None

    def run(self, command, env=None) -> int:
        self.log_folder_existed = (self.root / "tmp" / "observability" / "logs").is_dir()
        self.commands.append([str(part).replace(f"{self.root}/", "") for part in command])
        self.environments.append(dict(env or {}))
        return self.code


def up(machine) -> int:
    return ext.main(["up"], machine)


def test_the_default_is_the_core_alone(tmp_path):
    machine = FakeMachine(tmp_path)

    assert up(machine) == 0
    assert machine.commands == [["docker", "compose", "-f", BASE, "up", "-d", "--remove-orphans"]]


@pytest.mark.parametrize("name", ["local", "datadog"])
def test_an_extension_adds_its_override_file(tmp_path, name):
    machine = FakeMachine(tmp_path, f"OBSERVABILITY_EXT={name}\nDD_API_KEY=abc\n")

    assert up(machine) == 0
    assert machine.commands == [["docker", "compose", "-f", BASE, "-f", f"observability/local/compose.ext-{name}.yml",
                                 "up", "-d", "--remove-orphans"]]
    assert machine.log_folder_existed


def test_the_environment_beats_the_settings_file(tmp_path):
    machine = FakeMachine(tmp_path, "OBSERVABILITY_EXT=datadog\n", {"OBSERVABILITY_EXT": "local"})

    assert up(machine) == 0
    assert "observability/local/compose.ext-local.yml" in machine.commands[0]


def test_an_empty_environment_value_does_not_beat_the_file(tmp_path):
    machine = FakeMachine(tmp_path, "OBSERVABILITY_EXT=local\n", {"OBSERVABILITY_EXT": ""})

    assert up(machine) == 0
    assert "observability/local/compose.ext-local.yml" in machine.commands[0]


def test_an_unknown_value_is_refused_with_the_three(tmp_path, capsys):
    machine = FakeMachine(tmp_path, env={"OBSERVABILITY_EXT": "hosted"})

    assert up(machine) == 2
    error = capsys.readouterr().err
    assert all(value in error for value in ("none", "local", "datadog"))
    assert machine.commands == []


def test_datadog_needs_the_key_in_the_settings_file(tmp_path, capsys):
    machine = FakeMachine(tmp_path, "DD_API_KEY=\n", {"OBSERVABILITY_EXT": "datadog", "DD_API_KEY": "from-the-shell"})

    assert up(machine) == 2
    captured = capsys.readouterr()
    assert "DD_API_KEY" in captured.err
    assert "from-the-shell" not in captured.err + captured.out
    assert machine.commands == []


def test_datadog_refuses_an_unknown_site(tmp_path, capsys):
    machine = FakeMachine(tmp_path, "OBSERVABILITY_EXT=datadog\nDD_API_KEY=secret-key\nDD_SITE=datadoghq.example\n")

    assert up(machine) == 2
    captured = capsys.readouterr()
    assert "DD_SITE" in captured.err
    assert "secret-key" not in captured.err + captured.out
    assert machine.commands == []


def test_datadog_gets_the_keys_of_the_file_over_those_of_the_shell(tmp_path):
    machine = FakeMachine(tmp_path, "OBSERVABILITY_EXT=datadog\nDD_API_KEY=file-key\nDD_SITE=datadoghq.eu\n",
                          {"DD_API_KEY": "shell-key", "DD_APP_KEY": "shell-app", "DD_SITE": "typo.example", "PATH": "/bin"})

    assert up(machine) == 0
    given = machine.environments[0]
    assert given["DD_API_KEY"] == "file-key"
    assert given["DD_APP_KEY"] == ""
    assert given["DD_SITE"] == "datadoghq.eu"
    assert given["PATH"] == "/bin"


@pytest.mark.parametrize("name", ["none", "local"])
def test_no_hosted_setting_reaches_compose_outside_datadog(tmp_path, name):
    machine = FakeMachine(tmp_path, f"OBSERVABILITY_EXT={name}\nDD_API_KEY=file-key\n",
                          {"DD_API_KEY": "shell-key", "DD_APP_KEY": "shell-app", "DD_SITE": "datadoghq.eu"})

    assert up(machine) == 0
    assert not [key for key in machine.environments[0] if key.startswith("DD_")]


def test_down_removes_both_extensions(tmp_path):
    machine = FakeMachine(tmp_path, "OBSERVABILITY_EXT=not-even-checked\n")

    assert ext.main(["down"], machine) == 0
    assert machine.commands == [["docker", "compose", "-f", BASE, "down", "--remove-orphans"]]


def test_a_compose_failure_is_exit_1(tmp_path):
    assert up(FakeMachine(tmp_path, code=17)) == 1
