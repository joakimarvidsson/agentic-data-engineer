"""Offline proposal exchange for an external author with no access to scoring."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from ade.engine import MODES, RESERVED, diagnosis, digest, snapshot, validate


def prepare(tasks: Path, exchange: Path) -> None:
    for name in sorted(RESERVED):
        files = snapshot(tasks / name)
        check = validate(files, 120)
        if check["code"] != 1:
            raise RuntimeError(f"Invalid baseline for {name}: {check['code']}")
        for mode in MODES:
            folder = exchange / mode / name
            folder.mkdir(parents=True, exist_ok=True)
            evidence = {} if mode == "direct" else dict(diagnosis(files), failure=check["output"])
            with (folder / "request.json").open("x") as stream:
                json.dump(dict(workspace=files, diagnosis=evidence), stream, indent=2)


def collect(exchange: Path, tasks: Path, pack: Path, out: Path) -> None:
    from importlib import import_module

    isolation = import_module("pipelinebench.isolation")
    load = import_module("pipelinebench.tasks").load_task
    rows: list[dict[str, Any]] = []

    def visible(case: tuple[str, str]) -> dict[str, Any]:
        name, mode = case
        files = snapshot(tasks / name)
        folder = exchange / mode / name
        row: dict[str, Any] = dict(task=name, mode=mode, attempts=[])
        for i in range(1, 4 if mode == "retry" else 2):
            path = folder / str(i) / "starter/pipeline.py"
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 128000:
                raise ValueError(f"Missing {path}")
            candidate = path.read_text()
            result = validate({**files, "starter/pipeline.py": candidate}, 120)
            if result["code"] not in (0, 1):
                raise RuntimeError(f"Public execution interrupted for {name}")
            row["attempts"].append(
                dict(
                    attempt=i,
                    sha256=digest(candidate),
                    public_pass=result["passed"],
                    public_seconds=result["seconds"],
                )
            )
            if result["passed"]:
                break
            if (
                mode == "retry"
                and i < 3
                and not (folder / str(i + 1) / "starter/pipeline.py").exists()
            ):
                (folder / "feedback.txt").write_text(result["output"])
                raise ValueError(f"Public retry required for {name}")
        return row

    with ThreadPoolExecutor(3) as pool:
        rows = list(
            pool.map(visible, [(name, mode) for name in sorted(RESERVED) for mode in MODES])
        )
    seal = out.with_suffix(".sealed")
    payload = [(r["task"], r["mode"], [a["sha256"] for a in r["attempts"]]) for r in rows]
    if seal.exists() and seal.read_text() != json.dumps(payload):
        raise ValueError("Submissions changed after sealing")
    seal.write_text(json.dumps(payload))

    def independent(r: dict[str, Any]) -> None:
        for a in r["attempts"]:
            folder = exchange / r["mode"] / r["task"] / str(a["attempt"])
            if digest((folder / "starter/pipeline.py").read_text()) != a["sha256"]:
                raise ValueError("Changed submission")
            result = isolation.isolated(load(r["task"], tasks), folder, pack)
            a.update(independent_pass=result.passed, evaluation_seconds=result.duration_seconds)
        scores = [a["public_pass"] and a["independent_pass"] for a in r["attempts"]]
        r.update(first_pass=scores[0], eventual_pass=any(scores))

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(independent, rows))
    out.write_text(json.dumps(dict(pack=isolation.pack_digest(pack), trials=rows), indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["prepare", "collect"])
    parser.add_argument("exchange", type=Path)
    parser.add_argument("--bench", type=Path, default=Path("../pipelinebench"))
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--out", type=Path, default=Path(".ade/handoff.json"))
    args = parser.parse_args()
    root = args.bench.resolve() / "benchmark/tasks"
    if args.phase == "prepare":
        prepare(root, args.exchange)
    else:
        if not args.pack or not args.pack.is_dir():
            parser.error("Private evaluation pack required")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        collect(args.exchange, root, args.pack, args.out)
