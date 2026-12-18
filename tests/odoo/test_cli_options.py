import pytest
import requests

from odoo_client import OdooRetriesExhausted, RetryPolicy
from odoo_extract import parse_args


def test_defaults_match_the_retry_policy():
    args = parse_args([])
    policy = RetryPolicy()
    assert args.max_attempts == policy.max_attempts and args.max_wait == policy.max_delay


def test_overrides_build_a_policy_that_is_honoured(make_client, sleeps):
    args = parse_args(["--max-attempts", "3", "--max-wait", "5"])
    policy = RetryPolicy(max_attempts=args.max_attempts, max_delay=float(args.max_wait), base_delay=4, jitter=0)
    client, session = make_client([requests.Timeout()] * 3, policy=policy)
    with pytest.raises(OdooRetriesExhausted):
        client.call("m", "x")
    assert len(session.requests) == 3 and sleeps == [4, 5] and max(sleeps) <= 5


def test_defaults_for_other_options():
    args = parse_args([])
    assert args.out == "./extract" and args.volume is None and args.full is False


@pytest.mark.parametrize("option", ["--max-attempts", "--max-wait"])
@pytest.mark.parametrize("value", ["0", "-1", "2.5", "abc"])
def test_invalid_values_exit_2(option, value, capsys):
    with pytest.raises(SystemExit) as info:
        parse_args([option, value])
    assert info.value.code == 2
    assert "positive integer" in capsys.readouterr().err
