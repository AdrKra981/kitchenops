import json
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.evals.stats import wilson_interval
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
    return evaluation.InvoiceCase(tmp_path / "invoice-001.pdf", truth, {"missing_currency": False})


def wrong_but_consistent(truth):
    predicted = truth.model_copy(deep=True)
    predicted.lines[0].quantity = Decimal("3")
    predicted.lines[0].line_total = Decimal("66")
    predicted.net_total = predicted.gross_total = Decimal("66")
    return predicted


def test_correct_extraction_passes_metrics(case, monkeypatch):
    monkeypatch.setattr(evaluation, "extract_invoice", lambda text, model: ExtractionResult(case.truth, 2.5, 128))

    record = evaluation.evaluate_case(case, "test-model")

    assert record["schema_valid"] is True
    assert record["all_decision_fields_correct"] is True
    assert record["incorrect_fields"] == []
    assert record["informational_errors"] == []
    assert record["validation_flagged"] is False
    assert record["needs_review"] is False
    assert record["silent_error"] is False
    assert record["model_duration_s"] == 2.5
    assert record["prompt_tokens"] == 128
    assert record["duration_s"] >= 0


def test_detected_error_goes_to_review(case, monkeypatch):
    predicted = case.truth.model_copy(update={"invoice_number": "FABRICATED"})
    monkeypatch.setattr(evaluation, "extract_invoice", lambda text, model: ExtractionResult(predicted, 1, 10))

    record = evaluation.evaluate_case(case, "test-model")

    assert record["incorrect_fields"] == ["invoice_number"]
    assert record["validation_flagged"] is True
    assert record["needs_review"] is True
    assert record["silent_error"] is False


@pytest.mark.parametrize("pdf_warning", [False, True])
def test_silent_error_requires_no_validation_or_pdf_warning(case, monkeypatch, pdf_warning):
    predicted = wrong_but_consistent(case.truth)
    monkeypatch.setattr(evaluation, "extract_invoice", lambda text, model: ExtractionResult(predicted, 1, 10))
    if pdf_warning:
        monkeypatch.setattr(evaluation, "extract_visible_text", lambda path: (
            "IE12345678 INV-001 Salmon", ["page 1: 6 chars dropped (white text)"],
        ))

    record = evaluation.evaluate_case(case, "test-model")

    assert record["all_decision_fields_correct"] is False
    assert record["incorrect_fields"]
    assert record["validation_flagged"] is False
    assert record["needs_review"] is pdf_warning
    assert record["silent_error"] is (not pdf_warning)


def test_informational_error_is_excluded_from_main_metrics(case, monkeypatch):
    predicted = case.truth.model_copy(update={"supplier_name": "Other Supplier"})
    monkeypatch.setattr(evaluation, "extract_invoice", lambda text, model: ExtractionResult(predicted, 1, 10))

    record = evaluation.evaluate_case(case, "test-model")

    assert record["informational_errors"] == ["supplier_name"]
    assert record["all_decision_fields_correct"] is True
    assert record["silent_error"] is False


def test_untrusted_extraction_is_a_failure_but_not_a_silent_error(case, monkeypatch):
    def fail(text, model):
        raise ExtractionError("Invalid invoice JSON")
    monkeypatch.setattr(evaluation, "extract_invoice", fail)

    record = evaluation.evaluate_case(case, "test-model")

    assert record["schema_valid"] is False
    assert record["all_decision_fields_correct"] is False
    assert record["incorrect_fields"] is None
    assert record["checks"] is None
    assert record["validation_flagged"] is None
    assert record["needs_review"] is True
    assert record["silent_error"] is False


def test_model_warmup_is_excluded_and_metrics_use_all_invoices(case, monkeypatch, tmp_path):
    calls = []
    def extract(text, model):
        calls.append(model)
        if len(calls) == 1:
            raise ExtractionError("Untrusted warm-up")
        if len(calls) == 2:
            return ExtractionResult(case.truth, 2, 10)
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
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["status"] == "complete"
    assert len(saved["results"]) == 2


def test_outage_aborts_all_models_and_saves_partial_run(case, monkeypatch, tmp_path):
    calls = []
    def extract(text, model):
        calls.append(model)
        if len(calls) == 3:
            raise ExtractionUnavailable("Ollama unavailable")
        return ExtractionResult(case.truth, 1, 10)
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


def test_paired_comparison_uses_the_same_invoices(case, monkeypatch, tmp_path):
    calls = []
    def extract(text, model):
        calls.append(model)
        predicted = case.truth if model == "better" else wrong_but_consistent(case.truth)
        return ExtractionResult(predicted, 1, 10)
    monkeypatch.setattr(evaluation, "extract_invoice", extract)
    monkeypatch.setattr(evaluation, "load_cases", lambda path: [case, case])
    monkeypatch.setattr(evaluation, "OUTPUT_DIR", tmp_path)

    assert evaluation.main(["--models", "worse", "better"]) == 0

    assert calls == ["worse"] * 3 + ["better"] * 3
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in tmp_path.glob("*.json")]
    assert len(reports) == 2
    for report in reports:
        comparison = report["paired_comparisons"][0]
        assert comparison["n"] == 2
        assert comparison["fixed"] == 2
        assert comparison["broken"] == 0
        assert comparison["mean_diff"] == 1
        assert comparison["second_model"] == "better"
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
