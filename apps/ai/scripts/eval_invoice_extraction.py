"""Run from apps/ai: uv run python -m scripts.eval_invoice_extraction --models MODEL ..."""

import argparse
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

from app.config import get_settings
from app.evals.invoice_compare import compare_informational_fields, compare_invoice
from app.evals.invoice_eval import InvoiceRecord, decision_fields_correct, summarize
from app.evals.stats import paired_difference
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


def git_metadata() -> dict[str, str | bool | None]:
    """Return provenance; an unavailable Git state is unknown, never assumed clean."""
    metadata: dict[str, str | bool | None] = {"git_commit": None, "dirty": None}
    for field, arguments in (
        ("git_commit", ["rev-parse", "HEAD"]),
        ("dirty", ["status", "--porcelain"]),
    ):
        try:
            result = subprocess.run(
                ["git", *arguments], cwd=AI_DIR, capture_output=True, text=True,
                check=True, timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        output = result.stdout.strip()
        metadata[field] = (output or None) if field == "git_commit" else bool(output)
    return metadata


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


def evaluate_case(case: InvoiceCase, model: str) -> InvoiceRecord:
    """Run the pipeline and collect evidence; infrastructure failures propagate."""
    text, pdf_warnings = extract_visible_text(case.path)
    check_problems = [f"PDF: {warning}" for warning in pdf_warnings]
    try:
        result = extract_invoice(text, model=model)
    except ExtractionError as exc:
        return InvoiceRecord(
            model=model, invoice_id=case.path.stem, variant=case.variant, schema_valid=False,
            decision_errors=[], informational_errors=[],
            check_problems=[*check_problems, f"ExtractionError: {exc}"], duration_s=None, eval_count=None,
        )

    check_problems.extend(check_required_fields(result.invoice))
    check_problems.extend(check_grounding(result.invoice, text))
    check_problems.extend(check_internal_consistency(result.invoice))
    return InvoiceRecord(
        model=model,
        invoice_id=case.path.stem,
        variant=case.variant,
        schema_valid=True,
        decision_errors=compare_invoice(case.truth, result.invoice),
        informational_errors=compare_informational_fields(case.truth, result.invoice),
        check_problems=check_problems,
        duration_s=result.duration_s,
        eval_count=result.eval_count,
    )


def save_report(path: Path, report: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def run_model(cases: list[InvoiceCase], model: str, path: Path, started_at: str) -> dict:
    settings = get_settings()  # Configuration errors must not become model failures.
    report = {
        "model": model,
        **git_metadata(),
        "started_at_utc": started_at,
        "data_dir": str(cases[0].path.parent),
        "expected_count": len(cases),
        "ollama_num_ctx": settings.ollama_num_ctx,
        "status": "running",
        "schema_metric": "Validated and trusted extraction; ExtractionError counts as failure",
        "timing": "Ollama total_duration in seconds; excludes warm-up and rejected extractions",
        "results": [],
        "summary": None,
        "paired_comparisons": [],
    }
    records: list[InvoiceRecord] = []
    try:
        warmup_text, _ = extract_visible_text(cases[0].path)
        try:
            extract_invoice(warmup_text, model=model)
        except ExtractionError:
            print(f"{model}: warm-up returned an untrusted result; excluded from metrics.")

        for index, case in enumerate(cases, start=1):
            record = evaluate_case(case, model)
            records.append(record)
            report["results"].append(asdict(record))
            save_report(path, report)
            print(f"{model}: {index}/{len(cases)} {case.path.name}", flush=True)
    except ExtractionUnavailable as exc:
        report["status"] = "interrupted"
        report["infrastructure_error"] = str(exc)
        save_report(path, report)
        raise

    report["status"] = "complete"
    report["summary"] = summarize(records)
    save_report(path, report)
    return report


def print_summary(report: dict) -> None:
    print(f"\n{report['model']}")
    for name in ("schema_valid", "all_decision_fields_correct", "needs_review", "silent_error", "catch_rate"):
        metric = report["summary"][name]
        if metric is None:
            print(f"  {name}: n/a (no incorrect schema-valid extractions)")
            continue
        lower, upper = metric["wilson_95"]
        print(
            f"  {name}: {metric['k']}/{metric['n']} ({metric['rate']:.1%}); "
            f"95% Wilson CI [{lower:.1%}, {upper:.1%}]"
        )
    timing = report["summary"]["duration_s"]
    if timing["n"]:
        print(f"  Model time (n={timing['n']}): median {timing['median']:.3f} s, max {timing['max']:.3f} s")
    else:
        print("  Model time: unavailable for rejected extractions")
    tokens = report["summary"]["eval_count"]
    if tokens["n"]:
        print(f"  Generated tokens (n={tokens['n']}): median {tokens['median']}, max {tokens['max']}")
    else:
        print("  Generated tokens: unavailable for rejected extractions")
    print(f"  Decision errors by field: {report['summary']['field_errors']}")
    print(f"  Informational errors by field: {report['summary']['informational_field_errors']}")
    for flag, groups in report["summary"]["all_correct_by_variant"].items():
        for value, metric in groups.items():
            if metric is None:
                print(f"  All correct ({flag}={value}): n/a (0 invoices)")
                continue
            print(f"  All correct ({flag}={value}): {metric['k']}/{metric['n']} ({metric['rate']:.1%})")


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
        first_records = [InvoiceRecord(**row) for row in first["results"]]
        second_records = [InvoiceRecord(**row) for row in second["results"]]
        if [record.invoice_id for record in first_records] != [record.invoice_id for record in second_records]:
            raise ValueError("Paired comparisons require the same invoice IDs in the same order")
        difference = paired_difference(
            [decision_fields_correct(record) for record in first_records],
            [decision_fields_correct(record) for record in second_records],
        )
        comparison = {
            "first_model": first["model"],
            "second_model": second["model"],
            "direction": "second_minus_first",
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
