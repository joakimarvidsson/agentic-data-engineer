import json
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import Mock

import pytest

from ade.engine import MODES
from incident_exchange import collect, fingerprint, prepare, write_once


@pytest.fixture
def panel(tmp_path: Path) -> tuple[Path, ModuleType, Path]:
    root = tmp_path / "exchange"
    pack = tmp_path / "private"
    bench = Mock()
    bench.__file__ = __file__
    bench.ROOT = tmp_path / "incidents"
    for i in range(12):
        task = bench.ROOT / f"case_{i}"
        write_once(task / "manifest.json", dict(version="1", editable=["pipeline.py", "policy.py"]))
        (task / "problem.md").write_text("Repair")
        write_once(task / "public.json", [dict(input={"x": 1}, expected=1)])
        write_once(task / "evaluation.json", [dict(input={"x": 2}, expected="held-out")])
        write_once(pack / (task.name + ".json"), [dict(input={"x": 3}, expected="private-value")])
        code = task / "starter"
        code.mkdir()
        (code / "pipeline.py").write_text("policy.run()")
        (code / "policy.py").write_text("broken")

    def read(task: Path, folder: Path) -> dict[str, str]:
        return {name: (folder / name).read_text() for name in ("pipeline.py", "policy.py")}

    def score(
        task: Path, folder: Path, *, pack: Path | None = None, visible_only: bool = False
    ) -> dict[str, Any]:
        assert visible_only == (pack is None)
        sets = {"visible": json.loads((task / "public.json").read_text())}
        source = read(task, folder)
        checks = {"visible": source["policy.py"] != "broken"}
        if pack:
            assert (root / "sealed.json").is_file()
            sets.update(
                extended=json.loads((task / "evaluation.json").read_text()),
                independent=json.loads((pack / (task.name + ".json")).read_text()),
            )
            checks.update(extended=True, independent=source["policy.py"] == "correct")
        return dict(
            source_hash=fingerprint(source),
            cases_hash=fingerprint(sets),
            version="1",
            task=task.name,
            checks=checks,
            passed=all(checks.values()),
            seconds=1,
            peak_kib=20,
        )

    bench.read_source.side_effect = read
    bench.score.side_effect = score
    prepare(root, bench, pack, "image")
    return root, bench, pack


def answer(folder: Path, value: str) -> None:
    folder.mkdir()
    (folder / "pipeline.py").write_text("policy.run()")
    (folder / "policy.py").write_text(value)


def test_freeze_then_collect(panel: tuple[Path, Any, Path]) -> None:
    root, bench, pack = panel
    for file in root.glob("*/*/request.json"):
        assert "held-out" not in file.read_text() and "private-value" not in file.read_text()
        mode = file.parent.parent.name
        assert ("diagnosis" in json.loads(file.read_text())) == (mode != "direct")
        answer(file.parent / "1", "broken" if mode == "retry" else "partial")
    assert not collect(root, bench, pack, "image")
    assert not (root / "sealed.json").exists()
    assert bench.score.call_count == 36
    for feedback in (root / "retry").glob("*/feedback-1.json"):
        assert "private-value" not in feedback.read_text()
        answer(feedback.parent / "2", "correct")
    assert collect(root, bench, pack, "image")
    assert bench.score.call_count == 96
    rows = json.loads((root / "results.json").read_text())["rows"]
    assert len(rows) == 12 * len(MODES)
    assert not any(row["first_pass"] for row in rows)
    assert sum(row["eventual_pass"] for row in rows) == 12
    assert collect(root, bench, pack, "image")
    assert bench.score.call_count == 96
    record = next((root / "records").glob("*-full.json"))
    record.write_text(record.read_text().replace('"seconds": 1', '"seconds": 9'))
    with pytest.raises(ValueError, match="digest"):
        collect(root, bench, pack, "image")


def test_changed_controls_and_requests(panel: tuple[Path, Any, Path]) -> None:
    root, bench, pack = panel
    with pytest.raises(ValueError, match="Protocol"):
        collect(root, bench, pack, "wrong")
    req = next(root.glob("*/*/request.json"))
    req.write_text("{}")
    with pytest.raises(ValueError, match="Request"):
        collect(root, bench, pack, "image")
    (pack / "case_1.json").write_text('[{"input":1,"expected":0}]')
    with pytest.raises(ValueError, match="Protocol"):
        collect(root, bench, pack, "image")
    assert not bench.score.called


def test_reject_replacement_and_skip(panel: tuple[Path, Any, Path]) -> None:
    root, bench, pack = panel
    folder = root / "retry/case_0"
    answer(folder / "1", "broken")
    answer(folder / "2", "correct")
    with pytest.raises(ValueError, match="Revision"):
        collect(root, bench, pack, "image")
    (folder / "1/policy.py").write_text("changed")
    with pytest.raises(ValueError, match="digest|Inconsistent"):
        collect(root, bench, pack, "image")


def test_inconsistent_score_rejected(panel: tuple[Path, Any, Path]) -> None:
    root, bench, pack = panel
    answer(root / "direct/case_0/1", "correct")
    original = bench.score.side_effect

    def invalid(*args: Any, **kwargs: Any) -> dict[str, Any]:
        return dict(original(*args, **kwargs), passed=False)

    bench.score.side_effect = invalid
    with pytest.raises(ValueError, match="Inconsistent"):
        collect(root, bench, pack, "image")
    assert not (root / "sealed.json").exists()
