# Agentic Data Engineer

[![Checks](https://github.com/joakimarvidsson/agentic-data-engineer/actions/workflows/checks.yml/badge.svg)](https://github.com/joakimarvidsson/agentic-data-engineer/actions/workflows/checks.yml)

**Can a repair preserve the rows a filter accidentally dropped?** This Python CLI takes a public failure example, diagnoses a candidate cause and tests a replacement in a disposable container. It leaves a patch for a human reviewer. The original workspace stays unchanged.

[Two-file results](https://joakimarvidsson.github.io/pipelinebench/incidents/) · [Earlier single-file study](reports/handoff.md) · [Matched offline demonstration](reports/comparison.md) · [18 trial records](reports/demo.json) · [Six synthetic examples](examples) · [PipelineBench](https://github.com/joakimarvidsson/pipelinebench)

## Try a repair

Use Linux or macOS, Python 3.12–3.14, uv and Docker. Once dependencies and the image are cached the demonstrations work offline. The included image contains Python and pytest. A full PipelineBench image includes additional dependencies for its data tasks.

```sh
git clone https://github.com/joakimarvidsson/agentic-data-engineer
cd agentic-data-engineer
uv sync --locked
docker build -t ade-public:local .
export ADE_IMAGE=ade-public:local
uv run ade doctor
uv run ade diagnose --workspace examples/nulls
uv run ade repair --workspace examples/nulls --max-attempts 3
```

The initial filter discards zero along with null. The rules provider suggests the following change. The CLI returns a run ID, captured failure and validation result.

```diff
-    return [value for value in rows if value]
+    return [value for value in rows if value is not None]
```

Inspect `.ade/RUN_ID/review.patch` and the replacement `pipeline.py` after a pass. Substitute the printed ID in `uv run ade report --run RUN_ID`. Every run saves a local trace, including unsuccessful attempts. Test logs can contain sensitive data. Keep the ignored run directory local.

```sh
uv run ade repair --workspace examples/order --provider replay --replay examples/order/recording.json
uv run python measure.py
uv run pytest
```

The replay consumes a hand-authored replacement tied to the starter digest. The measurement command writes a fresh `reports/demo.json`. To see the unrepaired baseline, `uv run ade validate --workspace examples/nulls` should exit 1.

## How the repair works

```mermaid
flowchart LR
    A[Snapshot permitted files] --> B[Run public checks]
    B --> C[Identify suspect expressions and input shape]
    C --> D[Request one replacement]
    D --> E[Validate in a fresh container]
    E -->|Failure with retries left| D
    E -->|Passed| F[Local diff and trace]
    E -->|Budget exhausted| G[Unresolved trace]
```

The workspace contract consists of `problem.md`, `starter/pipeline.py`, `tests/` and `seed_data/`. Only small UTF-8 text workspaces up to 64 files and 128,000 bytes are supported. Symlinks and hard-linked inputs are rejected. The agent sees public checks, input shapes and the entry point. It never receives private evaluation files. A proposal can replace only the starter source in memory.

| Provider | Behaviour |
|---|---|
| rules | Default. Matches a short list of expressions and applies deterministic substitutions. Unrecognized failures remain unresolved. |
| replay | Reuses one scripted output after verifying its source digest. |
| claude | Optional local Claude Code CLI, explicitly selected with `--provider claude`. Sends the permitted text to the configured service with tools disabled. Requires authorized access and may consume quota. Exclude confidential inputs. |

Choose `--mode direct` for one proposal, `--mode diagnostic` to include evidence or `--mode retry` to return failures to the provider. The latter permits up to three proposals. Each provider call and validation has a 60-second default timeout, adjustable to 1–120 seconds with `--timeout`. Deterministic rules consume no model calls.

### Two-file incident exchange

[Prepare and collect incident repairs](reports/incident-exchange.md) with frozen task manifests, public-only retries and independent scoring after every proposal is sealed. This maintainer workflow uses the separate PipelineBench incident evaluator. It requires no provider calls for preparation.

### Public PipelineBench integration

With the [PipelineBench](https://github.com/joakimarvidsson/pipelinebench) repository beside this checkout and its `pipelinebench:0.3` image built, run:

```sh
unset ADE_IMAGE
uv run ade benchmark --suite pipelinebench --task atomic_snapshot
```

This development task exposes the risk of publishing an incomplete partition set. Add another `--task` to request another small text task. The benchmark command excludes twelve reserved task IDs. Its output is for public debugging only. Run independent evaluation separately with the frozen benchmark harness.

## Review boundaries

Validation drops Linux capabilities and uses a non-root user, a read-only filesystem, disabled networking, one CPU, a 1 GiB limit, 64 processes and two 64 MiB scratch mounts. Only the disposable copy is mounted. Missing Docker fails closed. Public tests and submitted code share that container, so passing can still reflect overfitting or tampering. Use trusted public fixtures, review code, and check separate cases before accepting a repair.

Exit 0 indicates successful command execution or a reviewable patch. Exit 1 means failing checks or an unresolved repair. Exit 2 indicates invalid arguments or a setup failure. No deployment, merge, remote write or automated pull request is performed.

MIT · The optional Claude CLI provider has not been verified end to end. The independent study used native Codex sessions through the offline exchange.
