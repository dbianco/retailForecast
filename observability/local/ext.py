"""F13b: start and stop the F13 stack with the extension that OBSERVABILITY_EXT selects (contracts/selection.md).

``none`` (default) is the F13 core alone, ``local`` adds Loki, Tempo and Alloy, ``datadog`` adds a Datadog Agent and the
lag publisher. ``compose.yml`` is never edited: an extension is an override file. ``drill`` checks the Agent offline.

Exit codes: 0 done, 1 failure, 2 configuration.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from datadog_site import check_site  # noqa: E402

VALUES = ("none", "local", "datadog")
HOSTED_KEYS = ("DD_API_KEY", "DD_APP_KEY", "DD_SITE")
# The offline drill runs apart from the stack, with placeholders only: what the settings hold is replaced.
DRILL_PROJECT = "retail-f13b-drill"
DRILL_SETTINGS = {
    "GRAFANA_ADMIN_PASSWORD": "drill", "WEBHOOK_PASSWORD": "drill", "ADAPTER_METRICS_PORT": "9404",
    "DD_API_KEY": "00000000000000000000000000000000", "DD_APP_KEY": "", "DD_SITE": "datadoghq.com",
}


class ConfigurationError(Exception):
    """A wrong or missing setting. The message never holds a setting's value."""


class Machine:
    """The side effects, so that the tests can replace them."""

    root = ROOT
    local = ROOT / "observability" / "local"
    env = os.environ

    def run(self, command, env=None) -> int:
        try:
            return subprocess.run(command, cwd=self.root, env=env).returncode
        except OSError as error:
            print(f"cannot run {command[0]}: {type(error).__name__}", file=sys.stderr)
            return 1


def stack_settings(path: Path) -> dict:
    """``KEY=value`` lines of the stack's ignored ``.env``."""
    values: dict = {}
    if path.is_file():
        for line in path.read_text().splitlines():
            key, separator, value = line.partition("=")
            if separator and not key.lstrip().startswith("#"):
                values[key.strip()] = value.strip()
    return values


def selection(env: Mapping[str, str], settings: Mapping[str, str]) -> str:
    value = (env.get("OBSERVABILITY_EXT") or "").strip() or settings.get("OBSERVABILITY_EXT") or "none"
    if value not in VALUES:
        raise ConfigurationError(f"OBSERVABILITY_EXT must be one of {', '.join(VALUES)}")
    return value


def compose_environment(env: Mapping[str, str], settings: Mapping[str, str], name: str) -> dict:
    """What compose sees. The hosted settings come from the stack's ``.env`` only, and only for ``datadog``."""
    given = {key: value for key, value in env.items() if key not in HOSTED_KEYS}
    if name != "datadog":
        return given
    if not settings.get("DD_API_KEY"):
        raise ConfigurationError("DD_API_KEY is not set in observability/local/.env")
    try:
        site = check_site(settings.get("DD_SITE"))
    except ValueError as error:
        raise ConfigurationError(str(error)) from None
    given.update(DD_API_KEY=settings["DD_API_KEY"], DD_APP_KEY=settings.get("DD_APP_KEY", ""), DD_SITE=site)
    return given


def compose(machine, *overrides: Path) -> list:
    command = ["docker", "compose"]
    for path in (machine.local / "compose.yml", *overrides):
        command += ["-f", str(path)]
    return command


def up(machine) -> int:
    settings = stack_settings(machine.local / ".env")
    name = selection(machine.env, settings)
    env = compose_environment(machine.env, settings, name)
    overrides = [] if name == "none" else [machine.local / f"compose.ext-{name}.yml"]
    if overrides:
        # Created here, by the user, so that Docker does not create it as root for the mount.
        (machine.root / "tmp" / "observability" / "logs").mkdir(parents=True, exist_ok=True)
    return 0 if machine.run(compose(machine, *overrides) + ["up", "-d", "--remove-orphans"], env=env) == 0 else 1


def down(machine) -> int:
    env = compose_environment(machine.env, {}, "none")
    return 0 if machine.run(compose(machine) + ["down", "--remove-orphans"], env=env) == 0 else 1


def drill(machine) -> int:
    """Gate L9: the real Agent with the committed configuration against a stand-in, on a network with no route out."""
    base = compose(machine, machine.local / "compose.ext-datadog.yml",
                   machine.local.parent / "datadog" / "drill" / "compose.drill.yml")
    command = base[:2] + ["-p", DRILL_PROJECT] + base[2:]
    env = {**machine.env, **DRILL_SETTINGS}
    try:
        if machine.run(command + ["up", "-d", "datadog-agent", "stand-in"], env=env) != 0:
            return 1
        arrived = machine.run(command + ["wait", "stand-in"], env=env)
        machine.run(command + ["exec", "-T", "datadog-agent", "agent", "check", "openmetrics"], env=env)
        machine.run(command + ["exec", "-T", "datadog-agent", "agent", "status"], env=env)
        if arrived != 0:
            machine.run(command + ["logs", "--tail", "80", "datadog-agent"], env=env)
        machine.run(command + ["logs", "--no-log-prefix", "stand-in"], env=env)
        return 0 if arrived == 0 else 1
    finally:
        machine.run(command + ["down", "--volumes", "--remove-orphans"], env=env)


def main(argv=None, machine=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("up", "down", "drill"))
    arguments = parser.parse_args(argv)
    machine = machine or Machine()
    try:
        return {"up": up, "down": down, "drill": drill}[arguments.command](machine)
    except ConfigurationError as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
