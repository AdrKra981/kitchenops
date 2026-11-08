import json
import subprocess
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.evals.stats import wilson_interval
from app.evals.invoice_eval import classify, decision_fields_correct
from app.invoices.llm import ExtractionError, ExtractionResult, ExtractionUnavailable
from app.invoices.schema import InvoiceExtraction, InvoiceLine
from scripts import eval_invoice_extraction as evaluation


@pytest.fixture
def case(tmp_path, monkeypatch):
    truth = InvoiceExtraction(
        supplier_name="Atlantic Sea Foods", supplier_vat_number="IE12345678",
        invoice_number="INV-001", issue_date=date(2026, 3, 15), due_date=None,
        currency="EUR", net_total=Decimal("44"), vat_total=Decimal("0"), gross_total=Decimal("44"),
        lines=[InvoiceLine(
            description="Salmon", quantity=Decimal("2"), unit="kg", unit_price=Decimal("22"),
            line_total=Decimal("44"), vat_rate=None,
        )],
    )
    monkeypatch.setattr(
        evaluation, "extract_visible_text", lambda path: ("IE12345678 INV-001 Salmon", [])
    )
    monkeypatch.setattr(evaluation, "get_settings", lambda: SimpleNamespace(ollama_num_ctx=8192))
    monkeypatch.setattr(evaluation, "git_metadata", lambda: {"git_commit": "abc123", "dirty": True})
    return evaluation.InvoiceCase(tmp_path / "invoice-001.pdf", truth, {"missing_currency": False})


def wrong_but_consistent(truth):
    predicted = truth.model_copy(deep=True)
    predicted.lines[0].quantity = Decimal("3")
    predicted.lines[0].line_total = Decimal("66")
    predicted.net_total = predicted.gross_total = Decimal("66")
    return predicted


def test_correct_extraction_passes_metrics(case, monkeypatch):
    monkeypatch.setattr(evaluation, "extract_invoice", lambda text, model: ExtractionResult(case.truth, 2.5, 128, 64))

    record = evaluation.evaluate_case(case, "test-model")

    assert record.schema_valid is True
    assert decision_fields_correct(record) is True
    assert record.decision_errors == []
    assert record.informational_errors == []
    assert record.check_problems == []
    assert classify(record) == "correct_clean"
    assert record.duration_s == 2.5
    assert record.eval_count == 64


def test_detected_error_goes_to_review(case, monkeypatch):
    predicted = case.truth.model_copy(update={"invoice_number": "FABRICATED"})
    monkeypatch.setattr(evaluation, "extract_invoice", lambda text, model: ExtractionResult(predicted, 1, 10, 64))

    record = evaluation.evaluate_case(case, "test-model")

    assert record.decision_errors == ["invoice_number"]
    assert record.check_problems
    assert classify(record) == "incorrect_review"


@pytest.mark.parametrize("pdf_warning", [False, True])
def test_silent_error_requires_no_validation_or_pdf_warning(case, monkeypatch, pdf_warning):
    predicted = wrong_but_consistent(case.truth)
    monkeypatch.setattr(evaluation, "extract_invoice", lambda text, model: ExtractionResult(predicted, 1, 10, 64))
    if pdf_warning:
        monkeypatch.setattr(evaluation, "extract_visible_text", lambda path: (
            "IE12345678 INV-001 Salmon", ["page 1: 6 chars dropped (white text)"],
        ))

    record = evaluation.evaluate_case(case, "test-model")

    assert decision_fields_correct(record) is False
    assert record.decision_errors
    assert bool(record.check_problems) is pdf_warning
    assert classify(record) == ("incorrect_review" if pdf_warning else "silent_error")


def test_informational_error_is_excluded_from_main_metrics(case, monkeypatch):
    predicted = case.truth.model_copy(update={"supplier_name": "Other Supplier"})
    monkeypatch.setattr(evaluation, "extract_invoice", lambda text, model: ExtractionResult(predicted, 1, 10, 64))

    record = evaluation.evaluate_case(case, "test-model")

    assert record.informational_errors == ["supplier_name"]
    assert decision_fields_correct(record) is True
    assert classify(record) == "correct_clean"


def test_untrusted_extraction_is_a_failure_but_not_a_silent_error(case, monkeypatch):
    def fail(text, model):
        raise ExtractionError("Invalid invoice JSON")
    monkeypatch.setattr(evaluation, "extract_invoice", fail)

    record = evaluation.evaluate_case(case, "test-model")

    assert record.schema_valid is False
    assert decision_fields_correct(record) is False
    assert record.decision_errors == []
    assert record.check_problems == ["ExtractionError: Invalid invoice JSON"]
    assert record.duration_s is None
    assert record.eval_count is None
    assert classify(record) == "invalid_schema"


def test_model_warmup_is_excluded_and_metrics_use_all_invoices(case, monkeypatch, tmp_path):
    calls = []
    def extract(text, model):
        calls.append(model)
        if len(calls) == 1:
            raise ExtractionError("Untrusted warm-up")
        if len(calls) == 2:
            return ExtractionResult(case.truth, 2, 10, 64)
        raise ExtractionError("Invalid JSON")
    monkeypatch.setattr(evaluation, "extract_invoice", extract)
    path = tmp_path / "results.json"

    report = evaluation.run_model([case, case], "test-model", path, "2026-11-08T12:00:00Z")

    assert calls == ["test-model"] * 3
    assert report["status"] == "complete"
    assert len(report["results"]) == 2
    for name in ("schema_valid", "all_decision_fields_correct"):
        assert report["summary"][name] == {
            "k": 1, "n": 2, "rate": 0.5, "wilson_95": wilson_interval(1, 2),
        }
    assert report["summary"]["silent_error"]["k"] == 0
    assert report["summary"]["silent_error"]["n"] == 2
    assert report["summary"]["eval_count"] == {"n": 1, "median": 64, "max": 64}
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["status"] == "complete"
    assert saved["git_commit"] == "abc123"
    assert saved["dirty"] is True
    assert saved["results"][0]["eval_count"] == 64
    assert saved["results"][1]["eval_count"] is None
    assert len(saved["results"]) == 2


def test_outage_aborts_all_models_and_saves_partial_run(case, monkeypatch, tmp_path):
    calls = []
    def extract(text, model):
        calls.append(model)
        if len(calls) == 3:
            raise ExtractionUnavailable("Ollama unavailable")
        return ExtractionResult(case.truth, 1, 10, 64)
    monkeypatch.setattr(evaluation, "extract_invoice", extract)
    monkeypatch.setattr(evaluation, "load_cases", lambda path: [case, case])
    monkeypatch.setattr(evaluation, "OUTPUT_DIR", tmp_path)

    assert evaluation.main(["--models", "first:model", "second:model"]) == 2

    assert calls == ["first:model"] * 3
    paths = list(tmp_path.glob("*.json"))
    assert len(paths) == 1
    report = json.loads(paths[0].read_text(encoding="utf-8"))
    assert report["status"] == "interrupted"
    assert report["summary"] is None
    assert len(report["results"]) == 1
    assert report["expected_count"] == 2


@pytest.mark.parametrize(
    ("models", "fixed", "broken", "mean_diff"),
    [(["worse", "better"], 2, 0, 1), (["better", "worse"], 0, 2, -1)],
)
def test_paired_comparison_uses_the_same_invoices(
    case, monkeypatch, tmp_path, capsys, models, fixed, broken, mean_diff
):
    calls = []
    def extract(text, model):
        calls.append(model)
        predicted = case.truth if model == "better" else wrong_but_consistent(case.truth)
        return ExtractionResult(predicted, 1, 10, 64)
    monkeypatch.setattr(evaluation, "extract_invoice", extract)
    monkeypatch.setattr(evaluation, "load_cases", lambda path: [case, case])
    monkeypatch.setattr(evaluation, "OUTPUT_DIR", tmp_path)

    assert evaluation.main(["--models", *models]) == 0

    assert calls == [models[0]] * 3 + [models[1]] * 3
    assert (
        f"{models[1]} minus {models[0]} (paired, n=2): {100 * mean_diff:+.1f} pp"
        in capsys.readouterr().out
    )
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in tmp_path.glob("*.json")]
    assert len(reports) == 2
    for report in reports:
        comparison = report["paired_comparisons"][0]
        assert comparison["n"] == 2
        assert comparison["fixed"] == fixed
        assert comparison["broken"] == broken
        assert comparison["mean_diff"] == mean_diff
        assert comparison["second_model"] == models[1]
        assert comparison["direction"] == "second_minus_first"
    worse = next(report for report in reports if report["model"] == "worse")
    assert worse["summary"]["silent_error"]["k"] == 2


def test_truth_files_are_validated_before_extraction(case, tmp_path):
    path = tmp_path / "invoice-001.json"
    case.path.write_bytes(b"%PDF-1.7")
    data = {"truth": case.truth.model_dump(mode="json"), "variant": case.variant}
    path.write_text(json.dumps(data), encoding="utf-8")

    loaded = evaluation.load_cases(tmp_path)
    assert loaded == [case]

    del data["truth"]["invoice_number"]
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValidationError):
        evaluation.load_cases(tmp_path)


@pytest.mark.parametrize("status, dirty", [("", False), (" M app/invoices/llm.py\n", True)])
def test_git_metadata_records_commit_and_worktree_state(monkeypatch, status, dirty):
    commands = []
    def run(command, **kwargs):
        commands.append(command)
        assert kwargs["cwd"] == evaluation.AI_DIR
        assert kwargs["check"] is True
        assert kwargs["capture_output"] is True
        assert kwargs["text"] is True
        return SimpleNamespace(stdout="abc123\n" if command[1] == "rev-parse" else status)
    monkeypatch.setattr(evaluation.subprocess, "run", run)

    assert evaluation.git_metadata() == {"git_commit": "abc123", "dirty": dirty}
    assert commands == [["git", "rev-parse", "HEAD"], ["git", "status", "--porcelain"]]


@pytest.mark.parametrize(
    "failure",
    [FileNotFoundError("git missing"), subprocess.CalledProcessError(128, ["git"])],
)
def test_git_metadata_is_unknown_on_failure(monkeypatch, failure):
    def fail(*args, **kwargs):
        raise failure
    monkeypatch.setattr(evaluation.subprocess, "run", fail)

    assert evaluation.git_metadata() == {"git_commit": None, "dirty": None}
