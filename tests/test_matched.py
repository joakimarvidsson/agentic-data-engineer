from pathlib import Path
from unittest.mock import patch

import pytest

from matched import credited, stage


def test_timeout_keeps_an_independent_pass_from_receiving_credit(tmp_path: Path) -> None:
    with (
        patch("matched.validate", side_effect=[{"code": 1, "output": "broken"}, TimeoutError()]),
        patch("matched.propose", autospec=True, return_value="x=1"),
    ):
        state = stage(Path("examples/nulls"), tmp_path / "run", "direct")
    assert state["timeout"]
    row = state["attempts"][0]
    assert not credited({**row, "independent_pass": True})
    assert credited({**row, "public_pass": True, "independent_pass": True})


def test_interrupted_arms_are_never_silently_retried(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="Unsealed run"):
        stage(Path("examples/nulls"), tmp_path, "direct")
