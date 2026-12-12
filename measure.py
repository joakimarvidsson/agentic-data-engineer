"""Collect a controlled offline comparison without API calls."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from ade.engine import MODES, repair


def measure(pair: tuple[Path, str]) -> dict[str, Any]:
    path, mode = pair
    result = repair(path, Path(".ade"), mode=mode)
    if not result.get("attempts"):
        raise RuntimeError(result)
    return dict(
        task=path.name,
        mode=mode,
        status=result["status"],
        baseline_pass=result["baseline"]["passed"],
        category=result["diagnosis"]["findings"][0]["category"],
        reason=result["diagnosis"]["findings"][0]["reason"],
        checks=[
            dict(passed=t["passed"], seconds=t["seconds"], attempt=t["attempt"])
            for t in result["attempts"]
        ],
    )


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        trials = list(
            pool.map(
                measure,
                [(path, mode) for path in sorted(Path("examples").iterdir()) for mode in MODES],
            )
        )
    Path("reports/demo.json").write_text(
        json.dumps(
            dict(provider="rules", scope="synthetic public checks only", trials=trials), indent=2
        )
        + "\n"
    )
