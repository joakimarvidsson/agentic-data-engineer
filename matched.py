"""Maintainer-only experiment. Preflight is read-only. Run in PipelineBench's locked environment."""

import argparse
import json
import math
import subprocess
import time
from importlib import import_module
from pathlib import Path
from typing import Any

from ade.engine import IMAGE, MODES, RESERVED, diagnosis, digest, propose, snapshot, validate


def version(folder: Path) -> str:
    if subprocess.check_output(
        ["git", "-C", str(folder), "status", "--porcelain", "--untracked-files=no"]
    ):
        raise ValueError(f"Commit tracked changes first: {folder}")
    return subprocess.check_output(
        ["git", "-C", str(folder), "rev-parse", "HEAD"], text=True
    ).strip()


def stage(root: Path, run: Path, mode: str) -> dict[str, Any]:
    start = time.monotonic()

    def remaining() -> int:
        # Reserve time for process teardown.
        seconds = math.floor(585 - (time.monotonic() - start))
        if seconds <= 0:
            raise TimeoutError("No time left")
        return min(seconds, 120)

    if run.exists():
        raise RuntimeError(f"Unsealed run at {run}. Follow recovery instructions before resuming.")
    run.mkdir(parents=True, exist_ok=False, mode=0o700)
    files = snapshot(root)
    rows: list[dict[str, Any]] = []
    baseline = validate(files, remaining())
    if baseline["code"] != 1:
        raise RuntimeError("Expected a reproducible public failure")
    evidence = {} if mode == "direct" else dict(diagnosis(files), failure=baseline["output"])
    state: dict[str, Any] = dict(attempts=rows)
    try:
        for i in range(1, 4 if mode == "retry" else 2):
            answer = propose("claude", files, evidence, i, remaining(), None)
            if not answer.strip() or len(answer.encode()) > 128000:
                raise ValueError("Invalid proposal")
            submitted = run / str(i) / "starter"
            submitted.mkdir(parents=True)
            (submitted / "pipeline.py").write_text(answer)
            row = dict(attempt=i, sha256=digest(answer), public_pass=False)
            rows.append(row)
            check = validate({**files, "starter/pipeline.py": answer}, remaining())
            if time.monotonic() - start > 600:
                raise TimeoutError("Overall limit exceeded")
            row.update(public_pass=check["passed"], public_code=check["code"])
            if check["passed"]:
                break
            evidence.update(failure=check["output"], failed_candidate=answer)
    except (subprocess.TimeoutExpired, TimeoutError):
        state["timeout"] = True
    state["seconds"] = round(time.monotonic() - start, 3)
    (run / "sealed.json").write_text(json.dumps(state, indent=2))
    return state


def credited(row: dict[str, Any]) -> bool:
    return bool(row["public_pass"] and row["independent_pass"])


def main() -> None:
    isolation = import_module("pipelinebench.isolation")
    isolated, pack_digest = isolation.isolated, isolation.pack_digest
    load_task = import_module("pipelinebench.tasks").load_task

    p = argparse.ArgumentParser()
    p.add_argument("phase", choices=["preflight", "propose", "score"])
    p.add_argument("--bench", type=Path, default=Path("../pipelinebench"))
    p.add_argument("--pack", type=Path, required=True)
    p.add_argument("--included-only-confirmed", action="store_true")
    args = p.parse_args()
    if IMAGE != "pipelinebench:0.3":
        p.error("Unset ADE_IMAGE before evaluation")
    root = Path(".ade/matched")
    tasks = args.bench.resolve() / "benchmark/tasks"
    index = {}
    plan = []
    for n, name in enumerate(sorted(RESERVED)):
        if not (args.pack / name / "test_private.py").is_file():
            p.error("Missing independent fixture")
        load_task(name, tasks)
        index[name] = digest(json.dumps(snapshot(tasks / name), sort_keys=True))
        for mode in MODES[n % 3 :] + MODES[: n % 3]:
            plan.append((name, mode))
    metadata = dict(
        bench=version(args.bench),
        agent=version(Path(".")),
        pack=pack_digest(args.pack),
        image=subprocess.check_output(
            ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"], text=True
        ).strip(),
        cli=subprocess.check_output(["claude", "--version"], text=True).strip(),
        inputs=index,
    )
    if args.phase == "preflight":
        print(f"{len(index)} tasks / {len(plan)} arms. No model calls.")
        return
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    frozen = root / "protocol.json"
    if not frozen.exists():
        if args.phase != "propose" or not args.included_only_confirmed:
            p.error("No frozen experiment")
        frozen.write_text(json.dumps(metadata, indent=2))
    if json.loads(frozen.read_text()) != metadata:
        p.error("Protocol changed")
    if args.phase == "propose":
        if not args.included_only_confirmed:
            p.error("Verify included capacity and disabled overages first")
        for name, mode in plan:
            dest = root / name / mode
            if not (dest / "sealed.json").exists():
                stage(tasks / name, dest, mode)
        return
    # Check the entire submission set before revealing any independent outcomes.
    rows = []
    for name, mode in plan:
        dest = root / name / mode
        state = json.loads((dest / "sealed.json").read_text())
        for row in state["attempts"]:
            path = dest / str(row["attempt"]) / "starter/pipeline.py"
            if digest(path.read_text()) != row["sha256"]:
                raise ValueError("Submission changed")
        rows.append(dict(task=name, mode=mode, **state))
    for rec in rows:
        task = load_task(rec["task"], tasks)
        for row in rec["attempts"]:
            sub = root / rec["task"] / rec["mode"] / str(row["attempt"])
            result = isolated(task, sub, args.pack)
            row.update(independent_pass=result.passed, evaluation_seconds=result.duration_seconds)
        rec["first_pass"] = bool(rec["attempts"] and credited(rec["attempts"][0]))
        rec["eventual_pass"] = any(credited(row) for row in rec["attempts"])
    (root / "results.json").write_text(json.dumps(dict(protocol=metadata, trials=rows), indent=2))


if __name__ == "__main__":
    main()
