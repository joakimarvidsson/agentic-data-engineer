# What the offline agent can repair

The [18 recorded trials](demo.json) use the built-in rules provider on six deliberately small Python defects. Each mode gets the same unmodified fixture, one fresh Docker container for the baseline and another for each proposed change.

| Mode | First proposal passed | Eventually passed | Maximum attempts |
|---|---:|---:|---:|
| Direct | 6/6 | 6/6 | 1 |
| Diagnostic | 6/6 | 6/6 | 1 |
| Validation and retry | 6/6 | 6/6 | 3 |

All 18 baselines failed as intended. Cases cover duplicate identifiers, nulls versus zero, strict temporal boundaries, stale revision order, floating-point truncation and inclusive partition bounds. Each includes one recognizable defect. Every case passed on the first substitution. A separate development check on PipelineBench's `atomic_snapshot` also passed the visible example.

The rules provider ignores model prompts. These equal scores confirm that the three orchestration paths preserve the same simple repair. They give no estimate of model quality, retry benefit or generalization. The checked-in records report container check durations only. No inference was requested. Real model cost and token usage are unavailable.

## Reproduction

Follow the [quickstart](../README.md) and run `uv run python measure.py`. The recorded run used Python 3.14.2 on macOS and a local PipelineBench image with ID `sha256:dedbb28a2b009f1c4e7e47dc46bf0f70ac7aed6c0d628a289962951373f39613`. The lightweight image in this repository is enough for the six fixtures. Timings vary with the Docker environment.

## Next evaluation

Keep the twelve [reserved tasks](../src/ade/engine.py) outside development. Freeze the agent, generate proposals from public files under matched provider budgets, then evaluate submissions separately on the independent pack. Compare paired first and eventual pass rates with failures retained. The [native session study](handoff.md) follows this design using an external proposal exchange. The optional Claude runner below is a separate protocol.

### Maintainer protocol for the reserved sample

Use clean, pinned sibling checkouts of this repository and PipelineBench with its locked environment, the correct Docker image and a separately supplied private pack. A dry preflight checks the twelve task names, file hashes, Git versions, fixture coverage, CLI version and image ID. The matched runner imports PipelineBench from that environment. The ordinary demo requires none of the private files.

```sh
unset ADE_IMAGE
export PYTHONPATH="$PWD/src"
../pipelinebench/.venv/bin/python matched.py preflight --pack ../private-pack
```

The opt-in `propose` phase requires `--included-only-confirmed`. Use it only after confirming remaining capacity and that paid overages are disabled in the active Claude account. It sends the public examples to Claude Code. Authentication alone does not verify those conditions. Rotate the order of the three modes across tasks, allow one direct or diagnostic proposal and up to three proposals with failure feedback. Stop starting work at 585 seconds per arm, reserving 15 seconds of the ten-minute cap for teardown. A provider error aborts collection. Preserve partial traces and investigate before resuming. Do not change protocol versions between stages.

Use the same invocation with `score` after collection. All 36 arms must be sealed before submission to PipelineBench. Each saved candidate gets a fresh offline evaluation with independent cases. Keep the raw `.ade/matched/` directory local. Report all 12 paired outcomes per mode, including timeouts. Compare first-attempt and eventual pass rates separately. Missing usage and costs remain unknown. No paid usage or live comparison is needed to reproduce the synthetic table above.

Only an in-budget public pass followed by an independent pass earns credit. An independent rerun cannot rescue a failed or timed-out public attempt.

### Interrupted collection

A provider error leaves an unsealed directory and blocks automatic retries. First inspect its contents. If no model output was produced and the failure was infrastructure-only, archive the entire unsealed arm under a unique name outside `.ade/matched/`, log the reason, recheck capacity and resume the same protocol. Sealed arms are skipped. If an output exists, preserve it and the full experiment. Do not retry selectively. Record the interrupted comparison as incomplete and start a separately identified experiment only after resolving the cause.
