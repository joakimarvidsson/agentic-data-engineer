import argparse
import json
import re
import subprocess
from pathlib import Path

from .engine import IMAGE, MODES, PROVIDERS, RESERVED, Json, diagnosis, repair, snapshot, validate


def main() -> None:
    parser = argparse.ArgumentParser(prog="ade")
    parser.add_argument("--runs", type=Path, default=Path(".ade"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor")
    sub.add_parser("report").add_argument("--run", required=True)
    for name in ("diagnose", "repair", "validate", "benchmark"):
        p = sub.add_parser(name)
        if name == "benchmark":
            p.add_argument("--suite", choices=["pipelinebench"], required=True)
            p.add_argument("--tasks", type=Path, default=Path("../pipelinebench/benchmark/tasks"))
            p.add_argument("--task", action="append", default=[])
        else:
            p.add_argument("--workspace", required=True, type=Path)
        p.add_argument("--timeout", type=int, choices=range(1, 121), default=60, metavar="SECONDS")
        if name in ("repair", "benchmark"):
            p.add_argument("--provider", choices=PROVIDERS, default="rules")
            p.add_argument("--mode", choices=MODES, default="retry")
            p.add_argument("--max-attempts", type=int, choices=[1, 2, 3], default=3)
            p.add_argument("--replay", type=Path)
    args = parser.parse_args()
    result: Json = {}
    failed = False
    try:
        if args.command == "doctor":
            image = subprocess.check_output(
                ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"], text=True, timeout=10
            ).strip()
            result = dict(image=IMAGE, digest=image)
        elif args.command == "report":
            if not re.fullmatch("[0-9a-f]{32}", args.run):
                raise ValueError("Invalid run ID")
            result = json.loads((args.runs / args.run / "trace.json").read_text())
        elif args.command == "diagnose":
            result = diagnosis(snapshot(args.workspace))
        elif args.command == "validate":
            result = validate(snapshot(args.workspace), args.timeout)
            failed = not result["passed"]
        else:

            def run(root: Path) -> Json:
                return repair(
                    root,
                    args.runs,
                    args.provider,
                    args.mode,
                    args.max_attempts,
                    args.timeout,
                    args.replay,
                )

            if args.command == "repair":
                result = run(args.workspace)
                failed = result["status"] == "unresolved"
            else:
                tasks = args.task or ["atomic_snapshot"]
                if any(not re.fullmatch("[a-z0-9_]+", i) or i in RESERVED for i in tasks):
                    raise ValueError("Only development tasks are allowed")
                result = {task: run(args.tasks / task) for task in tasks}
                failed = any(item["status"] == "unresolved" for item in result.values())
        print(json.dumps(result, indent=2))
        if failed:
            parser.exit(1)
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"Cannot continue: {exc}\n")
