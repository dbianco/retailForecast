"""F16: the sample descriptions of the committed CRM extract (FR-027)."""
import hashlib
import json
import re

from sql_harness import ROOT

from seed_odoo_crm import DESCRIPTIONS, SEED, sample_descriptions

# Every record without its ``description`` key, computed from the file before the descriptions were added
OTHER_VALUES_HASH = "91757a95542fef8ab9a6972f1761c51d444bc713a104a042da60843ad59c05c6"


def records():
    (path,) = (ROOT / "data" / "odoo" / "crm_lead").glob("*.jsonl")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_about_fifteen_percent_have_no_description():
    found = records()
    share = sum(1 for r in found if not r["description"]) / len(found)
    assert 0.10 <= share <= 0.20


def test_about_ten_texts_per_tone():
    assert set(DESCRIPTIONS) == {"positive", "neutral", "negative"}
    assert all(9 <= len(texts) <= 11 for texts in DESCRIPTIONS.values())
    used = {r["description"] for r in records() if r["description"]}
    assert used == {f"<p>{text}</p>" for texts in DESCRIPTIONS.values() for text in texts}


def test_the_texts_hold_no_personal_data():
    partners = [json.loads(line)["name"] for path in (ROOT / "data" / "odoo" / "res_partner").glob("*.jsonl")
                for line in path.read_text(encoding="utf-8").splitlines()]
    for text in (t for texts in DESCRIPTIONS.values() for t in texts):
        assert text.isascii()
        assert not re.search(r"@|\d{5,}|\d[\d -]{6,}\d", text), text
        assert not [name for name in partners if name in text], text


def test_the_committed_file_is_what_the_seed_writes():
    by_id = sorted(records(), key=lambda r: r["id"])
    assert [r["description"] for r in by_id] == sample_descriptions(len(by_id))


def test_the_seed_uses_its_own_stream():
    assert SEED == 7 and sample_descriptions(5) == sample_descriptions(5)


def test_every_other_value_is_unchanged():
    digest = hashlib.sha256()
    for record in records():
        record.pop("description", None)
        digest.update((json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n").encode())
    assert digest.hexdigest() == OTHER_VALUES_HASH
