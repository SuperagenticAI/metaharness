import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from metaharness import FakeBackend, optimize_harness
from metaharness.cli import main as cli_main
from metaharness.core.transfer import (
    RegressionGateConfig,
    compute_transfer,
    task_results_from_evaluation,
)
from metaharness.integrations.coding_tool.config import load_coding_tool_project
from metaharness.models import EvaluationResult, ValidationResult
from metaharness.reporting import (
    candidate_ledger,
    compare_runs,
    render_comparison_table,
    render_run_summary,
    render_tsv,
    summarize_run,
    summary_tsv_columns,
)

# Search split: baseline passes t1, t2 and fails t3, t4 (score 0.5).
# "trade" fixes t3, t4 but breaks t1 (score 0.75, fixed 2, broken 1).
SEARCH_OUTCOMES = {
    "baseline": {"t1": "pass", "t2": "pass", "t3": "fail", "t4": "fail"},
    "trade": {"t1": "fail", "t2": "pass", "t3": "pass", "t4": "pass"},
}
# Held-out split: baseline passes h1 only; "trade" passes h2 only (fixed 1, broken 1).
TEST_OUTCOMES = {
    "baseline": {"h1": "pass", "h2": "fail"},
    "trade": {"h1": "fail", "h2": "pass"},
}


def _score(tasks):
    return sum(1 for status in tasks.values() if status == "pass") / len(tasks)


class TaskDomainAdapter:
    def __init__(self, *, report_tasks: bool = True) -> None:
        self.report_tasks = report_tasks
        self.test_calls = []

    def _variant(self, workspace: Path) -> str:
        text = (workspace / "message.txt").read_text(encoding="utf-8")
        return "trade" if "trade" in text else "baseline"

    def validate(self, workspace: Path) -> ValidationResult:
        return ValidationResult(ok=(workspace / "message.txt").exists(), summary="message required")

    def evaluate_search(self, workspace: Path) -> EvaluationResult:
        tasks = SEARCH_OUTCOMES[self._variant(workspace)]
        metadata = {"task_results": dict(tasks)} if self.report_tasks else {}
        return EvaluationResult(objective=_score(tasks), metrics={"score": _score(tasks)}, metadata=metadata)

    def evaluate_test(self, workspace: Path) -> EvaluationResult:
        variant = self._variant(workspace)
        self.test_calls.append(variant)
        tasks = TEST_OUTCOMES[variant]
        metadata = {"task_results": dict(tasks)} if self.report_tasks else {}
        return EvaluationResult(objective=_score(tasks), metrics={"test_score": _score(tasks)}, metadata=metadata)


def _run(root: Path, name: str, adapter: TaskDomainAdapter, regression_gate=None):
    baseline = root / "baseline"
    if not baseline.exists():
        baseline.mkdir(parents=True)
        (baseline / "message.txt").write_text("baseline\n", encoding="utf-8")
    run_dir = root / "runs" / name
    result = optimize_harness(
        baseline=baseline,
        proposer=FakeBackend(mutation=lambda request: {"relative_path": "message.txt", "content": "trade\n"}),
        evaluator=None,
        domain_adapter=adapter,
        run_dir=run_dir,
        budget=1,
        objective="transfer test",
        regression_gate=regression_gate,
    )
    return result, run_dir


class ComputeTransferTests(unittest.TestCase):
    def test_counts_and_rates(self) -> None:
        transfer = compute_transfer(SEARCH_OUTCOMES["baseline"], SEARCH_OUTCOMES["trade"], reference_id="c0000")
        self.assertEqual("c0000", transfer["reference_candidate_id"])
        self.assertEqual(4, transfer["task_count"])
        self.assertEqual(["t3", "t4"], transfer["fixed_tasks"])
        self.assertEqual(["t1"], transfer["broken_tasks"])
        self.assertEqual(2, transfer["fixed_count"])
        self.assertEqual(1, transfer["broken_count"])
        self.assertEqual(1, transfer["net_count"])
        self.assertAlmostEqual(0.5, transfer["fixed_rate"])
        self.assertAlmostEqual(0.25, transfer["broken_rate"])
        self.assertAlmostEqual(1.0, transfer["recovery_rate"])
        self.assertAlmostEqual(0.5, transfer["regression_rate"])

    def test_only_common_tasks_are_compared(self) -> None:
        transfer = compute_transfer({"a": "pass", "b": "fail"}, {"b": "pass", "c": "fail"})
        self.assertEqual(1, transfer["task_count"])
        self.assertEqual(["b"], transfer["fixed_tasks"])

    def test_missing_task_data_returns_none(self) -> None:
        self.assertIsNone(compute_transfer({}, {"a": "pass"}))
        self.assertIsNone(compute_transfer({"a": "pass"}, {}))

    def test_task_results_extraction_normalizes_statuses(self) -> None:
        result = EvaluationResult(objective=1.0, metadata={"task_results": {"a": True, "b": "PASSED", "c": "error"}})
        self.assertEqual({"a": "pass", "b": "pass", "c": "fail"}, task_results_from_evaluation(result))
        self.assertEqual({"x": "pass"}, task_results_from_evaluation({"task_results": {"x": "ok"}}))
        self.assertEqual({}, task_results_from_evaluation({"metadata": {}}))
        self.assertEqual({}, task_results_from_evaluation(None))


class RegressionGateConfigTests(unittest.TestCase):
    def test_from_mapping_variants(self) -> None:
        self.assertFalse(RegressionGateConfig.from_mapping(None).enabled)
        self.assertFalse(RegressionGateConfig.from_mapping(False).enabled)
        self.assertTrue(RegressionGateConfig.from_mapping(True).enabled)
        gate = RegressionGateConfig.from_mapping({"max_broken": 0, "min_margin": 2, "reference": "baseline"})
        self.assertTrue(gate.enabled)
        self.assertEqual(0, gate.max_broken)
        self.assertEqual(2, gate.min_margin)
        self.assertEqual("baseline", gate.reference)
        self.assertFalse(RegressionGateConfig.from_mapping({"enabled": False}).enabled)

    def test_invalid_values_raise(self) -> None:
        with self.assertRaises(ValueError):
            RegressionGateConfig(enabled=True, reference="grandparent")
        with self.assertRaises(ValueError):
            RegressionGateConfig(enabled=True, max_broken=-1)
        with self.assertRaises(ValueError):
            RegressionGateConfig.from_mapping("yes")

    def test_check(self) -> None:
        transfer = {"fixed_count": 2, "broken_count": 1, "reference_candidate_id": "c0000"}
        self.assertTrue(RegressionGateConfig().check(transfer)[0])
        self.assertTrue(RegressionGateConfig(enabled=True).check(transfer)[0])
        self.assertFalse(RegressionGateConfig(enabled=True, min_margin=2).check(transfer)[0])
        passed, reason = RegressionGateConfig(enabled=True, max_broken=0).check(transfer)
        self.assertFalse(passed)
        self.assertIn("max_broken=0", reason)
        self.assertTrue(RegressionGateConfig(enabled=True).check(None)[0])
        self.assertFalse(RegressionGateConfig(enabled=True, require_task_results=True).check(None)[0])


class EngineTransferMetricsTests(unittest.TestCase):
    def test_search_and_test_transfer_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            adapter = TaskDomainAdapter()
            result, run_dir = _run(Path(tmpdir), "transfer", adapter)

            self.assertEqual("c0001", result.best_candidate_id)
            manifest = json.loads((run_dir / "candidates" / "c0001" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(2, manifest["search_transfer"]["fixed_count"])
            self.assertEqual(1, manifest["search_transfer"]["broken_count"])
            self.assertEqual(1, manifest["test_transfer"]["fixed_count"])
            self.assertEqual(1, manifest["test_transfer"]["broken_count"])
            self.assertEqual(0, manifest["test_transfer"]["net_count"])
            self.assertIsNone(manifest["regression_gate_passed"])
            # Baseline is evaluated on the held-out split once, as the transfer reference.
            self.assertEqual(["trade", "baseline"], adapter.test_calls)
            self.assertTrue((run_dir / "candidates" / "c0000" / "evaluation" / "test_result.json").exists())

            frontier = json.loads((run_dir / "indexes" / "frontier.json").read_text(encoding="utf-8"))
            self.assertEqual(1, frontier["candidates"][0]["search_transfer"]["net_count"])

            summary = summarize_run(run_dir)
            self.assertEqual(2, summary["best_search_fixed_count"])
            self.assertEqual(1, summary["best_search_broken_count"])
            self.assertEqual(1, summary["best_search_net_count"])
            self.assertEqual(0, summary["best_test_net_count"])
            self.assertEqual(0, summary["regression_violation_candidate_count"])
            self.assertFalse(summary["regression_gate"]["enabled"])
            rendered = render_run_summary(summary)
            self.assertIn("best_search_transfer=fixed=2 broken=1 net=1", rendered)
            self.assertIn("best_test_transfer=fixed=1 broken=1 net=0", rendered)

            ledger = {row["candidate_id"]: row for row in candidate_ledger(run_dir)}
            self.assertEqual(2, ledger["c0001"]["search_fixed_count"])
            self.assertIsNone(ledger["c0000"]["search_fixed_count"])

            table = render_comparison_table(compare_runs([run_dir]))
            self.assertIn("broken", table.splitlines()[0])
            tsv = render_tsv([summary], summary_tsv_columns())
            self.assertIn("best_search_broken_count", tsv.splitlines()[0])

    def test_runs_without_task_results_stay_backward_compatible(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            adapter = TaskDomainAdapter(report_tasks=False)
            result, run_dir = _run(Path(tmpdir), "no-tasks", adapter)

            self.assertEqual("c0001", result.best_candidate_id)
            # No extra baseline held-out evaluation when there is nothing to compare.
            self.assertEqual(["trade"], adapter.test_calls)
            summary = summarize_run(run_dir)
            self.assertIsNone(summary["best_search_transfer"])
            self.assertIsNone(summary["best_search_fixed_count"])
            self.assertNotIn("best_search_transfer=", render_run_summary(summary))
            self.assertIn("-", render_comparison_table([summary]))


class EngineRegressionGateTests(unittest.TestCase):
    def test_gate_passes_when_fixed_exceeds_broken(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            result, run_dir = _run(Path(tmpdir), "gate-pass", TaskDomainAdapter(), regression_gate=True)
            self.assertEqual("c0001", result.best_candidate_id)
            manifest = json.loads((run_dir / "candidates" / "c0001" / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(manifest["regression_gate_passed"])
            self.assertEqual("keep", manifest["outcome"])

    def test_gate_rejects_candidate_that_breaks_tasks(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            result, run_dir = _run(
                Path(tmpdir),
                "gate-reject",
                TaskDomainAdapter(),
                regression_gate={"max_broken": 0},
            )
            self.assertEqual("c0000", result.best_candidate_id)
            self.assertNotIn("c0001", result.frontier_candidate_ids)
            manifest = json.loads((run_dir / "candidates" / "c0001" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual("regression-violation", manifest["outcome"])
            self.assertFalse(manifest["regression_gate_passed"])
            self.assertIn("max_broken=0", manifest["outcome_summary"])
            # Transfer metrics are still recorded for rejected candidates.
            self.assertEqual(1, manifest["search_transfer"]["broken_count"])

            summary = summarize_run(run_dir)
            self.assertEqual(1, summary["regression_violation_candidate_count"])
            self.assertTrue(summary["regression_gate"]["enabled"])
            self.assertEqual(0, summary["regression_gate"]["max_broken"])

    def test_gate_min_margin(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            result, _ = _run(Path(tmpdir), "gate-margin", TaskDomainAdapter(), regression_gate={"min_margin": 2})
            self.assertEqual("c0000", result.best_candidate_id)

    def test_gate_without_task_results(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            result, run_dir = _run(root, "gate-skip", TaskDomainAdapter(report_tasks=False), regression_gate=True)
            self.assertEqual("c0001", result.best_candidate_id)
            manifest = json.loads((run_dir / "candidates" / "c0001" / "manifest.json").read_text(encoding="utf-8"))
            self.assertIn("skipped", manifest["regression_gate_summary"])

            result, _ = _run(
                root,
                "gate-require",
                TaskDomainAdapter(report_tasks=False),
                regression_gate={"require_task_results": True},
            )
            self.assertEqual("c0000", result.best_candidate_id)


class RegressionGateConfigPlumbingTests(unittest.TestCase):
    def test_coding_tool_project_reads_regression_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            (project / "tasks.json").write_text("[]", encoding="utf-8")
            (project / "metaharness.json").write_text(
                json.dumps({"objective": "x", "regression_gate": {"max_broken": 0}}),
                encoding="utf-8",
            )
            loaded = load_coding_tool_project(project)
            self.assertEqual({"max_broken": 0}, loaded.regression_gate)

            (project / "metaharness.json").write_text(json.dumps({"objective": "x"}), encoding="utf-8")
            self.assertIsNone(load_coding_tool_project(project).regression_gate)

    def test_cli_compare_json_includes_transfer(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            _, run_dir = _run(Path(tmpdir), "cli-compare", TaskDomainAdapter())
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = cli_main(["compare", str(run_dir), "--json"])
            self.assertEqual(0, code)
            data = json.loads(buffer.getvalue())
            self.assertEqual(1, data[0]["best_search_transfer"]["broken_count"])

            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                cli_main(["inspect", str(run_dir)])
            self.assertIn("search_transfer: fixed=2 broken=1 net=1", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
