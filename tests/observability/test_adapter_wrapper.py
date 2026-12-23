"""scripts/run_adapter_local.sh with the extension settings (F13b): a copy of the script and a stub Gradle wrapper."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "run_adapter_local.sh"
NAMES = ("OBSERVABILITY_EXT", "TEMPO_OTLP_PORT", "DD_APM_PORT", "DD_API_KEY", "DD_APP_KEY", "DD_SITE",
         "GRAFANA_ADMIN_PASSWORD")


def run(root: Path, settings: str | None, **shell):
    (root / "scripts").mkdir()
    shutil.copy(SCRIPT, root / "scripts" / SCRIPT.name)
    (root / "observability" / "local").mkdir(parents=True)
    if settings is not None:
        (root / "observability" / "local" / ".env").write_text(settings)
    stub = root / "gradlew"
    stub.write_text("#!/usr/bin/env bash\nenv > passed.env\n")
    stub.chmod(0o755)
    env = {key: value for key, value in os.environ.items() if key not in NAMES}
    env.update(shell)
    done = subprocess.run(["bash", str(root / "scripts" / SCRIPT.name)], env=env, capture_output=True, text=True, timeout=30)
    passed = root / "passed.env"
    values = dict(line.split("=", 1) for line in passed.read_text().splitlines() if "=" in line) if passed.is_file() else None
    return done, values


def test_exports_only_the_selection_and_the_two_ports(tmp_path):
    settings = ("OBSERVABILITY_EXT=datadog\nTEMPO_OTLP_PORT=14318\nDD_APM_PORT=18126\nDD_API_KEY=secret\n"
                "DD_APP_KEY=secret-app\nDD_SITE=datadoghq.eu\nGRAFANA_ADMIN_PASSWORD=pw\n")

    done, passed = run(tmp_path, settings)

    assert done.returncode == 0, done.stderr
    assert (passed["OBSERVABILITY_EXT"], passed["TEMPO_OTLP_PORT"], passed["DD_APM_PORT"]) == ("datadog", "14318", "18126")
    assert not [key for key in ("DD_API_KEY", "DD_APP_KEY", "DD_SITE", "GRAFANA_ADMIN_PASSWORD") if key in passed]


def test_a_non_empty_shell_value_wins(tmp_path):
    done, passed = run(tmp_path, "OBSERVABILITY_EXT=datadog\nTEMPO_OTLP_PORT=14318\n", OBSERVABILITY_EXT="local",
                       TEMPO_OTLP_PORT="")

    assert done.returncode == 0, done.stderr
    assert (passed["OBSERVABILITY_EXT"], passed["TEMPO_OTLP_PORT"]) == ("local", "14318")


@pytest.mark.parametrize("settings", [None, "OBSERVABILITY_EXT=\nTEMPO_OTLP_PORT=\n# DD_APM_PORT=abc\n"])
def test_nothing_is_added_when_nothing_is_set(tmp_path, settings):
    done, passed = run(tmp_path, settings)

    assert done.returncode == 0, done.stderr
    assert not [key for key in NAMES if key in passed]


def test_datadog_needs_no_key_or_site_here(tmp_path):
    done, passed = run(tmp_path, "DD_SITE=typo.example\n", OBSERVABILITY_EXT="datadog")

    assert done.returncode == 0, done.stderr
    assert "DD_API_KEY" not in passed


def test_a_key_in_the_shell_is_not_given_to_the_adapter(tmp_path):
    done, passed = run(tmp_path, "OBSERVABILITY_EXT=datadog\n", DD_API_KEY="shell-secret", DD_APP_KEY="shell-app")

    assert done.returncode == 0, done.stderr
    assert "DD_API_KEY" not in passed and "DD_APP_KEY" not in passed


@pytest.mark.parametrize("settings, named", [
    ("OBSERVABILITY_EXT=hosted\n", "OBSERVABILITY_EXT"),
    ("TEMPO_OTLP_PORT=43x8\n", "TEMPO_OTLP_PORT"),
    ("DD_APM_PORT=-1\n", "DD_APM_PORT"),
])
def test_a_wrong_value_stops_before_gradle(tmp_path, settings, named):
    done, passed = run(tmp_path, settings)

    assert done.returncode == 2
    assert named in done.stderr
    assert passed is None
