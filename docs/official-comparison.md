# Official Repo Comparison

This page provides a concrete comparison between:

- Official Meta-Harness reference implementation: [`stanford-iris-lab/meta-harness`](https://github.com/stanford-iris-lab/meta-harness)
- This repository: [`SuperagenticAI/metaharness`](https://github.com/SuperagenticAI/metaharness)

Use this as a decision guide for demos, internal alignment, and integration planning.

## Scope And Intent

Official repository (`stanford-iris-lab/meta-harness`):

- Canonical research reference for the paper implementation.
- Designed to replicate paper experiments and bootstrap brand-new domains.
- Emphasizes domain onboarding and research workflow structure.
- Default proposer in the shipped examples is Claude Code.
- As of 2026-07-11, includes an experimental Harbor pilot at `experimental/harbor_meta_harness` (Harbor 0.18, suites `tb2-easy`, `humanevalfix-lite`, `codepde`).

This repository (`SuperagenticAI/metaharness`):

- Production-oriented Python package and CLI for agentic coding harness optimization.
- Emphasizes repeatable runs, artifact storage, and operational tooling.
- Focuses on coding-tool style domains with deterministic checks and inspectable ledgers.
- Codex is the validated proposer. Gemini CLI and Omnigent are experimental. Pi and OpenCode were removed in 0.2.0.
- There is not yet a first-class Claude Code proposer or a Harbor / Terminal-Bench evaluator adapter. Hosts can embed `optimize_harness` (see [Embed](embed.md)); AgentSky and HarnessRouter are not in-tree proposers.

## Feature-Level Differences

Domain onboarding:

- Official: onboarding-first flow (`ONBOARDING.md` + domain planning).
- This repo: official-style onboarding generation via `metaharness onboard`.

Optimization loop shape:

- Official: research-oriented domain loops and paper example flows.
- This repo: library-grade optimization engine with stable CLI workflows and run folders.

Evaluation stages:

- Official: explicit split between search-time and held-out test-time evaluation patterns. Terminal-Bench 2 runs go through [Harbor](https://github.com/harbor-framework/harbor).
- This repo: implemented split evaluation (`search_result.json` and optional `test_result.json`) through adapter hooks. Built-in benchmarks are small deterministic coding-tool targets, not Harbor datasets.

Candidate search policy:

- Official: supports richer search patterns in research flows.
- This repo: supports `hill-climb` and `frontier` modes, batch proposals, and `single` or `pareto` selection policy.

Telemetry and experiment analysis:

- Official: paper/reference-grade analysis in example stacks.
- This repo: operational telemetry in candidate records and CLI exports (`inspect`, `ledger`, `summarize`, `compare`, `experiment`).

Provider orientation:

- Official: Claude Code wrapper in the reference examples (paper runs used Opus 4.6).
- This repo: Codex-first validated path, with Gemini CLI and Omnigent as experimental backends, plus `backend_plugins` for closed-source adapters.

Packaging and usability:

- Official: lightweight reference implementation for research adaptation.
- This repo: installable package (`superagentic-metaharness`) with operational CLI surface.

## 2026 Landscape

These projects sit next to this library. They are not features of this repository.

- Paper: [Meta-Harness: End-to-End Optimization of Model Harnesses](https://arxiv.org/abs/2603.28052) (Lee, Nair, Zhang, Lee, Khattab, Finn, 2026). ICML 2026 workshop poster: [Post-Training Reliable Agent Systems via Harness Search](https://icml.cc/virtual/2026/67972).
- Official TB2 artifact: [`stanford-iris-lab/meta-harness-tbench2-artifact`](https://github.com/stanford-iris-lab/meta-harness-tbench2-artifact) (76.4% on Terminal-Bench 2.0 with Opus 4.6, mostly environment bootstrap on Terminus-KIRA).
- [Harbor](https://github.com/harbor-framework/harbor): eval runtime for Terminal-Bench 2 and related agent suites (stable `0.28.0` on PyPI as of December 2026). The official Meta-Harness repo pilots Harbor as an outer-loop substrate. This library does not wrap `harbor run` yet.
- [Harness Forge](https://github.com/001TMF/harness-forge): independent Claude Code skill reimplementation of the Meta-Harness loop.
- [AHE](https://arxiv.org/abs/2604.25850) ([code](https://github.com/china-qijizhifeng/agentic-harness-engineering)): component-level harness evolution with change manifests. This repo already stores AHE-style manifests; it does not implement AHE's seven-component tracks or rollback-on-failed-attribution.
- [HarnessCompass](https://arxiv.org/abs/2608.01918) (August 2026): generalization gate against task-ID / test-name overfitting, plus component-wise tracks. This repo now rejects leaking diffs (`leakage-violation`) and can constrain a candidate to one write-scope class (`class-violation`). It does not yet implement the full Compass component tracks.
- [Wang et al., Rethinking the Evaluation of Harness Evolution](https://arxiv.org/abs/2607.12227) ([code](https://github.com/rethinking-harness-evolution), 14 July 2026): on Terminal-Bench 2.1, AHE-style evolution often does not beat matched-budget sampling. This is why search/test splits should stay first-class, and why future `compare` baselines should include Best-of-N / sequential refine under the same budget.

This repository is listed on the official Meta-Harness README as the Codex community implementation.

## Research Landscape: September to December 2026

Facts below were checked against the linked arXiv abstracts, repositories, or posts on 2026-12-16. Dates are arXiv first-submission dates (UTC). None of these are features of this repository unless stated.

### Listed on the official Meta-Harness README

- [RRSI](https://arxiv.org/abs/2609.24972) (21 Sep, [code](https://github.com/google-research/rrsi)): regularizes harness evolution with an edit budget, history-guided credit assignment, and a critic plus pruner that rejects leaking, weak, or costly edits.
- [WHALE](https://arxiv.org/abs/2609.00196) (31 Aug, [code](https://github.com/krafton-ai/WHALE)): alternates model fine-tuning with Meta-Harness harness search. Covered with Meta-Harness in the [COLM 2026 opening keynote](https://x.com/joelniklaus/status/2107507468054229366).
- [AutoRef](https://arxiv.org/abs/2609.35530) (28 Sep, [code](https://github.com/KuOnoda/AutoRef)): harness optimization for agentic multi-reference image generation.
- [MetaBench-Harness](https://arxiv.org/abs/2609.33411) (27 Sep): harness search over accumulated execution history for benchmark-generation pipelines.
- [Mixture of Self-Improving Branches](https://arxiv.org/abs/2609.37834) (29 Sep): parallel search branches plus a router that picks a branch head per input; reports relative gains over Meta-Harness.
- [TTHE](https://arxiv.org/abs/2607.08124) (9 Jul, [code](https://github.com/junnie00/TTHE)): test-time harness evolution from unlabeled execution traces and label-free proxy signals. Added to the official README on 5 Nov.

### Other harness-optimization work

- [Ecdysis](https://arxiv.org/abs/2609.11677) (10 Sep): aggregates failures across tasks and only promotes recurring failure patterns into harness changes, to reduce model-specific accommodation.
- [MoMHa](https://arxiv.org/abs/2609.30967) (25 Sep): multi-objective harness optimization over accuracy, safety, and tokens.
- [ActiveSaddler](https://arxiv.org/abs/2610.00906) (1 Oct, Microsoft Research): curriculum learning that chooses which training scenarios to optimize on, treating recurring failure patterns as bandit arms.
- [Causal Improvement Graph (CIG)](https://arxiv.org/abs/2610.05039) (4 Oct): keeps the improvement state in a persistent Evidence, Hypothesis, Intervention, Outcome graph instead of leaving it to the proposer.
- [Harness²](https://arxiv.org/abs/2610.14224) (9 Oct, Google Research, [code](https://github.com/google-research/harness2)): Propose, Probe, Compose. Edits are judged by behavioral contrast against a reference run on the same task, without a ground-truth verifier, and lessons feed a continual improvement harness.
- [EnvOpt](https://arxiv.org/abs/2611.07372) (5 Nov): optimizes the agent environment (workspace, data sources, repositories) as a third knob beside model and harness.
- [GUARD](https://arxiv.org/abs/2611.23476) (17 Nov, Google Cloud): regret-guided recursive self-improvement; a candidate edit is accepted only when its gains exceed its regressions. The opt-in [regression gate](#transfer-metrics-and-regression-gate) in this repository is inspired by that rule.
- [TransHarness](https://arxiv.org/abs/2611.33757) (25 Nov, [project page](https://hustvl.github.io/TransHarness/)): evolves transferable intervention policies from success and failure contrasts. Its Figure 1 reports that Meta-Harness improved on the authors' evolution set but lost performance on DeepSWE v1.1. Caveat: the paper's own paired 95% confidence intervals for its two headline configurations are [-2.4, 8.8] and [-1.1, 12.4] points, so both include zero (N=3 runs). This repository's transfer metrics (fixed versus broken tasks) follow the same recovery and regression framing.
- [Hermit](https://github.com/Infini-AI-Lab/hermit) (Infini-AI-Lab, open-sourced late October 2026): a framework that trains an external harness adapter while the model and harness stay frozen. The [v0.2.0 announcement](https://x.com/InfiniAILab/status/2118418693768069630) (5 Nov) lists 12 evolution methods including Meta-Harness, Harness², GEPA, ACE, and AHE.

### December 2026, to watch

- [HER-Bench](https://arxiv.org/abs/2612.09903) (6 Dec): can agents build and evolve a research-agent harness, scored on a held-out split the builder never sees.
- [ASSAY](https://arxiv.org/abs/2612.17171) (10 Dec): tests each candidate edit as a hypothesis where the agent actually fails, because a pass does not prove an edit helped.
- [Gate Presence Is Not a Safety Invariant](https://arxiv.org/abs/2612.08369) (4 Dec): checking that safety gates still exist after a harness edit buys little safety on its own.

### Harbor

[Harbor](https://github.com/harbor-framework/harbor) now lives at `harbor-framework/harbor` (the old `laude-institute/harbor` URL redirects). Latest stable on [PyPI](https://pypi.org/project/harbor/) is `0.28.0` (uploaded 3 Dec 2026, UTC). The official Meta-Harness repo keeps an experimental Harbor pilot at `experimental/harbor_meta_harness` and allowed Python 3.13 for it on 29 Nov. This library still does not wrap `harbor run`.

### Two meanings of "meta-harness"

On X and in product launches, "meta-harness" is used for two different things:

1. The research sense used here: an outer loop that searches over harness code using prior code, scores, and traces ([Meta-Harness paper](https://arxiv.org/abs/2603.28052)).
2. An orchestration layer that sits above coding agents such as Claude Code, Codex, and Cursor, for example [Omnigent](https://x.com/omnigent_ai/status/2094813346692268119).

This library is the first kind. Its Omnigent backend and embed contract let it optimize harnesses that an orchestrator of the second kind runs.

## Transfer Metrics And Regression Gate

Recent work (TransHarness, GUARD, RRSI, Ecdysis) argues that aggregate score gains on the search set can hide tasks a candidate broke, and that those gains often fail to transfer. This repository now:

- records per-candidate `search_transfer` and `test_transfer` (fixed, broken, and net task counts and rates against the baseline) whenever the evaluator reports per-task results;
- surfaces them in `inspect`, `ledger`, `summarize`, and `compare` (table, JSON, and TSV);
- offers an opt-in `regression_gate` that keeps a candidate off the frontier unless its fixed tasks exceed its broken tasks by a margin.

See [Architecture](architecture.md#transfer-metrics-and-regression-gate) for the config.

## Use-Case Fit

Use the official repo first when:

- You want paper-faithful baselines and reference architecture.
- You are defining a new non-coding domain from scratch.
- You need to align terminology and flow to the canonical release.
- You need Harbor / Terminal-Bench 2 numbers against Claude Code.

Use this repo first when:

- You need a production-ready CLI workflow for coding harnesses.
- You want deterministic artifact storage for every candidate and run.
- You need Codex (hosted or local Ollama) plus repeated experiment matrices in one package.

Use both together when:

- You want official onboarding and domain framing, then operationalize with this repo.
- You want to preserve research alignment while shipping practical optimization pipelines.

## Integration Strategy

Recommended strategy is additive, not replacement:

1. Use official-style onboarding to define domain boundaries, metrics, and leakage constraints.
2. Implement domain logic through this repo's adapter hooks (`validate`, `evaluate_search`, `evaluate_test`).
3. Start in `hill-climb` mode for cost control; move to `frontier` + `pareto` when multi-objective tradeoffs matter.
4. Use `inspect` and `ledger` outputs as evidence for keep/discard decisions and regression tracking.
5. Treat Harbor and a Claude Code proposer as the next alignment work. Leakage gating and single-class write scope are now available on coding-tool projects.

## Terminology Mapping

- Official "domain onboarding" maps to: `metaharness onboard` and `domain_spec.md`.
- Official "search/test separation" maps to: `evaluate_search` and `evaluate_test` adapter contract.
- Official "multi-objective frontier behavior" maps to: `search_mode=frontier` and `selection_policy=pareto`.
- Official "experiment analysis" maps to: `metaharness experiment`, `summarize`, and candidate ledger exports.
- Official Harbor / Terminal-Bench 2 loop does not yet map to a built-in adapter in this repo.

## References

- Official repository: [stanford-iris-lab/meta-harness](https://github.com/stanford-iris-lab/meta-harness)
- This repository: [SuperagenticAI/metaharness](https://github.com/SuperagenticAI/metaharness)
- Paper: [arXiv:2603.28052](https://arxiv.org/abs/2603.28052)
- Harbor: [harbor-framework/harbor](https://github.com/harbor-framework/harbor)
