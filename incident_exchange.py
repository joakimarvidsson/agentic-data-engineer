"""Two-file incident exchange. Authors never receive the scoring directory."""

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
from importlib import import_module
from pathlib import Path
from tempfile import NamedTemporaryFile
from types import ModuleType
from typing import Any

from ade.engine import MODES

Record = dict[str, Any]
FILES = ["pipeline.py", "policy.py"]


def fingerprint(value: Any) -> str:
    content = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(content.encode()).hexdigest()


def write_once(path: Path, content: Any) -> None:
    """Use a complete record or nothing. Never replace a prior observation."""
    if path.is_symlink():
        raise ValueError("Linked record")
    if path.exists():
        if fingerprint(json.loads(path.read_text())) != fingerprint(content):
            raise ValueError(f"Frozen record changed: {path.name}")
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", dir=path.parent) as temp:
        json.dump(content, temp, indent=2, allow_nan=False)
        temp.write("\n")
        temp.flush()
        os.link(temp.name, path)


def request(task: Path, mode: str, bench: ModuleType) -> Record:
    manifest = json.loads((task / "manifest.json").read_text())
    if manifest["editable"] != FILES:
        raise ValueError("Expected exactly two editable sources")
    source = bench.read_source(task, task / "starter")
    examples = json.loads((task / "public.json").read_text())
    data: Record = dict(
        manifest=manifest,
        problem=(task / "problem.md").read_text(),
        starter=source,
        examples=examples,
    )
    if mode != "direct":
        data["diagnosis"] = dict(
            input_fields=sorted({key for case in examples for key in case["input"]}),
            cross_file_calls=sorted(
                set(re.findall(r"policy\.([a-zA-Z_]\w*)\(", source["pipeline.py"]))
            ),
            audit="Check both policy decisions and how the caller composes them. "
            "Trace boundary inputs and repeated events against the public contract.",
        )
    return data


def protocol(
    bench: ModuleType, pack: Path, image_id: str
) -> tuple[Record, dict[tuple[str, str], Record]]:
    tasks = sorted(t.parent for t in bench.ROOT.glob("*/manifest.json"))
    if len(tasks) != 12:
        raise ValueError("Expected the complete 12-incident panel")
    cases = {}
    requests = {}
    for task in tasks:
        if task.is_symlink() or not re.fullmatch("[a-z0-9_]+", task.name):
            raise ValueError("Invalid task root")
        sets = {
            name: json.loads(file.read_text())
            for name, file in [
                ("visible", task / "public.json"),
                ("extended", task / "evaluation.json"),
                ("independent", pack / (task.name + ".json")),
            ]
        }
        if not all(isinstance(group, list) and group for group in sets.values()):
            raise ValueError("Empty case group")
        cases[task.name] = fingerprint(sets)
        for mode in MODES:
            requests[mode, task.name] = request(task, mode, bench)
    frozen = dict(
        image=image_id,
        cases=cases,
        scorer=hashlib.sha256(Path(str(bench.__file__)).read_bytes()).hexdigest(),
        adapter=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        requests={f"{m}/{n}": fingerprint(req) for (m, n), req in requests.items()},
    )
    return frozen, requests


def prepare(root: Path, bench: ModuleType, pack: Path, image_id: str) -> None:
    frozen, requests = protocol(bench, pack, image_id)
    if root.exists() and not (root / "protocol.json").is_file() and any(root.iterdir()):
        raise ValueError("Use a new exchange directory")
    write_once(root / "protocol.json", frozen)
    for (mode, name), data in requests.items():
        author = root / mode / name
        if (root / mode).is_symlink() or author.is_symlink():
            raise ValueError("Linked author folder")
        write_once(author / "request.json", data)


def checked_score(
    path: Path,
    bench: ModuleType,
    task: Path,
    folder: Path,
    pack: Path | None,
    code: str,
    cases: str,
    version: str,
    protocol_id: str,
) -> Record:
    """Reject stale or edited evaluator output before counting an attempt."""
    if path.is_symlink():
        raise ValueError("Linked score")
    stages = {"visible"} if pack is None else {"visible", "extended", "independent"}
    if path.exists():
        cached = json.loads(path.read_text())
        result: Record = cached["result"]
        if cached["digest"] != fingerprint([protocol_id, path.name, result]):
            raise ValueError("Score digest changed")
    else:
        result = (
            bench.score(task, folder, visible_only=True)
            if pack is None
            else bench.score(task, folder, pack=pack)
        )
    checks = result["checks"]
    seconds = result["seconds"]
    peak = result["peak_kib"]
    if (
        result["source_hash"] != code
        or result["task"] != task.name
        or result["version"] != version
        or result["cases_hash"] != cases
        or set(checks) != stages
        or any(type(v) is not bool for v in checks.values())
        or result["passed"] is not all(checks.values())
        or type(seconds) not in (int, float)
        or not math.isfinite(seconds)
        or seconds < 0
        or (peak is not None and (type(peak) is not int or peak < 0))
    ):
        raise ValueError("Inconsistent evaluator record")
    write_once(path, dict(result=result, digest=fingerprint([protocol_id, path.name, result])))
    return result


def collect(root: Path, bench: ModuleType, pack: Path, image_id: str) -> bool:
    frozen, requests = protocol(bench, pack, image_id)
    if fingerprint(json.loads((root / "protocol.json").read_text())) != fingerprint(frozen):
        raise ValueError("Protocol changed. Start a separate study.")
    records = root / "records"
    if records.is_symlink():
        raise ValueError("Linked records")
    rows = []
    pending = []
    for (mode, name), data in requests.items():
        author = root / mode / name
        if (
            (root / mode).is_symlink()
            or author.is_symlink()
            or (author / "request.json").is_symlink()
        ):
            raise ValueError("Linked author input")
        if fingerprint(json.loads((author / "request.json").read_text())) != fingerprint(data):
            raise ValueError("Request modified")
        attempts: list[Record] = []
        row: Record = dict(task=name, mode=mode, attempts=attempts)
        task = bench.ROOT / name
        limit = 3 if mode == "retry" else 1
        for i in range(1, limit + 1):
            folder = author / str(i)
            if folder.is_symlink():
                raise ValueError("Linked submission")
            if not folder.exists():
                pending.append(f"{mode}/{name}/{i}")
                break
            if i > 1 and not (author / f"feedback-{i - 1}.json").is_file():
                raise ValueError("Unrequested revision")
            code = fingerprint(bench.read_source(task, folder))
            public = records / f"{mode}-{name}-{i}-visible.json"
            visible = checked_score(
                public,
                bench,
                task,
                folder,
                None,
                code,
                fingerprint({"visible": data["examples"]}),
                data["manifest"]["version"],
                fingerprint(frozen),
            )
            attempts.append(
                dict(
                    number=i,
                    source_hash=code,
                    visible=visible["passed"],
                    public_seconds=visible["seconds"],
                )
            )
            if visible["passed"] or i == limit:
                break
            if (author / str(i + 1)).exists() and not (author / f"feedback-{i}.json").is_file():
                raise ValueError("Revision supplied before public feedback")
            write_once(
                author / f"feedback-{i}.json",
                dict(
                    attempt=i,
                    public_pass=False,
                    next_directory=str(i + 1),
                    message="At least one visible example failed. Recheck examples in request.json.",
                ),
            )
        rows.append(row)
    if pending:
        print("Awaiting proposals:", ", ".join(pending))
        return False
    write_once(root / "sealed.json", dict(protocol=fingerprint(frozen), rows=rows))
    # Reload the seal so adding evaluation fields cannot mutate the public record.
    sealed = json.loads((root / "sealed.json").read_text())
    for row in sealed["rows"]:
        mode, name = row["mode"], row["task"]
        for trial in row["attempts"]:
            i = trial["number"]
            folder = root / mode / name / str(i)
            full = records / f"{mode}-{name}-{i}-full.json"
            evaluation = checked_score(
                full,
                bench,
                bench.ROOT / name,
                folder,
                pack,
                trial["source_hash"],
                frozen["cases"][name],
                requests[mode, name]["manifest"]["version"],
                fingerprint(frozen),
            )
            trial.update(
                checks=evaluation["checks"],
                seconds=evaluation["seconds"],
                peak_kib=evaluation["peak_kib"],
                passed=trial["visible"] and evaluation["passed"],
            )
        row.update(
            first_pass=row["attempts"][0]["passed"],
            eventual_pass=any(a["passed"] for a in row["attempts"]),
        )
    write_once(root / "results.json", sealed)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["prepare", "collect"])
    parser.add_argument("root", type=Path)
    parser.add_argument("--pack", type=Path, required=True)
    args = parser.parse_args()
    if args.root.is_symlink():
        parser.error("Use an unlinked exchange directory")
    module = import_module("pipelinebench.incidents")
    image = subprocess.check_output(
        ["docker", "image", "inspect", module.IMAGE, "--format", "{{.Id}}"], text=True, timeout=15
    ).strip()
    if args.phase == "prepare":
        prepare(args.root, module, args.pack, image)
        print("36 requests prepared. No proposals generated.")
    elif not collect(args.root, module, args.pack, image):
        raise SystemExit(3)
    else:
        print("Scored all 36 arms. Review results.json before publication.")
