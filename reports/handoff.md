# Did structured diagnosis improve the repairs?

**No difference was measurable on these twelve tasks.** All three workflows passed every public and independent check on the first proposal. The retry workflow never had to retry. These data cannot tell us whether feedback improves a failed repair.

[36 scored submissions](handoff.json) · [Exchange runner](../handoff.py) · [Earlier CLI comparison](https://github.com/joakimarvidsson/pipelinebench/blob/main/docs/pilot.md)

| Information supplied | First pass | Eventual pass | Retries used |
| --- | ---: | ---: | ---: |
| Public files | 12/12 | 12/12 | 0 |
| Files, diagnosis and failure output | 12/12 | 12/12 | 0 |
| Same evidence with up to two public retries | 12/12 | 12/12 | 0 |

## How the comparison ran

On 13 December 2026 Brisbane time, three fresh native Codex sessions each received a separate directory of twelve requests. The time allowance was ten minutes per session. Each session read only its own request files by instruction and wrote one replacement per task. Requests included the public problem, starter, sample inputs and tests. Diagnostic arms also received schema and public failure information. The host ran the checks in disposable offline containers. Each session was asked to preserve the CLI, avoid executing candidates, avoid network access and report only a count.

All proposals were collected before independent scoring. No agent was given fixture contents or independent scores. The evaluator sealed SHA-256 hashes, verified the candidates against the seal, then ran PipelineBench with pack format 1. Both public and independent checks had to pass. The score file contains the pack digest, task identifiers, proposal hashes and validation times. Of 36 submissions, 19 distinct source hashes were observed. Timing excludes generation.

## Limits

This is a session-based comparison using an external proposal handoff. It does not validate the optional Claude CLI adapter or its billing behaviour. Model build, token usage and incremental cost were not recorded. Within each arm, tasks shared one session and results may be correlated. Separation of authors was by instruction, while the execution environment constrained the candidate code. The tasks were withheld from workflow development but overlap the earlier PipelineBench pilot. Do not treat the two studies as independent samples. The hidden checks are unavailable for public replay.

## Repeat the protocol

Use the engine at f5805a6 or the v0.1.0 release and [PipelineBench v0.3.1](https://github.com/joakimarvidsson/pipelinebench/releases/tag/v0.3.1) in sibling checkouts. Build the full PipelineBench Docker image and sync its locked environment first.

```sh
export PYTHONPATH="$PWD/src"
../pipelinebench/.venv/bin/python handoff.py prepare .ade/exchange
# Give a different author each mode's request files.
# Receive <mode>/<task>/1/starter/pipeline.py for each request.
../pipelinebench/.venv/bin/python handoff.py collect .ade/exchange --pack /path/to/independent-pack
```

For a failed public check in the retry arm, send that author only the feedback file for that task. Save the revision under the next numbered directory and repeat collection. Use a fresh output and exchange for separate experiments. Never commit raw sessions, private fixtures or failed output containing private data. Use the [offline demonstration](comparison.md) for a fully public replay.
