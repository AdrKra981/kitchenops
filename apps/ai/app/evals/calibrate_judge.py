"""Compare the faithfulness judge with human labels (ADR-016): confusion matrix, TPR, TNR and disagreements.

Run: uv run python -m app.evals.calibrate_judge
Every label is used, so the result is a development measurement while the judge prompt is being tuned,
not a held-out score.
"""
import argparse
import json
import time
from pathlib import Path

from app.evals.judge import JUDGE_MODEL, judge_answer
from app.evals.stats import wilson_interval

DATA = Path(__file__).parent / "data"
VERDICTS = ("pass", "fail")


def load_cases(answers_path: Path, labels_path: Path) -> list[dict]:
    answers = json.loads(answers_path.read_text(encoding="utf-8"))
    if isinstance(answers, dict):
        answers = answers["answers"]
    by_id = {item["id"]: item for item in answers}

    cases = []
    for label in json.loads(labels_path.read_text(encoding="utf-8")):
        if label["verdict"] not in VERDICTS:
            raise ValueError(f"{label['id']}: verdict must be pass or fail")
        source = by_id[label["answer_id"]]
        cases.append({
            "id": label["id"],
            "human": label["verdict"],
            "human_reason": label["reason"],
            "question": source["question"],
            "chunks": source["chunks"],
            "answer": label.get("answer", source["answer"]),
        })
    return cases


def rate(label: str, hits: int, total: int) -> str:
    if total == 0:
        return f"{label}: no examples"
    low, high = wilson_interval(hits, total)
    return f"{label} = {hits}/{total} ({hits / total:.1%}) 95% Wilson CI [{low:.1%}, {high:.1%}]"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--answers", type=Path, default=DATA / "answers.json")
    parser.add_argument("--labels", type=Path, default=DATA / "faithfulness_labels.json")
    parser.add_argument("--results", type=Path, default=DATA / "judge_results.json")
    args = parser.parse_args()

    cases = load_cases(args.answers, args.labels)
    results = []
    started = time.perf_counter()
    for index, case in enumerate(cases, start=1):
        if index > 1 and index % 8 == 1:
            time.sleep(30)  # let the laptop GPU cool down between batches
        try:
            judged = judge_answer(case["chunks"], case["answer"], case["question"])
            verdict = judged.get("verdict")
            if verdict not in VERDICTS:
                raise ValueError(f"unexpected verdict {verdict!r}")
        except Exception as error:
            judged, verdict = {"reasoning": f"{type(error).__name__}: {error}"}, "error"
        results.append({"id": case["id"], "human": case["human"], "judge": verdict,
                        "judge_reasoning": judged.get("reasoning", ""), "human_reason": case["human_reason"]})
        print(f"{index:>2} {case['id']:<32} human={case['human']:<4} judge={verdict}", flush=True)
    elapsed = time.perf_counter() - started

    output = {"judge_model": JUDGE_MODEL, "results": results}
    args.results.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    human_pass = [r for r in results if r["human"] == "pass"]
    human_fail = [r for r in results if r["human"] == "fail"]
    tp = sum(r["judge"] == "pass" for r in human_pass)
    tn = sum(r["judge"] == "fail" for r in human_fail)
    errors = sum(r["judge"] == "error" for r in results)

    print()
    print("                 judge pass | judge fail")
    print(f"human pass (n={len(human_pass):>2}) {tp:>10} | {sum(r['judge'] == 'fail' for r in human_pass):>10}")
    print(f"human fail (n={len(human_fail):>2}) {sum(r['judge'] == 'pass' for r in human_fail):>10} | {tn:>10}")
    print()
    print(rate("TPR (good answers the judge accepts)", tp, len(human_pass)))
    print(rate("TNR (bad answers the judge catches)", tn, len(human_fail)))
    if errors:
        print(f"Judge errors: {errors} (counted as disagreement)")
    print(f"Time: {elapsed:.1f} s, {elapsed / len(results):.1f} s per answer")

    disagreements = [r for r in results if r["judge"] != r["human"]]
    if disagreements:
        print("\nDisagreements:")
        for r in disagreements:
            print(f"- {r['id']}: human {r['human']}, judge {r['judge']}")
            print(f"    human: {r['human_reason']}")
            print(f"    judge: {r['judge_reasoning']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
