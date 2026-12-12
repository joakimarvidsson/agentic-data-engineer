import json
import shutil
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from ade import engine

ROOT = Path("examples/duplicates")


@pytest.mark.parametrize("root", sorted(Path("examples").iterdir()))
def test_replay(root: Path) -> None:
    files = engine.snapshot(root)
    assert len(engine.diagnosis(files)["findings"]) == 1
    assert engine.propose("replay", files, {}, 1, 10, root / "recording.json") == engine.propose(
        "rules", files, {}, 1, 10, None
    )


def test_reject_wrong_replay() -> None:
    with pytest.raises(ValueError, match="does not match"):
        engine.propose(
            "replay", engine.snapshot(ROOT), {}, 1, 10, Path("examples/order/recording.json")
        )


def test_protected(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    shutil.copytree(ROOT, root)
    (root / "evaluation").mkdir()
    (root / "evaluation/private.py").write_text("excluded")
    assert "evaluation/private.py" not in engine.snapshot(root)
    (root / "tests/linked.py").symlink_to((root / "evaluation/private.py").resolve())
    with pytest.raises(ValueError, match="Linked"):
        engine.snapshot(root)


def test_failure_does_not_write_workspace(tmp_path: Path) -> None:
    files = engine.snapshot(ROOT)
    checks = dict(code=1, passed=False, output="broken")
    with patch.object(engine, "validate", return_value=checks) as validator:
        outcome = engine.repair(ROOT, tmp_path, attempts=2)
        assert validator.call_count == 3
    assert engine.snapshot(ROOT) == files
    assert outcome["status"] == "unresolved"
    assert not list(tmp_path.rglob("review.patch"))


def test_handoff(tmp_path: Path) -> None:
    inputs = engine.snapshot(ROOT)

    def validate(proposal: engine.Workspace, timeout: int) -> dict[str, Any]:
        changed = [k for k, v in proposal.items() if inputs[k] != v]
        assert changed in ([], [engine.SOURCE])
        return dict(code=0 if changed else 1, passed=bool(changed), output="example")

    with patch.object(engine, "validate", side_effect=validate):
        trace = engine.repair(ROOT, tmp_path)
    bundle = tmp_path / trace["run"]
    assert json.loads((bundle / "trace.json").read_text()) == trace
    assert (bundle / "review.patch").read_text().startswith("--- a/starter/pipeline.py")
    assert trace["status"] == "review required"


def test_limits(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        engine.repair(ROOT, tmp_path, attempts=4)
    with pytest.raises(ValueError):
        engine.repair(ROOT, ROOT / "starter")


def test_timeout_cleanup() -> None:
    with patch.object(
        subprocess, "run", side_effect=[subprocess.TimeoutExpired("docker", 3), None]
    ) as run:
        assert engine.validate(engine.snapshot(ROOT), 3)["code"] == 124
        cmd = run.call_args_list[0].args[0]
        assert {"--network=none", "--read-only", "--pull=never", "--cap-drop=ALL"} <= set(cmd)
        assert run.call_args_list[1].args[0][:3] == ["docker", "rm", "-f"]


def test_docker_missing(tmp_path: Path) -> None:
    with patch.object(subprocess, "run", side_effect=FileNotFoundError):
        trace = engine.repair(ROOT, tmp_path)
    assert trace["status"] == "unresolved" and not trace["attempts"]
