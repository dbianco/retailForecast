"""F7b: the files of the enforced access mode are exactly the ones merged before it (``origin/dbianco``, commit 1b90a1e).

Four files are pinned by git blob hash: the two enforced notebooks and the two pipeline ``.sql`` files.
``src/pipeline/retail_stream_pipeline.py`` is not covered. A deliberate change to a pinned file is out of scope for F7b; a
later feature that makes one updates the constant in the same commit.
"""
import hashlib
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent

BLOBS = {
    "src/05_access_control.sql": "bdd526507b148f1680438ad7e48f723012ecc5e4",
    "src/05c_apply_access.sql": "cb8f5c75af33fa47483ab1ea4f9f17b0e55cd972",
    "src/pipeline/retail_pipeline.sql": "a4ce7023f880b163f32208e09c904674090d1a58",
    "src/pipeline/crm_pipeline.sql": "f8d8b9d3e25207eb8810175dac6e43ed411b4a69",
}

REGION = "WITH ROW FILTER ${catalog}.${schema}.retail_can_see_region ON (region)"
ANY_REGION = "WITH ROW FILTER ${catalog}.${schema}.retail_can_see_any_region ON (regions)"
CLAUSES = {
    "src/pipeline/retail_pipeline.sql": [REGION, REGION],
    "src/pipeline/crm_pipeline.sql": ["MASK ${catalog}.${schema}.retail_mask_email", ANY_REGION, ANY_REGION, REGION, REGION,
                                      REGION],
}


def blob_hash(path: Path) -> str:
    """The id git gives the file content, computed without git."""
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


@pytest.mark.parametrize("name", BLOBS)
def test_enforced_file_is_unchanged(name):
    assert blob_hash(ROOT / name) == BLOBS[name]


@pytest.mark.parametrize("name", CLAUSES)
def test_pipeline_row_filter_and_mask_clauses_are_unchanged(name):
    found = re.findall(r"WITH ROW FILTER\s+[\w.${}]+\s+ON\s*\([^)]*\)|\bMASK\s+[\w.${}]+", (ROOT / name).read_text())
    assert found == CLAUSES[name]


def test_the_default_access_mode_is_enforced():
    assert yaml.safe_load((ROOT / "databricks.yml").read_text())["variables"]["access_mode"]["default"] == "enforced"
