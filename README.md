# metaharness

[![CI](https://github.com/SuperagenticAI/metaharness/actions/workflows/ci.yml/badge.svg)](https://github.com/SuperagenticAI/metaharness/actions/workflows/ci.yml)
[![Docs](https://github.com/SuperagenticAI/metaharness/actions/workflows/pages.yml/badge.svg)](https://github.com/SuperagenticAI/metaharness/actions/workflows/pages.yml)
[![Documentation](https://img.shields.io/badge/docs-GitHub%20Pages-111111?logo=github&logoColor=white)](https://superagenticai.github.io/metaharness/)
[![PyPI](https://img.shields.io/pypi/v/superagentic-metaharness)](https://pypi.org/project/superagentic-metaharness/)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://github.com/SuperagenticAI/metaharness/blob/main/pyproject.toml)
[![License](https://img.shields.io/github/license/SuperagenticAI/metaharness)](https://github.com/SuperagenticAI/metaharness/blob/main/LICENSE)
[![Status](https://img.shields.io/badge/status-alpha-F59E0B)](https://github.com/SuperagenticAI/metaharness)
[![Paper](https://img.shields.io/badge/paper-Meta%20Harness-B31B1B)](https://arxiv.org/pdf/2603.28052)

`metaharness` is an open source Python library for optimizing executable harnesses around agentic coding systems.
It is inspired by the [Meta Harness paper](https://arxiv.org/pdf/2603.28052) and is an unofficial open source implementation of the core ideas in that work.
The current benchmark evidence in this repository is centered on the Codex CLI path, including hosted Codex and Codex over local Ollama models.
Codex is the primary and validated backend in this repository today.
Gemini CLI and Omnigent are additional experimental integrations.

It is built for teams who want to improve the code and files around an agent workflow, not just the prompt.
That includes instruction files, setup flows, validation scripts, test scripts, routing logic, and other executable support code.

## Why `metaharness`

Many agent failures come from the harness around the model:

- weak repository instructions
- missing setup steps
- broken validation logic
- incomplete test flows
- poor iteration memory
- acceptance checks that do not match the real task

`metaharness` turns those artifacts into a repeatable optimization target with stored evidence for every proposal.
It also captures a compact environment snapshot before each proposal so agents do not waste early turns on basic workspace discovery.
Projects can also declare an allowed write scope so off-target edits are rejected automatically.

## How It Works

`metaharness` runs an outer optimization loop around a harness:

1. start from a baseline workspace
2. ask a coding agent to improve it
3. validate and evaluate the result
4. keep the best candidate
5. store all artifacts on disk

The result is a practical, inspectable workflow for improving real harnesses instead of ad hoc prompt tinkering.

## Who It Is For

- developers building agentic coding systems who want to optimize harness code, workflow scripts, retrieval wrappers, routing, and evaluation flows
- practitioners using coding-agent tools who want to improve `AGENTS.md`, `GEMINI.md`, bootstrap scripts, validation scripts, and acceptance tests

## Quickstart

Install the published CLI from PyPI:

```bash
uv tool install superagentic-metaharness
```

Check the command:

```bash
metaharness --help
```

If you want to run the built-in examples in this repository, use a source checkout:

```bash
uv sync
```

Run the fake backend on a real benchmark:

```bash
uv run metaharness run \
  examples/python_fixture_benchmark \
  --backend fake \
  --budget 1 \
  --run-name quickstart
```

Inspect the run:

```bash
uv run metaharness inspect \
  examples/python_fixture_benchmark/runs/quickstart
```

Export the candidate ledger:

```bash
uv run metaharness ledger \
  examples/python_fixture_benchmark/runs/quickstart \
  --tsv
```

Run a saved experiment matrix:

```bash
uv run metaharness experiment \
  --config examples/experiment_configs/fake-benchmarks.json
```

## Core Capabilities

- a minimal optimization engine
- a filesystem-backed run store
- automatic environment bootstrap snapshots for each proposal
- optional write-scope enforcement through `allowed_write_paths`
- a provider-neutral proposer backend interface
- a real `CodexExecBackend`
- an experimental `GeminiCliBackend`
- an experimental `OmnigentCliBackend` for `omni run` agent proposals
- a deterministic `FakeBackend`
- extension backends via `backend_plugins` (`module:callable` factories)
- a coding-tool integration for instruction files and script-based harnesses
- explicit per-candidate outcomes: `keep`, `discard`, `crash`, `timeout`, `no-change`, `scope-violation`, `class-violation`, `leakage-violation`, and `regression-violation`
- optional leakage gate and single-class write-scope constraints for Agent Skills and prompt files
- transfer metrics (fixed, broken, and net tasks against the baseline on search and held-out splits) and an opt-in regression-aware admission gate
- reporting commands for `inspect`, `ledger`, `summarize`, and `compare`
- trace evidence injection with `--trace-evidence` for HALO/RLM analysis reports
- AHE-style change manifests and attribution reports for evidence-backed candidate edits
- experiment-matrix execution with JSON and TSV outputs
- benchmark targets and experiment records

## Current Status

The repository currently includes:

- two real coding-tool benchmark targets
- a smaller deterministic ticket-router example
- an Omnigent-agent benchmark target for optimizing declarative agent configs, instructions, skills, and policy shape
- an Omnigent-shaped routing benchmark that treats a JSON harness+model table as middleware
- a thin embed path so other agent runtimes can call `optimize_harness` as a library
- hosted Codex runs on the real benchmarks
- local Codex over Ollama runs with `gpt-oss:20b` and `gpt-oss:120b`
- a docs site published from GitHub Actions

Current documented experiments in this repository show:

- hosted Codex solves both real benchmarks in one proposal iteration
- local `gpt-oss:120b` solves `python_fixture_benchmark`
- local `gpt-oss:20b` is useful for smoke checks but timed out on the current real benchmark runs

Detailed experiment records:

- [Benchmark overview](BENCHMARKS.md)
- [Recorded benchmark results](BENCHMARK_RESULTS.md)
- [Experiment notes](docs/experiments.md)

## Provider Status

- Codex is the main validated harness path in this repository today
- hosted Codex is the strongest current path for real runs
- local Codex over Ollama works and has been exercised with `gpt-oss:20b` and `gpt-oss:120b`
- Gemini is implemented as an experimental backend and is not part of the main validated release path
- Omnigent is implemented as an experimental backend for running `omni run` as a metaharness proposer

All real provider results currently documented in this repository were produced through the Codex CLI path.
That includes both hosted Codex runs and local Ollama runs driven through Codex with `gpt-oss` models.
Other coding-agent evaluations in the wider ecosystem often emphasize Claude Code and Opus, but this repository's current benchmark evidence is Codex-first.

The Omnigent integration has also been smoke-tested against the real Omnigent CLI from source.
In that run, Omnigent improved the built-in Omnigent-agent benchmark from the baseline candidate to `c0001`, reached objective `0.875`, and stayed inside the allowed write scope.

## Documentation

- [Project documentation](https://superagenticai.github.io/metaharness/)
- [Getting started](https://superagenticai.github.io/metaharness/getting-started/)
- [Architecture](https://superagenticai.github.io/metaharness/architecture/)
- [Embed in a host runtime](https://superagenticai.github.io/metaharness/embed/)
- [Providers](https://superagenticai.github.io/metaharness/providers/)
- [Extensions](https://superagenticai.github.io/metaharness/extensions/)
- [Benchmarks](https://superagenticai.github.io/metaharness/benchmarks/)
- [Official comparison](https://superagenticai.github.io/metaharness/official-comparison/)
- [Alignment](https://superagenticai.github.io/metaharness/alignment/)
- [CLI reference](https://superagenticai.github.io/metaharness/cli-reference/)
- [Experiments](https://superagenticai.github.io/metaharness/experiments/)

## Installation

Published package:

- PyPI distribution: `superagentic-metaharness`
- CLI command: `metaharness`
- import package: `metaharness`

Install the CLI with `uv`:

```bash
uv tool install superagentic-metaharness
```

Upgrade it later:

```bash
uv tool upgrade superagentic-metaharness
```

Install it into a Python project dependency set:

```bash
uv add superagentic-metaharness
```

Install with `pip`:

```bash
pip install superagentic-metaharness
```

Source checkout setup:

```bash
uv sync
```

If you want the docs toolchain too:

```bash
uv sync --group dev
```

Check the CLI:

```bash
uv run metaharness --help
```

Editable install with `pip` also works:

```bash
pip install -e .
```

## Hosted Codex

Requirements:

- `codex` CLI installed
- authenticated Codex session or API key
- outbound network access

Run a real benchmark with hosted Codex:

```bash
uv run metaharness run \
  examples/python_fixture_benchmark \
  --backend codex \
  --hosted \
  --budget 1 \
  --run-name hosted-codex
```

Important:

- use `--hosted` when a project config defaults to local Ollama
- the library is ready for hosted Codex runs today

## Local Codex Over Ollama

Probe the local setup:

```bash
uv run metaharness smoke codex \
  examples/python_fixture_benchmark \
  --probe-only \
  --oss \
  --local-provider ollama \
  --model gpt-oss:20b
```

Run with `gpt-oss:20b`:

```bash
uv run metaharness run \
  examples/python_fixture_benchmark \
  --backend codex \
  --oss \
  --local-provider ollama \
  --model gpt-oss:20b \
  --proposal-timeout 240 \
  --budget 1 \
  --run-name ollama-20b
```

Run with `gpt-oss:120b`:

```bash
uv run metaharness run \
  examples/python_fixture_benchmark \
  --backend codex \
  --oss \
  --local-provider ollama \
  --model gpt-oss:120b \
  --proposal-timeout 420 \
  --budget 1 \
  --run-name ollama-120b
```

## Benchmarks And Examples

Real benchmarks:

- [examples/python_fixture_benchmark](examples/python_fixture_benchmark)
- [examples/python_cli_benchmark](examples/python_cli_benchmark)

Omnigent-shaped routing (coding-tool project, JSON routing table as the candidate surface):

- [examples/omnigent_routing_benchmark](examples/omnigent_routing_benchmark)

Omnigent agent config target:

- [examples/omnigent_agent_benchmark](examples/omnigent_agent_benchmark)

Smaller deterministic example:

- [examples/ticket_router](examples/ticket_router)

Host embed (call `optimize_harness` from Omnigent, HarnessRouter/UHP, or AgentSky-style runtimes):

- [docs/embed.md](docs/embed.md)
- [examples/embed_runtime](examples/embed_runtime)

Run the ticket router example:

```bash
uv run python examples/ticket_router/run.py --backend fake --budget 1
```

## Scaffold Your Own Project

Create a coding-tool project:

```bash
uv run metaharness scaffold coding-tool ./my-coding-tool-optimizer
```

Available profiles:

- `standard`
- `local-oss-smoke`
- `local-oss-medium`
- `skills`

Run the scaffold with the fake backend:

```bash
uv run metaharness run ./my-coding-tool-optimizer --backend fake --budget 1
```

## Backend Extensions

You can register custom closed-source or internal harness adapters without editing `metaharness` core code.

Add a plugin in `metaharness.json`:

```json
{
  "backend_plugins": {
    "cursor": {
      "factory": "my_harness_plugins.cursor:create_backend",
      "options": {
        "model": "cursor-pro"
      }
    }
  }
}
```

Then run it like any other backend:

```bash
uv run metaharness run ./my-coding-tool-optimizer --backend cursor --budget 1
```

Factory contract:

- reference format: `module:callable`
- callable receives `project` and `options`
- callable returns an object with `name`, `prepare`, `invoke`, and `collect`

Create an official-style domain onboarding pack:

```bash
uv run metaharness onboard ./my-domain-onboarding
```

This writes:

- `ONBOARDING.md` with a question-driven domain setup flow
- `domain_spec.md` with a structured template for search and evaluation design

## CLI Overview

Create a scaffold:

```bash
uv run metaharness scaffold coding-tool ./my-project
```

Run a project:

```bash
uv run metaharness run ./my-project --backend fake --budget 1
```

Probe Codex:

```bash
uv run metaharness smoke codex ./my-project --probe-only
```

Inspect a run:

```bash
uv run metaharness inspect ./my-project/runs/example
```

Compare runs:

```bash
uv run metaharness compare \
  ./examples/python_fixture_benchmark/runs/hosted-codex-20260401 \
  ./examples/python_fixture_benchmark/runs/ollama-20b-20260401 \
  ./examples/python_fixture_benchmark/runs/ollama-120b-20260401
```

Run an experiment matrix:

```bash
uv run metaharness experiment --config examples/experiment_configs/fake-benchmarks.json
```

## Benefits Of The Filesystem Approach

Every run stores:

- prompts
- candidate workspaces
- validation results
- evaluation results
- proposal metadata
- workspace diffs
- per-candidate manifests

That makes the optimization history reviewable, debuggable, and reusable.

## Development

Compile checks:

```bash
uv run python -m compileall -q src tests examples docs
```

Unit tests:

```bash
uv run python -m unittest discover -s tests -v
```

Docs build:

```bash
uv run mkdocs build --strict
```

Fake benchmark smoke runs:

```bash
uv run metaharness run examples/python_fixture_benchmark --backend fake --budget 1 --run-name ci-fixture-local
uv run metaharness run examples/python_cli_benchmark --backend fake --budget 1 --run-name ci-cli-local
uv run python examples/ticket_router/run.py --backend fake --budget 1
```


## Related Work

`metaharness` is an unofficial implementation of [Meta-Harness](https://arxiv.org/abs/2603.28052). The canonical research repo is [stanford-iris-lab/meta-harness](https://github.com/stanford-iris-lab/meta-harness), which lists this repository under "Built on Meta-Harness" and keeps an experimental Harbor pilot (`experimental/harbor_meta_harness`). [Harbor](https://github.com/harbor-framework/harbor) is now at `harbor-framework/harbor`, stable `0.28.0` on PyPI as of December 2026.

Harness optimization moved quickly in September to December 2026: [RRSI](https://arxiv.org/abs/2609.24972), [WHALE](https://arxiv.org/abs/2609.00196), [AutoRef](https://arxiv.org/abs/2609.35530), [MetaBench-Harness](https://arxiv.org/abs/2609.33411), [Mixture of Self-Improving Branches](https://arxiv.org/abs/2609.37834), [TTHE](https://arxiv.org/abs/2607.08124), [Ecdysis](https://arxiv.org/abs/2609.11677), [MoMHa](https://arxiv.org/abs/2609.30967), [ActiveSaddler](https://arxiv.org/abs/2610.00906), [CIG](https://arxiv.org/abs/2610.05039), [Harness²](https://arxiv.org/abs/2610.14224), [EnvOpt](https://arxiv.org/abs/2611.07372), [GUARD](https://arxiv.org/abs/2611.23476), [TransHarness](https://arxiv.org/abs/2611.33757) (its headline confidence intervals include zero), and the [Hermit](https://github.com/Infini-AI-Lab/hermit) framework. Earlier work to track: [AHE](https://arxiv.org/abs/2604.25850), [HarnessCompass](https://arxiv.org/abs/2608.01918), and [Wang et al. on harness-evolution evals](https://arxiv.org/abs/2607.12227). Note that "meta-harness" is also used on X for orchestration layers above coding agents; this library is the outer-loop optimizer kind.

See [Official comparison](https://superagenticai.github.io/metaharness/official-comparison/) for the full landscape with dates and caveats, plus [Alignment](https://superagenticai.github.io/metaharness/alignment/) and [Embed](https://superagenticai.github.io/metaharness/embed/).

## License

[Functional Source License, Version 1.1, ALv2 Future License](LICENSE) (`FSL-1.1-ALv2`).

You may read, use, modify and redistribute this software for any purpose other
than a Competing Use, which means offering it (or substantially similar
functionality) to others as a commercial product or service. Internal use,
non-commercial education, non-commercial research, and professional services
delivered to a licensee are all permitted.

Each version becomes available under the [Apache License, Version
2.0](LICENSE-APACHE-2.0) on the second anniversary of its release.

Releases up to and including `0.4.0` were published under Apache 2.0 and remain
available under those terms.
