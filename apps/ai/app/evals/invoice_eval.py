import re
from collections import Counter
from dataclasses import dataclass
from statistics import median

from app.evals.stats import wilson_interval


CATEGORIES = (
    "invalid_schema", "correct_clean", "correct_review", "incorrect_review", "silent_error",
)
_FIELD_INDEX = re.compile(r"\[\d+\]")


@dataclass
class InvoiceRecord:
    model: str
    invoice_id: str
    variant: dict[str, bool]
    schema_valid: bool
    decision_errors: list[str]
    informational_errors: list[str]
    check_problems: list[str]
    duration_s: float | None
    eval_count: int | None


def decision_fields_correct(record: InvoiceRecord) -> bool:
    return record.schema_valid and not record.decision_errors


def classify(record: InvoiceRecord) -> str:
    """Classify using decision errors and review signals, ignoring informational errors.

    Invalid or untrusted extractions always require review, even if no checks ran.
    PDF warnings belong in check_problems and also count as review signals.
    """
    if not record.schema_valid:
        return "invalid_schema"
    if decision_fields_correct(record):
        return "correct_review" if record.check_problems else "correct_clean"
    return "incorrect_review" if record.check_problems else "silent_error"


def _metric(k: int, n: int) -> dict:
    return {"k": k, "n": n, "rate": k / n, "wilson_95": wilson_interval(k, n)}


def summarize(records: list[InvoiceRecord]) -> dict:
    """Summarize one model; all records remain in accuracy/review denominators.

    Timing and token statistics exclude None values. Field counts combine line indices; records retain
    detailed paths. Variant flags are boolean and present in every record.
    Catch rate considers only incorrect schema-valid extractions. Metrics with an
    empty denominator (catch rate or a variant group) are None.
    """
    if not records:
        raise ValueError("At least one invoice record is required")
    if len({record.model for record in records}) != 1:
        raise ValueError("summarize requires records for exactly one model")

    n = len(records)
    categories = Counter(classify(record) for record in records)
    incorrect_count = categories["incorrect_review"] + categories["silent_error"]
    durations = [record.duration_s for record in records if record.duration_s is not None]
    token_counts = [record.eval_count for record in records if record.eval_count is not None]
    field_errors = Counter(
        _FIELD_INDEX.sub("[]", field)
        for record in records if record.schema_valid for field in record.decision_errors
    )
    informational_errors = Counter(
        _FIELD_INDEX.sub("[]", field)
        for record in records if record.schema_valid for field in record.informational_errors
    )
    by_variant = {}
    for flag in sorted(records[0].variant):
        by_variant[flag] = {}
        for value, label in ((True, "true"), (False, "false")):
            group = [record for record in records if record.variant[flag] is value]
            by_variant[flag][label] = (
                _metric(sum(decision_fields_correct(record) for record in group), len(group))
                if group else None
            )

    return {
        "model": records[0].model,
        "n": n,
        "schema_valid": _metric(sum(record.schema_valid for record in records), n),
        "all_decision_fields_correct": _metric(sum(decision_fields_correct(record) for record in records), n),
        "needs_review": _metric(
            categories["invalid_schema"] + categories["correct_review"] + categories["incorrect_review"], n
        ),
        "silent_error": _metric(categories["silent_error"], n),
        "catch_rate": (
            _metric(categories["incorrect_review"], incorrect_count) if incorrect_count else None
        ),
        "duration_s": {
            "n": len(durations),
            "median": median(durations) if durations else None,
            "max": max(durations) if durations else None,
        },
        "eval_count": {
            "n": len(token_counts),
            "median": median(token_counts) if token_counts else None,
            "max": max(token_counts) if token_counts else None,
        },
        "categories": {name: categories[name] for name in CATEGORIES},
        "field_errors": dict(sorted(field_errors.items())),
        "informational_field_errors": dict(sorted(informational_errors.items())),
        "all_correct_by_variant": by_variant,
    }
