"""Run from apps/ai: uv run python -m scripts.eval_invoice_extraction --models MODEL ..."""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from statistics import median
from time import perf_counter

from app.config import get_settings
from app.evals.invoice_compare import compare_informational_fields, compare_invoice
from app.evals.stats import paired_difference, wilson_interval
from app.invoices.llm import ExtractionError, ExtractionUnavailable, extract_invoice
from app.invoices.pdf_text import extract_visible_text
from app.invoices.schema import InvoiceExtraction
from app.invoices.validation import (
    check_grounding,
    check_internal_consistency,
    check_required_fields,
)


AI_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = AI_DIR.parents[1] / "data-gen" / "src" / "output" / "invoices"
OUTPUT_DIR = AI_DIR / "eval-results"


@dataclass
class InvoiceCase:
    path: Path
    truth: InvoiceExtraction
    variant: dict[str, bool]


def load_cases(data_dir: Path) -> list[InvoiceCase]:
    """Validate every truth file and PDF path before making any model requests."""
    cases = []
    for path in sorted(data_dir.glob("invoice-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        truth = InvoiceExtraction.model_validate(data["truth"])
        pdf_path = path.with_suffix(".pdf")
        if not pdf_path.is_file():
            raise FileNotFoundError(pdf_path)
        cases.append(InvoiceCase(pdf_path, truth, data["variant"]))
    if not cases:
        raise ValueError(f"No invoice truth files found in {data_dir}")
    return cases


def evaluate_case(case: InvoiceCase, model: str) -> dict:
    """Measure the complete pipeline; infrastructure failures propagate unchanged."""
    started = perf_counter()
    text, pdf_warnings = extract_visible_text(case.path)
    result = None
    extraction_error = None
    incorrect_fields = None
    informational_errors = None
    checks = None
    try:
        result = extract_invoice(text, model=model)
    except ExtractionError as exc:
        extraction_error = str(exc)

    if result is not None:
        incorrect_fields = compare_invoice(case.truth, result.invoice)
        informational_errors = compare_informational_fields(case.truth, result.invoice)
        checks = {
            "check_required_fields": check_required_fields(result.invoice),
            "check_grounding": check_grounding(result.invoice, text),
            "check_internal_consistency": check_internal_consistency(result.invoice),
        }
    validation_flagged = None if checks is None else any(checks.values())
    # PDF warnings also trigger review; an untrusted extraction is never a silent error.
    needs_review = result is None or bool(pdf_warnings) or bool(validation_flagged)
    return {
        "model": model,
        "file": case.path.name,
        "variant": case.variant,
        "schema_valid": result is not None,
        "extraction_error": extraction_error,
        "incorrect_fields": incorrect_fields,
        "informational_errors": informational_errors,
        "all_decision_fields_correct": result is not None and not incorrect_fields,
        "checks": checks,
        "validation_flagged": validation_flagged,
        "pdf_warnings": pdf_warnings,
        "needs_review": needs_review,
        "silent_error": bool(incorrect_fields) and not needs_review,
        "duration_s": perf_counter() - started,
        "model_duration_s": None if result is None else result.duration_s,
        "prompt_tokens": None if result is None else result.prompt_tokens,
    }


def summarize(results: list[dict]) -> dict:
    """Use all attempted invoices as denominators, including rejected extractions."""
    n = len(results)
    metrics = {}
    for name in ("schema_valid", "all_decision_fields_correct", "silent_error"):
        k = sum(record[name] for record in results)
        metrics[name] = {"k": k, "n": n, "rate": k / n, "wilson_95": wilson_interval(k, n)}
    durations = [record["duration_s"] for record in results]
    metrics["duration_s"] = {"median": median(durations), "max": max(durations)}
    return metrics


def save_report(path: Path, report: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def run_model(cases: list[InvoiceCase], model: str, path: Path, started_at: str) -> dict:
    settings = get_settings()  # Configuration errors must not become model failures.
    report = {
        "model": model,
        "started_at_utc": started_at,
        "data_dir": str(cases[0].path.parent),
        "expected_count": len(cases),
        "ollama_num_ctx": settings.ollama_num_ctx,
        "status": "running",
        "schema_metric": "Validated and trusted extraction; ExtractionError counts as failure",
        "timing": "Wall-clock PDF extraction, model request and checks; excludes warm-up",
        "results": [],
        "summary": None,
        "paired_comparisons": [],
    }
    try:
        warmup_text, _ = extract_visible_text(cases[0].path)
        try:
            extract_invoice(warmup_text, model=model)
        except ExtractionError:
            print(f"{model}: warm-up returned an untrusted result; excluded from metrics.")

        for index, case in enumerate(cases, start=1):
            report["results"].append(evaluate_case(case, model))
            save_report(path, report)
            print(f"{model}: {index}/{len(cases)} {case.path.name}", flush=True)
    except ExtractionUnavailable as exc:
        report["status"] = "interrupted"
        report["infrastructure_error"] = str(exc)
        save_report(path, report)
        raise

    report["status"] = "complete"
    report["summary"] = summarize(report["results"])
    save_report(path, report)
    return report


def print_summary(report: dict) -> None:
    print(f"\n{report['model']}")
    for name in ("schema_valid", "all_decision_fields_correct", "silent_error"):
        metric = report["summary"][name]
        lower, upper = metric["wilson_95"]
        print(
            f"  {name}: {metric['k']}/{metric['n']} ({metric['rate']:.1%}); "
            f"95% Wilson CI [{lower:.1%}, {upper:.1%}]"
        )
    timing = report["summary"]["duration_s"]
    print(f"  Pipeline time: median {timing['median']:.3f} s, max {timing['max']:.3f} s")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure invoice extraction against PDF ground truth.")
    parser.add_argument("--models", nargs="+", required=True, help="Ollama model names to compare.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args(argv)
    if any(not model.strip() for model in args.models):
        parser.error("Model names must not be empty")
    models = [model.strip() for model in args.models]
    labels = [re.sub(r"[^A-Za-z0-9._-]", "_", model) for model in models]
    if len(set(labels)) != len(labels):
        parser.error("Models must have distinct names and output filenames")
    cases = load_cases(args.data_dir.resolve())
    if len(models) > 1 and len(cases) < 2:
        parser.error("Paired comparisons require at least two invoices")

    started = datetime.now(timezone.utc)
    stamp = started.strftime("%Y-%m-%dT%H-%M-%S-%fZ")
    reports = []
    paths = []
    try:
        for model, label in zip(models, labels, strict=True):
            path = OUTPUT_DIR / f"{stamp}-{label}.json"
            report = run_model(cases, model, path, started.isoformat())
            reports.append(report)
            paths.append(path)
            print_summary(report)
    except ExtractionUnavailable as exc:
        print(f"Evaluation aborted: infrastructure unavailable ({exc}). No further models run.", file=sys.stderr)
        return 2

    for first, second in combinations(reports, 2):
        difference = paired_difference(
            [row["all_decision_fields_correct"] for row in first["results"]],
            [row["all_decision_fields_correct"] for row in second["results"]],
        )
        comparison = {
            "first_model": first["model"],
            "second_model": second["model"],
            "n": len(cases),
            **difference,
            "ci_method": "Paired normal approximation; may collapse for constant differences",
        }
        first["paired_comparisons"].append(comparison)
        second["paired_comparisons"].append(comparison)
        lower, upper = difference["ci"]
        print(
            f"\n{second['model']} minus {first['model']} (paired, n={len(cases)}): "
            f"{100 * difference['mean_diff']:+.1f} pp; "
            f"fixed {difference['fixed']}, broken {difference['broken']}; "
            f"approximate 95% CI [{100 * lower:+.1f}, {100 * upper:+.1f}] pp"
        )
    if len(reports) > 1:
        print("Paired normal CIs can collapse for constant differences; interpret small samples cautiously.")
    for path, report in zip(paths, reports, strict=True):
        save_report(path, report)
        print(f"Results: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
