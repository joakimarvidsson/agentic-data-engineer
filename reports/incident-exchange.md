# Evaluating two-file incident repairs

The [exchange adapter](../incident_exchange.py) coordinates human or model proposals for twelve PipelineBench incidents. It sends no requests to model providers. It keeps the single-file v0.3 [handoff study](handoff.md) separate. Its results refer to a different set of tasks and cannot be pooled with that study.

## First measured exchange

Across 36 fresh sessions, 35 initial repairs passed every stage. A revision corrected the ordering of delayed labels after one visible failure. No additional feedback was given to the other authors. One recovery leaves the average effect of retries uncertain.

[Results by incident](https://joakimarvidsson.github.io/pipelinebench/incidents/) · [Timing and limitations](https://github.com/joakimarvidsson/pipelinebench/blob/39f5958/docs/incident-pilot.md)

## Maintainer setup

Use sibling checkouts of Agentic Data Engineer and [PipelineBench](https://github.com/joakimarvidsson/pipelinebench) with the multi-file incidents module and an independently supplied pack. Each pack file is named after one incident slug with a `.json` suffix. Supply a nonempty array of input/expected pairs following the corresponding public example format. Keep this folder outside both repositories. Use trusted, pinned versions and an isolated local Docker engine. Never place customer data or credentials in examples.

Run the following from the Agentic Data Engineer checkout. Verify that Docker is available and that the PipelineBench environment includes the new evaluator. The image name is retained across suite versions.

```sh
(cd ../pipelinebench && uv sync --locked && docker build -t pipelinebench:0.3 .)
export PYTHONPATH="$PWD/src"
PB="$(cd ../pipelinebench && pwd)/.venv/bin/python"
"$PB" incident_exchange.py prepare .ade/incidents --pack ../incident-private
```

Preparation freezes the image ID, scorer and adapter SHA-256 hashes, full case digests and 36 request digests in a private protocol. The request digest covers the manifest, task version, public problem, examples, starter code and arm-specific evidence. The author receives a **copy of a single request**, never the exchange tree, checkout, protocol, cache or evaluation pack.

## Matched author protocol

Use a fresh session for every task and condition. Allocate the same provider configuration, tool policy, prompt and 600-second overall budget to each. The external session controller must enforce that limit and retain UTC timestamps, actual usage where available, model identity, tool version, timeouts and interruptions privately. The adapter records evaluation times only. It cannot verify external session duration. Exclude any out-of-budget output from the submission and report the incomplete panel separately.

| Condition | Evidence | Proposal limit |
| --- | --- | ---: |
| direct | Problem, starter pair, manifest and visible cases | 1 |
| diagnostic | Same input plus input fields, cross-file call sites and review guidance | 1 |
| retry | Same as diagnostic plus public failure feedback when applicable | 3 |

Ask the author to repair the starter while preserving the stdin/stdout contract. Collect both source files even if only one changed. Import the pair into `.ade/incidents/<condition>/<task>/1/pipeline.py` and `1/policy.py` in that same task directory. Do not copy model logs or caches. Never replace an existing proposal. Restrict review to source files before executing candidates.

```sh
"$PB" incident_exchange.py collect .ade/incidents --pack ../incident-private
```

Exit 3 indicates missing submissions or pending revisions. Only the retry condition receives feedback. A failed visible check writes `feedback-1.json` or `feedback-2.json` alongside the request. Return that feedback and the prior proposal to the same author within its original budget. Save the next full pair under `2/` or `3/` and run collection again. A visible pass ends the arm, even if an independent case later fails.

## Scoring and recovery

The first stage calls the evaluator in visible-only mode. Once every arm is complete, the adapter seals all candidate digests and visible observations. It then scores each proposal against the combined cases in separate, offline containers with host-side answer comparison. No hidden outcome is returned to the author. A proposal receives credit only if both the earlier visible pass and the full evaluation pass agree.

Review the private `results.json`. It records first and eventual success, per-stage checks, source hashes, elapsed evaluation seconds and peak child RSS in KiB where available. A tied first-pass result with no retries cannot establish recovery benefit. Do not publish raw requests or the exchange directory.

A stopped collection can resume from the same command. Complete records are written atomically and bound to the protocol, record name, stage, task, version, source and case digests. A mismatch aborts scoring. These digests detect drift in a maintainer-controlled directory. They are not digital signatures. If a run changes, preserve it, report the interruption and start a fresh directory rather than editing its observations.

## Checks without live authors

`uv run pytest tests/test_incident_exchange.py` exercises a synthetic panel with a mocked scorer, including public-only feedback, sealing, first versus eventual credit, cache reuse and rejection of modified inputs. The ordinary single-file examples remain runnable without the incident pack. No model scores are implied by these controls.
