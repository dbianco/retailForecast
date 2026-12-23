"""F16: the offline demo runs the fill twice and prints what the two widgets would show."""
import re

import f16_local_demo


def test_the_demo(capsys):
    f16_local_demo.main()
    lines = capsys.readouterr().out.splitlines()
    assert "not real AI output" in lines[0]
    runs = [dict(re.findall(r"(\w+)=(\d+)", line)) for line in lines if line.startswith("run ")]
    assert int(runs[0]["sentiment_calls"]) > 0 and int(runs[0]["digest_calls"]) > 0
    assert runs[1]["sentiment_calls"] == runs[1]["digest_calls"] == "0"
    for name in ("crm_opportunity_sentiment", "crm_at_risk_digest"):
        start = next(i for i, line in enumerate(lines) if name in line)
        assert int(re.search(r"(\d+) rows", lines[start]).group(1)) > 0
