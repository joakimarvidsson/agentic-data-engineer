import json
from pathlib import Path

from starter.pipeline import transform


def test_example():
    cases = json.loads(Path("seed_data/example.json").read_text())
    assert [transform(*args) for args in cases] == [[2, 4], [1, 4, 5]]
