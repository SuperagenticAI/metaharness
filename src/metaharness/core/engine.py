from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..bootstrap import collect_environment_bootstrap
from ..domain import DomainAdapterProtocol
from ..models import (
    AgentInstructions,
    CandidateRecord,
    OptimizeResult,
)
from ..proposer.base import ProposerBackend
from ..store.filesystem import FilesystemRunStore
from .leakage import find_leakage_tokens
from .transfer import RegressionGateConfig, compute_transfer, task_results_from_evaluation
from .scope import (
    WriteScopeEntry,
    class_violations,
    infer_write_class,
    normalize_write_scope_mode,
    parse_allowed_write_paths,
)


class MetaHarnessEngine:
    def __init__(
        self,
        baseline: Path,
        proposer: ProposerBackend,
        domain_adapter: DomainAdapterProtocol,
        run_dir: Path,
        budget: int,
        objective: str,
        constraints: Sequence[str] | None = None,
        allowed_write_paths: Sequence[str] | None = None,
        write_scope_mode: str = "all",
        write_scope_entries: Sequence[WriteScopeEntry] | None = None,
        leakage_gate: bool = False,
        leakage_tokens: Sequence[str] | None = None,
        trace_evidence_path: Path | None = None,
        search_mode: str = "hill-climb",
        proposal_batch_size: int = 1,
        selection_policy: str = "single",
        regression_gate: RegressionGateConfig | Mapping[str, Any] | bool | None = None,
    ) -> None:
        self.baseline = baseline.resolve()
        self.proposer = proposer
        self.domain_adapter = domain_adapter
        self.run_dir = run_dir.resolve()
        self.budget = budget
        self.objective = objective
        self.constraints = list(constraints or [])
        self.allowed_write_paths = [self._normalize_allowed_path(value) for value in (allowed_write_paths or []) if str(value).strip()]
        self.write_scope_mode = normalize_write_scope_mode(write_scope_mode)
        self.write_scope_entries = self._normalize_write_scope_entries(write_scope_entries)
        self.leakage_gate = bool(leakage_gate)
        self.leakage_tokens = [str(token).strip() for token in (leakage_tokens or []) if str(token).strip()]
        self.trace_evidence_path = trace_evidence_path.resolve() if trace_evidence_path is not None else None
        self.search_mode = search_mode
        self.proposal_batch_size = max(1, int(proposal_batch_size))
        self.selection_policy = selection_policy
        self.regression_gate = RegressionGateConfig.from_mapping(regression_gate)
        self._search_tasks: dict[str, dict[str, str]] = {}
        self._test_tasks: dict[str, dict[str, str]] = {}
        self._baseline_id: str | None = None
        if self.search_mode not in {"hill-climb", "frontier"}:
            raise ValueError(f"unsupported search_mode: {self.search_mode}")
        if self.selection_policy not in {"single", "pareto"}:
            raise ValueError(f"unsupported selection_policy: {self.selection_policy}")
        self.store = FilesystemRunStore(self.run_dir)

    def _build_instructions(self, parent: CandidateRecord) -> AgentInstructions:
        return AgentInstructions(
            objective=self.objective,
            constraints=self._instruction_constraints(),
            workspace_layout=(
                "The candidate workspace is the directory under optimization. "
                "The .metaharness directory contains run metadata, a compact environment bootstrap, "
                "and prior results."
            ),
            allowed_actions=[
                "Read and edit files inside the candidate workspace.",
                "Use the bootstrap snapshot under .metaharness/bootstrap to avoid redundant exploration.",
                "Inspect prior candidate artifacts under .metaharness.",
                "Use lightweight commands when needed to understand the workspace.",
            ],
            forbidden_actions=[
                "Do not modify evaluation artifacts outside the current candidate workspace.",
                *self._write_scope_forbidden_actions(),
                "Do not fabricate success. The external validator and evaluator decide outcomes.",
            ],
            evaluation_contract=(
                "Your job is to improve the harness so that external validation passes and the "
                "objective score increases relative to the parent candidate "
                f"({parent.candidate_id})."
            ),
        )

    def run(self) -> OptimizeResult:
        self.store.initialize_run(
            {
                "objective": self.objective,
                "constraints": self.constraints,
                "budget": self.budget,
                "proposer": self.proposer.name,
                "baseline": str(self.baseline),
                "allowed_write_paths": self.allowed_write_paths,
                "write_scope_mode": self.write_scope_mode,
                "write_scope_entries": [
                    {"path": entry.path, "class": entry.write_class} for entry in self.write_scope_entries
                ],
                "leakage_gate": self.leakage_gate,
                "leakage_tokens": self.leakage_tokens,
                "trace_evidence_path": str(self.trace_evidence_path) if self.trace_evidence_path else None,
                "search_mode": self.search_mode,
                "proposal_batch_size": self.proposal_batch_size,
                "selection_policy": self.selection_policy,
                "regression_gate": self.regression_gate.to_dict(),
            }
        )

        baseline = self.store.materialize_baseline(self.baseline)
        baseline.proposal_applied = True
        baseline_validation = self.domain_adapter.validate(baseline.workspace_dir)
        self.store.write_validation_result(baseline.candidate_id, baseline_validation)
        baseline.valid = baseline_validation.ok
        if baseline.valid:
            baseline_eval = self.domain_adapter.evaluate_search(baseline.workspace_dir)
            self.store.write_search_evaluation_result(baseline.candidate_id, baseline_eval)
            baseline.search_objective = baseline_eval.objective
            baseline.search_metrics = dict(baseline_eval.metrics)
            baseline.objective = baseline.search_objective
            self._search_tasks[baseline.candidate_id] = task_results_from_evaluation(baseline_eval)
        else:
            baseline.search_objective = float("-inf")
            baseline.objective = float("-inf")
        baseline.outcome = "baseline"
        self._baseline_id = baseline.candidate_id
        baseline.outcome_summary = "Baseline candidate."
        self.store.write_candidate_manifest(baseline)

        best = baseline
        candidates = [baseline.candidate_id]
        candidate_records = [baseline]

        for _ in range(self.budget):
            parent = best
            batch = [
                self.store.materialize_candidate(parent)
                for _ in range(self._effective_batch_size())
            ]
            for candidate in batch:
                self._evaluate_candidate(parent=parent, candidate=candidate)
                self.store.write_candidate_manifest(candidate)
                candidates.append(candidate.candidate_id)
                candidate_records.append(candidate)

            selected = self._select_next_parent(parent=parent, batch=batch)
            if selected is not parent:
                selected.outcome = "keep"
                selected.outcome_summary = self._keep_summary(parent, selected)
                self.store.write_candidate_manifest(selected)
                best = selected
            for candidate in batch:
                if candidate.candidate_id == best.candidate_id:
                    continue
                if candidate.outcome in {
                    "crash",
                    "timeout",
                    "scope-violation",
                    "class-violation",
                    "leakage-violation",
                    "regression-violation",
                    "no-change",
                }:
                    continue
                if candidate.valid:
                    candidate.outcome = "discard"
                    candidate.outcome_summary = self._discard_summary(parent, candidate)
                    self.store.write_candidate_manifest(candidate)

        frontier = self._rank_run_frontier(candidate_records)
        self._finalize_test_evaluations(frontier, baseline)
        for candidate in candidate_records:
            self.store.write_candidate_manifest(candidate)
        self.store.write_frontier(frontier)

        self.store.write_index(
            {
                "best_candidate_id": best.candidate_id,
                "best_objective": best.objective,
                "candidates": candidates,
                "frontier_candidate_ids": [candidate.candidate_id for candidate in frontier],
                "completed_at": datetime.now(UTC).isoformat(),
            }
        )
        return OptimizeResult(
            run_dir=self.run_dir,
            run_id=self.store.run_id,
            best_candidate_id=best.candidate_id,
            best_workspace_dir=best.workspace_dir,
            best_objective=best.objective if best.objective is not None else float("-inf"),
            candidate_ids=candidates,
            frontier_candidate_ids=[candidate.candidate_id for candidate in frontier],
        )

    def _evaluate_candidate(self, parent: CandidateRecord, candidate: CandidateRecord) -> None:
        instructions = self._build_instructions(parent)
        bootstrap = collect_environment_bootstrap(candidate.workspace_dir)
        proposal_request = self.store.write_instruction_bundle(
            candidate=candidate,
            parent=parent,
            instructions=instructions,
            proposer_name=self.proposer.name,
            bootstrap=bootstrap,
            allowed_write_paths=self.allowed_write_paths,
            trace_evidence_path=self.trace_evidence_path,
        )
        execution = self.proposer.invoke(self.proposer.prepare(proposal_request))
        proposal_result = self.proposer.collect(execution)
        diff_metadata = self.store.capture_workspace_diff(parent=parent, candidate=candidate)
        change_manifest_metadata = self.store.capture_change_manifest(candidate)
        proposal_result.changed_files = sorted(
            set(proposal_result.changed_files) | set(diff_metadata["workspace_changed_files"])
        )
        proposal_result.metadata = {
            **proposal_result.metadata,
            "workspace_diff_path": diff_metadata["workspace_diff_path"],
            "workspace_changes_path": diff_metadata["workspace_changes_path"],
            "workspace_change_count": diff_metadata["workspace_change_count"],
            **change_manifest_metadata,
        }
        workspace_change_count = int(diff_metadata["workspace_change_count"])
        candidate.proposal_applied = proposal_result.applied
        self.store.write_proposal_result(candidate.candidate_id, proposal_result)

        if not proposal_result.applied:
            candidate.valid = False
            candidate.search_objective = float("-inf")
            candidate.objective = float("-inf")
            candidate.outcome = self._classify_failed_proposal(proposal_result)
            candidate.outcome_summary = proposal_result.summary
            return

        if violation_paths := self._scope_violations(proposal_result.changed_files):
            candidate.valid = False
            candidate.search_objective = float("-inf")
            candidate.objective = float("-inf")
            candidate.outcome = "scope-violation"
            candidate.scope_violation_paths = violation_paths
            candidate.outcome_summary = (
                "Changed files outside the allowed write scope: "
                + ", ".join(violation_paths)
            )
            return

        if class_names := class_violations(
            proposal_result.changed_files,
            self.write_scope_entries,
            self.write_scope_mode,
        ):
            candidate.valid = False
            candidate.search_objective = float("-inf")
            candidate.objective = float("-inf")
            candidate.outcome = "class-violation"
            candidate.class_violation_classes = class_names
            candidate.outcome_summary = (
                "Changed files span more than one write-scope class: "
                + ", ".join(class_names)
            )
            return

        if self.leakage_gate:
            leaked = find_leakage_tokens(
                candidate.workspace_dir,
                proposal_result.changed_files,
                self.leakage_tokens,
            )
            if leaked:
                candidate.valid = False
                candidate.search_objective = float("-inf")
                candidate.objective = float("-inf")
                candidate.outcome = "leakage-violation"
                candidate.leakage_violation_tokens = leaked
                candidate.outcome_summary = (
                    "Changed files contain forbidden evaluation tokens: "
                    + ", ".join(leaked)
                )
                return

        if workspace_change_count == 0:
            candidate.valid = parent.valid
            candidate.search_objective = parent.search_objective
            candidate.test_objective = parent.test_objective
            candidate.search_metrics = dict(parent.search_metrics)
            candidate.test_metrics = dict(parent.test_metrics)
            candidate.objective = parent.objective
            candidate.test_valid = parent.test_valid
            candidate.search_transfer = parent.search_transfer
            if parent.candidate_id in self._search_tasks:
                self._search_tasks[candidate.candidate_id] = dict(self._search_tasks[parent.candidate_id])
            candidate.outcome = "no-change"
            candidate.outcome_summary = "No workspace changes detected relative to the parent candidate."
            return

        validation = self.domain_adapter.validate(candidate.workspace_dir)
        candidate.valid = validation.ok
        self.store.write_validation_result(candidate.candidate_id, validation)
        if not validation.ok:
            candidate.search_objective = float("-inf")
            candidate.objective = float("-inf")
            candidate.outcome = "discard"
            candidate.outcome_summary = validation.summary
            return

        search_eval = self.domain_adapter.evaluate_search(candidate.workspace_dir)
        self.store.write_search_evaluation_result(candidate.candidate_id, search_eval)
        self.store.write_change_attribution(parent=parent, candidate=candidate, candidate_evaluation=search_eval)
        candidate.search_objective = search_eval.objective
        candidate.search_metrics = dict(search_eval.metrics)
        candidate.objective = candidate.search_objective
        candidate.outcome = "unknown"
        candidate.outcome_summary = ""

        candidate_tasks = task_results_from_evaluation(search_eval)
        if candidate_tasks:
            self._search_tasks[candidate.candidate_id] = candidate_tasks
        baseline_tasks = self._search_tasks.get(self._baseline_id or "", {})
        candidate.search_transfer = compute_transfer(
            baseline_tasks,
            candidate_tasks,
            reference_id=self._baseline_id,
        )
        self._apply_regression_gate(parent=parent, candidate=candidate, candidate_tasks=candidate_tasks)

    def _apply_regression_gate(
        self,
        *,
        parent: CandidateRecord,
        candidate: CandidateRecord,
        candidate_tasks: Mapping[str, str],
    ) -> None:
        if not self.regression_gate.enabled:
            return
        if self.regression_gate.reference == "baseline":
            reference_id = self._baseline_id
        else:
            reference_id = parent.candidate_id
        reference_tasks = self._search_tasks.get(reference_id or "", {})
        transfer = compute_transfer(reference_tasks, candidate_tasks, reference_id=reference_id)
        passed, reason = self.regression_gate.check(transfer)
        candidate.regression_gate_passed = passed
        candidate.regression_gate_summary = reason
        if not passed:
            candidate.outcome = "regression-violation"
            candidate.outcome_summary = reason

    @staticmethod
    def _gate_allows(candidate: CandidateRecord) -> bool:
        return candidate.regression_gate_passed is not False

    def _effective_batch_size(self) -> int:
        if self.search_mode == "hill-climb":
            return self.proposal_batch_size
        return max(2, self.proposal_batch_size)

    def _select_next_parent(self, parent: CandidateRecord, batch: Sequence[CandidateRecord]) -> CandidateRecord:
        valid_improving = [
            candidate
            for candidate in batch
            if candidate.valid
            and self._gate_allows(candidate)
            and candidate.search_objective is not None
            and (parent.search_objective is None or candidate.search_objective > parent.search_objective)
        ]
        if not valid_improving:
            return parent
        if self.selection_policy == "pareto":
            return self._select_pareto(valid_improving)
        return max(valid_improving, key=lambda c: c.search_objective if c.search_objective is not None else float("-inf"))

    def _select_pareto(self, candidates: Sequence[CandidateRecord]) -> CandidateRecord:
        points = []
        for candidate in candidates:
            score = candidate.search_objective if candidate.search_objective is not None else float("-inf")
            cost = self._secondary_cost(candidate)
            points.append((candidate, score, cost))

        frontier = []
        for candidate, score, cost in points:
            dominated = False
            for _, other_score, other_cost in points:
                if other_score >= score and other_cost <= cost and (other_score > score or other_cost < cost):
                    dominated = True
                    break
            if not dominated:
                frontier.append((candidate, score, cost))

        frontier.sort(key=lambda item: (item[1], -item[2]), reverse=True)
        for rank, (candidate, _, _) in enumerate(frontier, start=1):
            candidate.frontier_rank = rank
        return frontier[0][0]

    def _rank_run_frontier(self, candidates: Sequence[CandidateRecord]) -> list[CandidateRecord]:
        valid_candidates = [
            candidate
            for candidate in candidates
            if candidate.valid and self._gate_allows(candidate) and candidate.search_objective is not None
        ]
        points = []
        for candidate in valid_candidates:
            score = candidate.search_objective if candidate.search_objective is not None else float("-inf")
            cost = self._secondary_cost(candidate)
            points.append((candidate, score, cost))

        frontier = []
        for candidate, score, cost in points:
            dominated = False
            for _, other_score, other_cost in points:
                if other_score >= score and other_cost <= cost and (other_score > score or other_cost < cost):
                    dominated = True
                    break
            if not dominated:
                frontier.append((candidate, score, cost))

        frontier.sort(key=lambda item: (item[1], -item[2]), reverse=True)
        for candidate in candidates:
            candidate.frontier_rank = None
        ranked = []
        for rank, (candidate, _, _) in enumerate(frontier, start=1):
            candidate.frontier_rank = rank
            ranked.append(candidate)
        return ranked

    def _finalize_test_evaluations(
        self,
        frontier: Sequence[CandidateRecord],
        baseline: CandidateRecord | None = None,
    ) -> None:
        for candidate in frontier:
            self._evaluate_test(candidate)
        self._finalize_test_transfer(frontier, baseline)

    def _evaluate_test(self, candidate: CandidateRecord) -> bool:
        test_eval = self.domain_adapter.evaluate_test(candidate.workspace_dir)
        if test_eval is None:
            return False
        self.store.write_test_evaluation_result(candidate.candidate_id, test_eval)
        candidate.test_valid = True
        candidate.test_objective = test_eval.objective
        candidate.test_metrics = dict(test_eval.metrics)
        tasks = task_results_from_evaluation(test_eval)
        if tasks:
            self._test_tasks[candidate.candidate_id] = tasks
        return True

    def _finalize_test_transfer(
        self,
        frontier: Sequence[CandidateRecord],
        baseline: CandidateRecord | None,
    ) -> None:
        # Held-out transfer needs the baseline's held-out outcomes as the reference.
        # Only spend the extra evaluation when a frontier candidate reported per-task test results.
        if baseline is None or not baseline.valid:
            return
        scored = [
            candidate
            for candidate in frontier
            if candidate.candidate_id != baseline.candidate_id and candidate.candidate_id in self._test_tasks
        ]
        if not scored:
            return
        if baseline.candidate_id not in self._test_tasks:
            self._evaluate_test(baseline)
        baseline_tasks = self._test_tasks.get(baseline.candidate_id, {})
        for candidate in scored:
            candidate.test_transfer = compute_transfer(
                baseline_tasks,
                self._test_tasks[candidate.candidate_id],
                reference_id=baseline.candidate_id,
            )

    @staticmethod
    def _secondary_cost(candidate: CandidateRecord) -> float:
        for key in ("context_len", "context_chars", "context_cost", "prompt_len"):
            value = candidate.search_metrics.get(key)
            if value is not None:
                return float(value)
        return float("inf")

    @staticmethod
    def _classify_failed_proposal(result) -> str:
        if bool(result.metadata.get("timed_out")):
            return "timeout"
        return "crash"

    @staticmethod
    def _keep_summary(parent: CandidateRecord, candidate: CandidateRecord) -> str:
        return (
            "Objective improved from "
            f"{MetaHarnessEngine._format_objective(parent.objective)} to "
            f"{MetaHarnessEngine._format_objective(candidate.objective)}."
        )

    @staticmethod
    def _discard_summary(parent: CandidateRecord, candidate: CandidateRecord) -> str:
        return (
            "Objective "
            f"{MetaHarnessEngine._format_objective(candidate.objective)} did not improve over "
            f"{parent.candidate_id} ({MetaHarnessEngine._format_objective(parent.objective)})."
        )

    @staticmethod
    def _format_objective(value: float | None) -> str:
        if value is None:
            return "None"
        return f"{value:.3f}"

    def _instruction_constraints(self) -> list[str]:
        constraints = list(self.constraints)
        if self.allowed_write_paths:
            constraints.append(
                "Only modify files within the allowed write scope: "
                + ", ".join(self.allowed_write_paths)
            )
        if self.write_scope_mode == "single-class":
            constraints.append(
                "A candidate must modify files in only one write-scope class "
                "(prompt, skill, middleware, memory, tool_impl, tool_desc, subagent, or other)."
            )
        if self.leakage_gate:
            constraints.append(
                "Do not copy task IDs, test names, or other evaluation identifiers into harness files."
            )
        return constraints

    def _write_scope_forbidden_actions(self) -> list[str]:
        if not self.allowed_write_paths:
            return []
        return [
            "Do not edit files outside the allowed write scope: "
            + ", ".join(self.allowed_write_paths)
        ]

    def _normalize_write_scope_entries(
        self,
        entries: Sequence[WriteScopeEntry] | None,
    ) -> list[WriteScopeEntry]:
        normalized: list[WriteScopeEntry] = []
        if entries:
            for entry in entries:
                if isinstance(entry, WriteScopeEntry):
                    path = self._normalize_allowed_path(entry.path)
                    normalized.append(WriteScopeEntry(path=path, write_class=entry.write_class))
                    continue
                if isinstance(entry, dict):
                    _, parsed = parse_allowed_write_paths([entry])
                    normalized.extend(parsed)
                    continue
                path = self._normalize_allowed_path(str(entry))
                normalized.append(WriteScopeEntry(path=path, write_class=infer_write_class(path)))
        elif self.allowed_write_paths:
            for path in self.allowed_write_paths:
                normalized.append(WriteScopeEntry(path=path, write_class=infer_write_class(path)))
        return normalized

    def _scope_violations(self, changed_files: Sequence[str]) -> list[str]:
        if not self.allowed_write_paths:
            return []
        violations: list[str] = []
        for path in changed_files:
            normalized_path = self._normalize_relative_path(path)
            if normalized_path is None:
                continue
            if not any(self._path_is_allowed(normalized_path, allowed) for allowed in self.allowed_write_paths):
                violations.append(normalized_path)
        return sorted(set(violations))

    @staticmethod
    def _path_is_allowed(path: str, allowed: str) -> bool:
        if allowed in {"*", "."}:
            return True
        if path == allowed:
            return True
        return path.startswith(f"{allowed}/")

    @staticmethod
    def _normalize_relative_path(value: str) -> str | None:
        text = str(value).replace("\\", "/").strip().strip("/")
        if not text or text in {".", ".."}:
            return None
        parts = [part for part in text.split("/") if part not in {"", "."}]
        if any(part == ".." for part in parts):
            return None
        return "/".join(parts)

    @classmethod
    def _normalize_allowed_path(cls, value: str) -> str:
        normalized = cls._normalize_relative_path(value)
        if normalized is None:
            return "."
        return normalized
