import pytest

from app.evals.invoice_eval import InvoiceRecord, classify, summarize
from app.evals.stats import wilson_interval


def make_record(**changes):
    values = {
        "model": "test-model",
        "invoice_id": "invoice-001",
        "variant": {"narrow_description": False},
        "schema_valid": True,
        "decision_errors": [],
        "informational_errors": [],
        "check_problems": [],
        "duration_s": 1.0,
        "eval_count": 100,
    }
    return InvoiceRecord(**(values | changes))


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"schema_valid": False}, "invalid_schema"),
        ({"informational_errors": ["supplier_name"]}, "correct_clean"),
        ({"check_problems": ["Missing currency"]}, "correct_review"),
        ({"decision_errors": ["net_total"], "check_problems": ["Total mismatch"]}, "incorrect_review"),
        ({"decision_errors": ["net_total"]}, "silent_error"),
    ],
)
def test_classify_each_category(changes, expected):
    assert classify(make_record(**changes)) == expected


def test_summarize_counts_metrics_fields_variants_and_times():
    records = [
        make_record(invoice_id="001", schema_valid=False, duration_s=None, eval_count=None,
                    variant={"narrow_description": True}),
        make_record(invoice_id="002", informational_errors=["supplier_name", "lines[0].vat_rate"], duration_s=1.0, eval_count=100),
        make_record(invoice_id="003", check_problems=["Missing currency"], duration_s=3.0, eval_count=200,
                    variant={"narrow_description": True}),
        make_record(invoice_id="004", decision_errors=["net_total", "lines[1].unit_price", "lines[6].unit_price"],
                    informational_errors=["lines[3].vat_rate"],
                    check_problems=["Total mismatch"], duration_s=5.0, eval_count=300,
                    variant={"narrow_description": True}),
        make_record(invoice_id="005", decision_errors=["net_total", "lines[0].unit_price"], duration_s=7.0, eval_count=400),
    ]

    summary = summarize(records)

    assert summary["model"] == "test-model"
    assert summary["n"] == 5
    for name, k in (
        ("schema_valid", 4), ("all_decision_fields_correct", 2),
        ("needs_review", 3), ("silent_error", 1),
    ):
        metric = summary[name]
        assert metric["k"] == k
        assert metric["n"] == 5
        assert metric["rate"] == k / 5
        assert metric["wilson_95"] == pytest.approx(wilson_interval(k, 5))
    assert summary["categories"] == {
        "invalid_schema": 1, "correct_clean": 1, "correct_review": 1,
        "incorrect_review": 1, "silent_error": 1,
    }
    assert summary["duration_s"] == {"n": 4, "median": 4.0, "max": 7.0}
    assert summary["eval_count"] == {"n": 4, "median": 250.0, "max": 400}
    assert summary["catch_rate"] == {
        "k": 1, "n": 2, "rate": 0.5, "wilson_95": wilson_interval(1, 2),
    }
    assert summary["field_errors"] == {"net_total": 2, "lines[].unit_price": 3}
    assert summary["informational_field_errors"] == {"supplier_name": 1, "lines[].vat_rate": 2}
    assert records[3].decision_errors == ["net_total", "lines[1].unit_price", "lines[6].unit_price"]
    groups = summary["all_correct_by_variant"]["narrow_description"]
    assert groups["true"]["k"] == 1
    assert groups["true"]["n"] == 3
    assert groups["false"]["k"] == 1
    assert groups["false"]["n"] == 2


def test_catch_rate_is_none_without_incorrect_schema_valid_extractions():
    records = [
        make_record(),
        make_record(schema_valid=False, check_problems=["Invalid JSON"]),
        make_record(check_problems=["Missing currency"]),
    ]

    summary = summarize(records)

    assert summary["catch_rate"] is None
    assert summary["all_correct_by_variant"]["narrow_description"]["true"] is None


@pytest.mark.parametrize(
    ("duration", "expected"),
    [
        (None, {"n": 0, "median": None, "max": None}),
        (0.0, {"n": 1, "median": 0.0, "max": 0.0}),
    ],
)
def test_summarize_handles_missing_and_zero_durations(duration, expected):
    records = [make_record(duration_s=None), make_record(duration_s=duration)]

    assert summarize(records)["duration_s"] == expected


@pytest.mark.parametrize(
    ("count", "expected"),
    [(None, {"n": 0, "median": None, "max": None}), (0, {"n": 1, "median": 0, "max": 0})],
)
def test_summarize_handles_missing_and_zero_generated_token_counts(count, expected):
    records = [make_record(eval_count=None), make_record(eval_count=count)]

    assert summarize(records)["eval_count"] == expected


def test_summarize_rejects_empty_sample():
    with pytest.raises(ValueError, match="At least one invoice"):
        summarize([])


def test_summarize_rejects_mixed_models():
    with pytest.raises(ValueError, match="exactly one model"):
        summarize([make_record(model="first"), make_record(model="second")])
