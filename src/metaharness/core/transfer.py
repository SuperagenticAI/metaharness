"""Per-task transfer metrics and the regression-aware admission gate.

Transfer metrics compare per-task pass/fail outcomes between a reference
candidate (usually the baseline) and a candidate. A task is "fixed" when it
fails on the reference and passes on the candidate, and "broken" when it
passes on the reference and fails on the candidate. Reporting fixed and broken
counts separately makes regressions visible even when the aggregate objective
improves, which is the failure mode highlighted by recent harness-evolution
work such as TransHarness (arXiv:2611.33757) and GUARD (arXiv:2611.23476).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

PASS_STATUSES = frozenset({"pass", "passed", "ok", "success", "true", "1"})


def normalize_task_status(status: Any) -> str:
    if isinstance(status, bool):
        return "pass" if status else "fail"
    text = str(status).strip().lower()
    return "pass" if text in PASS_STATUSES else "fail"


def task_results_from_evaluation(evaluation: Any) -> dict[str, str]:
    """Extract normalized per-task outcomes from an evaluation result or dict.

    Looks for ``metadata["task_results"]`` first and falls back to a top-level
    ``task_results`` key. Returns an empty dict when no per-task data exists.
    """
    if evaluation is None:
        return {}
    if not isinstance(evaluation, Mapping):
        to_dict = getattr(evaluation, "to_dict", None)
        if not callable(to_dict):
            return {}
        evaluation = to_dict()
    metadata = evaluation.get("metadata", {})
    task_results = None
    if isinstance(metadata, Mapping):
        task_results = metadata.get("task_results")
    if task_results is None:
        task_results = evaluation.get("task_results")
    if not isinstance(task_results, Mapping):
        return {}
    return {str(task): normalize_task_status(status) for task, status in task_results.items()}


def compute_transfer(
    reference_tasks: Mapping[str, str],
    candidate_tasks: Mapping[str, str],
    *,
    reference_id: str | None = None,
) -> dict[str, Any] | None:
    """Compare per-task outcomes. Returns None when either side has no task data."""
    if not reference_tasks or not candidate_tasks:
        return None
    common = sorted(set(reference_tasks) & set(candidate_tasks))
    fixed = [task for task in common if reference_tasks[task] != "pass" and candidate_tasks[task] == "pass"]
    broken = [task for task in common if reference_tasks[task] == "pass" and candidate_tasks[task] != "pass"]
    total = len(common)
    reference_failing = sum(1 for task in common if reference_tasks[task] != "pass")
    reference_passing = total - reference_failing
    return {
        "reference_candidate_id": reference_id,
        "task_count": total,
        "fixed_count": len(fixed),
        "broken_count": len(broken),
        "net_count": len(fixed) - len(broken),
        "fixed_rate": _ratio(len(fixed), total),
        "broken_rate": _ratio(len(broken), total),
        "net_rate": _ratio(len(fixed) - len(broken), total),
        "recovery_rate": _ratio(len(fixed), reference_failing),
        "regression_rate": _ratio(len(broken), reference_passing),
        "fixed_tasks": fixed,
        "broken_tasks": broken,
    }


@dataclass(frozen=True, slots=True)
class RegressionGateConfig:
    """Optional admission gate, inspired by GUARD's gains-must-beat-regressions rule.

    When enabled, a candidate that otherwise validated and evaluated is only
    eligible for parent selection and the run frontier if, relative to the
    ``reference`` candidate:

    * ``fixed - broken >= min_margin``, and
    * ``broken <= max_broken`` when ``max_broken`` is set.

    ``reference`` is ``"parent"`` (default, the candidate it would replace) or
    ``"baseline"``. When per-task results are missing the gate cannot judge the
    candidate; ``require_task_results`` decides whether that rejects it.
    """

    enabled: bool = False
    min_margin: int = 1
    max_broken: int | None = None
    reference: str = "parent"
    require_task_results: bool = False

    def __post_init__(self) -> None:
        if self.reference not in {"parent", "baseline"}:
            raise ValueError(f"unsupported regression gate reference: {self.reference}")
        if self.max_broken is not None and self.max_broken < 0:
            raise ValueError("regression gate max_broken must be >= 0")

    @classmethod
    def from_mapping(cls, value: Any) -> "RegressionGateConfig":
        """Build from a bool, a mapping, None, or an existing config."""
        if isinstance(value, RegressionGateConfig):
            return value
        if value is None or value is False:
            return cls()
        if value is True:
            return cls(enabled=True)
        if not isinstance(value, Mapping):
            raise ValueError("regression_gate must be a bool or an object")
        max_broken = value.get("max_broken")
        return cls(
            enabled=bool(value.get("enabled", True)),
            min_margin=int(value.get("min_margin", 1)),
            max_broken=int(max_broken) if max_broken is not None else None,
            reference=str(value.get("reference", "parent")),
            require_task_results=bool(value.get("require_task_results", False)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "min_margin": self.min_margin,
            "max_broken": self.max_broken,
            "reference": self.reference,
            "require_task_results": self.require_task_results,
        }

    def check(self, transfer: Mapping[str, Any] | None) -> tuple[bool, str]:
        """Return (passed, reason)."""
        if not self.enabled:
            return True, "Regression gate disabled."
        if transfer is None:
            if self.require_task_results:
                return False, "Regression gate requires per-task results, but none were reported."
            return True, "Regression gate skipped: no per-task results to compare."
        fixed = int(transfer.get("fixed_count", 0))
        broken = int(transfer.get("broken_count", 0))
        reference = transfer.get("reference_candidate_id") or self.reference
        if self.max_broken is not None and broken > self.max_broken:
            return False, (
                f"Broke {broken} task(s) relative to {reference}, above max_broken={self.max_broken}."
            )
        if fixed - broken < self.min_margin:
            return False, (
                f"Fixed {fixed} and broke {broken} task(s) relative to {reference}; "
                f"net {fixed - broken} is below min_margin={self.min_margin}."
            )
        return True, f"Fixed {fixed} and broke {broken} task(s) relative to {reference}."


def _ratio(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return numerator / denominator
