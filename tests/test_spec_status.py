"""The ``**Status**:`` line of every spec follows its tasks and gates.

The SDLC bot moves a spec from ``Draft`` to ``Completed`` when the implement reviews pass (``.sdlc-bot/README.md``,
"Spec status"). Nothing else keeps the field honest, so this test does:

* ``Completed`` needs every task ticked.
* ``Completed, workspace gates pending`` is used exactly when ``tasks.md`` or ``gates.md`` still has a ``NOT RUN``
  line; without one the suffix is stale and must go, with one it must not be missing.
* ``Draft`` is only for a spec that still has an open task, or no tasks yet.
"""

import re
from pathlib import Path

import pytest

SPECS = sorted(p for p in (Path(__file__).resolve().parent.parent / "specs").iterdir() if p.is_dir())
STATUS = re.compile(r"^\*\*Status\*\*: (?P<value>.+)$", re.MULTILINE)
COMPLETED = re.compile(r"^Completed \(\d{4}-\d{2}-\d{2}\)(?P<pending>, workspace gates pending)?$")
OPEN_TASK = re.compile(r"^- \[ \] T\d+", re.MULTILINE)


def _text(spec: Path, name: str) -> str:
    path = spec / name
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _status(spec: Path) -> str:
    found = STATUS.findall(_text(spec, "spec.md"))
    assert len(found) == 1, f"{spec.name}/spec.md needs exactly one **Status**: line, found {len(found)}"
    return found[0]


@pytest.mark.parametrize("spec", SPECS, ids=lambda p: p.name)
def test_the_status_matches_the_tasks_and_the_gates(spec):
    status = _status(spec)
    tasks = _text(spec, "tasks.md")
    has_open_task = bool(OPEN_TASK.search(tasks))
    has_not_run = "NOT RUN" in tasks or "NOT RUN" in _text(spec, "gates.md")

    if status.startswith("Draft"):
        assert has_open_task or not tasks, (
            f"{spec.name} is Draft but every task is ticked: set Completed, with ', workspace gates pending' if NOT RUN remains"
        )
        return

    match = COMPLETED.match(status)
    assert match, f"{spec.name}: status {status!r} is neither Draft nor 'Completed (YYYY-MM-DD)[, workspace gates pending]'"
    assert not has_open_task, f"{spec.name} is Completed but tasks.md has an unticked task"
    assert bool(match.group("pending")) == has_not_run, (
        f"{spec.name}: 'workspace gates pending' must be present exactly when a NOT RUN line exists "
        f"(NOT RUN found: {has_not_run})"
    )
