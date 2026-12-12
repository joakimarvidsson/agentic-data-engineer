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

Keep the twelve [reserved tasks](../src/ade/engine.py) outside development. Freeze the agent, generate proposals from public files under matched provider budgets, then evaluate submissions separately on the independent pack. Compare paired first and eventual pass rates with failures retained. No live or independent matched result is claimed in this preview.
