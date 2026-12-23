"""F14: the task ``refresh_serving`` of ``retail_daily``, with a fake jobs client."""
from datetime import timedelta
from types import SimpleNamespace

import pytest

from serving_lib import RefreshError, trigger_serving_refresh


def job(job_id, role=None):
    tags = {"retail_role": role} if role else None
    return SimpleNamespace(job_id=job_id, settings=SimpleNamespace(tags=tags, name=f"job {job_id}"))


class Jobs:
    def __init__(self, jobs=(), result="SUCCESS", refuse=None):
        self.jobs, self.result, self.refuse = list(jobs), result, refuse
        self.started, self.awaited = [], []

    def list(self):
        return iter(self.jobs)

    def run_now(self, job_id):
        if self.refuse:
            raise self.refuse
        self.started.append(job_id)

        def result(timeout):
            self.awaited.append((job_id, timeout))
            state = SimpleNamespace(result_state=self.result and SimpleNamespace(value=self.result),
                                    state_message="the publish task failed")
            return SimpleNamespace(state=state, run_page_url="https://example/run/1")

        return SimpleNamespace(result=result)


def run(jobs):
    messages = []
    return trigger_serving_refresh(jobs, log=messages.append), messages


def test_without_a_tagged_job_nothing_is_started():
    jobs = Jobs([job(1), job(2, "something_else")])
    outcome, messages = run(jobs)
    assert outcome == "absent" and not jobs.started
    assert "not deployed" in messages[0]


def test_the_tagged_job_is_started_and_awaited():
    jobs = Jobs([job(1), job(2, "serving_refresh")])
    outcome, _ = run(jobs)
    assert outcome == "succeeded"
    assert jobs.started == [2] and jobs.awaited[0][0] == 2
    assert timedelta(minutes=20) < jobs.awaited[0][1] <= timedelta(seconds=3600)


@pytest.mark.parametrize("result", ["FAILED", "CANCELED", "TIMEDOUT", None])
def test_a_run_that_did_not_succeed_raises_with_its_message(result):
    with pytest.raises(RefreshError, match="the publish task failed"):
        run(Jobs([job(2, "serving_refresh")], result=result))


def test_a_refused_start_raises_with_its_message():
    with pytest.raises(RefreshError, match="not allowed to run job"):
        run(Jobs([job(2, "serving_refresh")], refuse=PermissionError("not allowed to run job 2")))


def test_two_tagged_jobs_are_an_error_and_start_nothing():
    jobs = Jobs([job(2, "serving_refresh"), job(3, "serving_refresh")])
    with pytest.raises(RefreshError, match="2, 3"):
        run(jobs)
    assert not jobs.started
