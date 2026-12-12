import json
from pathlib import Path
from unittest.mock import patch

import pytest

from ade.engine import MODES, RESERVED
from handoff import prepare


def test_exchange_separates_evidence(tmp_path: Path) -> None:
    with (
        patch("handoff.RESERVED", {"nulls"}),
        patch("handoff.validate", return_value={"code": 1, "output": "failed"}),
    ):
        prepare(Path("examples"), tmp_path)
        with pytest.raises(FileExistsError):
            prepare(Path("examples"), tmp_path)
    requests = {m: json.loads((tmp_path / m / "nulls/request.json").read_text()) for m in MODES}
    assert not requests["direct"]["diagnosis"]
    assert requests["diagnostic"]["diagnosis"]["failure"] == "failed"
    assert requests["retry"] == requests["diagnostic"]
    assert requests["direct"]["workspace"] == requests["retry"]["workspace"]


def test_published_pairs_have_both_checks() -> None:
    rows = json.loads(Path("reports/handoff.json").read_text())["trials"]
    assert len(rows) == len(RESERVED) * len(MODES)
    assert {(r["task"], r["mode"]) for r in rows} == {(t, m) for t in RESERVED for m in MODES}
    for row in rows:
        credited = [a["public_pass"] and a["independent_pass"] for a in row["attempts"]]
        assert row["first_pass"] == credited[0]
        assert row["eventual_pass"] == any(credited)
