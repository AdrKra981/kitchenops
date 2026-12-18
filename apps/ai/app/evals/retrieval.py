import argparse
import json
import math
import time
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from app.evals.stats import wilson_interval
from app.retrieval.fusion import reciprocal_rank_fusion


TENANT_A = UUID("00000000-0000-0000-0000-00000000000a")
FROZEN_PATH = Path(__file__).parent / "data" / "question_embeddings.json"
BASELINE_PATH = Path(__file__).parent / "data" / "retrieval_baseline.json"
RERANK_SECONDS: list[float] = []


@dataclass(frozen=True)
class GoldenQuestion:
    id: str
    question: str
    language: str
    source: str
    quotes: tuple[str, ...]


@dataclass(frozen=True)
class RetrievalResult:
    id: str
    language: str
    rank: int | None


def normalize(text: str) -> str:
    text = text.lower()
    text = text.replace("‘", "'").replace("’", "'")
    text = text.replace("“", '"').replace("”", '"')
    return " ".join(text.split())


def load_golden(
    path: Path = Path(__file__).parent / "data" / "retrieval_golden.json",
) -> list[GoldenQuestion]:
    with path.open(encoding="utf-8") as file:
        data = json.load(file)

    questions = []
    for index, item in enumerate(data, start=1):
        quotes = item.get("quotes")
        if not isinstance(quotes, list) or not quotes:
            raise ValueError(f"Question {index}: quotes must be a non-empty list")

        for position, quote in enumerate(quotes, start=1):
            if not isinstance(quote, str) or not quote.strip():
                raise ValueError(f"Question {index}: quote {position} must be a non-empty string")

        question = GoldenQuestion(
            id=item["id"],
            question=item["question"],
            language=item["language"],
            source=item["source"],
            quotes=tuple(quotes),
        )
        questions.append(question)
    return questions


def load_frozen_embeddings(questions: list[GoldenQuestion]) -> dict[str, list[float]]:
    from app.config import get_settings
    from app.embeddings import EMBEDDING_DIM

    hint = "run python -m app.evals.question_embeddings"
    if not FROZEN_PATH.is_file():
        raise FileNotFoundError(f"Missing {FROZEN_PATH.name}; {hint}")
    data = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))
    model = get_settings().ollama_embed_model
    if data.get("model") != model:
        raise ValueError(f"Frozen model {data.get('model')!r} does not match {model!r}; {hint}")

    by_text = {}
    for question in questions:
        vector = data["embeddings"].get(question.id)
        if vector is None:
            raise ValueError(f"Question {question.id} has no frozen embedding; {hint}")
        if (not isinstance(vector, list) or len(vector) != EMBEDDING_DIM
                or not all(type(x) in (float, int) and math.isfinite(x) for x in vector)):
            raise ValueError(f"Invalid frozen embedding for question {question.id}; {hint}")
        by_text[question.question] = vector
    return by_text


def is_hit(chunk_content: str, quotes: tuple[str, ...]) -> bool:
    content = normalize(chunk_content)
    for quote in quotes:
        if normalize(quote) in content:
            return True
    return False


def first_hit_rank(chunks: list[str], quotes: tuple[str, ...]) -> int | None:
    for rank, chunk in enumerate(chunks, start=1):
        if is_hit(chunk, quotes):
            return rank
    return None


def rank_search_results(question: GoldenQuestion, chunks: list[str]) -> int | None:
    if not chunks:
        raise RuntimeError(f"No search results for question {question.id}")
    return first_hit_rank(chunks, question.quotes)


def search_contents(question: str, mode: str) -> list[str]:
    from app.db import pool
    from app.embeddings import embed_query
    from app.retrieval.search import search_chunks, text_search, vector_search

    if mode == "chat":
        results = search_chunks(TENANT_A, question, limit=20)
        return [row["content"] for row in results]

    if mode not in ("text", "vector", "rrf", "rerank"):
        raise ValueError(f"Unknown search mode: {mode}")

    embedding = embed_query(question) if mode != "text" else None
    with pool.connection() as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(TENANT_A),))
            vector_ids = vector_search(conn, embedding, limit=20) if embedding is not None else []
            text_ids = text_search(conn, question, limit=20) if mode != "vector" else []
            if mode == "rrf":
                ranking = reciprocal_rank_fusion([vector_ids, text_ids])
                ids = [chunk_id for chunk_id, _ in ranking[:20]]
            else:
                ids = vector_ids + text_ids

            if not ids:
                return []

            rows = conn.execute(
                "SELECT id, content FROM v_document_chunks_search WHERE id = ANY(%s)",
                (ids,),
            ).fetchall()

    if mode == "rerank":
        from app.retrieval.rerank import rerank

        # ANY returns each matching row once, even if both searches found it.
        started = time.perf_counter()
        ranked = rerank(question, rows, limit=20)
        RERANK_SECONDS.append(time.perf_counter() - started)
        return [row["content"] for row in ranked]

    # Keep the original ranking regardless of the order returned by SQL.
    by_id = {row["id"]: row["content"] for row in rows}
    return [by_id[chunk_id] for chunk_id in ids]


def run_retrieval(
    questions: list[GoldenQuestion], mode: str = "chat"
) -> list[RetrievalResult]:

    scores = []
    for question in questions:
        chunks = search_contents(question.question, mode)
        rank = rank_search_results(question, chunks)
        scores.append(RetrievalResult(question.id, question.language, rank))
    return scores


def compare_with_baseline(
    baseline: dict[str, int | None], current: dict[str, int | None], k: int = 5
) -> tuple[list[str], list[str]]:
    """Return (broken, fixed): ids that left / entered the top k."""
    if type(k) is not int or k < 1:
        raise ValueError("k must be a positive integer")
    if baseline.keys() != current.keys():
        raise ValueError(
            f"Question IDs differ: missing from baseline {sorted(current.keys() - baseline.keys())}, "
            f"missing from current {sorted(baseline.keys() - current.keys())}"
        )

    def hits(ranks: dict[str, int | None]) -> set[str]:
        result = set()
        for question_id, rank in ranks.items():
            if rank is None:
                continue
            if type(rank) is not int or rank < 1:
                raise ValueError(f"Invalid rank for {question_id}: {rank!r}")
            if rank <= k:
                result.add(question_id)
        return result

    before, after = hits(baseline), hits(current)
    return sorted(before - after), sorted(after - before)


def print_summary(label: str, scores: list[RetrievalResult]) -> None:
    n = len(scores)
    if n == 0:
        print(f"{label}: no questions")
        return

    for limit in (5, 20):
        hits = 0
        for score in scores:
            if score.rank is not None and score.rank <= limit:
                hits += 1

        low, high = wilson_interval(hits, n)
        print(
            f"{label} recall@{limit} = {hits}/{n} ({hits / n:.1%}) "
            f"95% Wilson CI [{low:.1%}, {high:.1%}]"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate retrieval and check the top-5 baseline in chat mode.")
    parser.add_argument("--mode", choices=["chat", "vector", "text", "rrf", "rerank"], default="chat")
    parser.add_argument("--frozen", action="store_true", help="Use saved question embeddings without Ollama")
    parser.add_argument(
        "--write-baseline", action="store_true", help="Save the selected mode and current ranks as the baseline"
    )
    args = parser.parse_args()

    from app.db import pool

    print(f"Search mode: {args.mode}")
    comparison = None
    try:
        questions = load_golden()
        if not questions:
            raise ValueError("Golden set is empty")
        if len({q.id for q in questions}) != len(questions):
            raise ValueError("Golden set contains duplicate question IDs")
        with ExitStack() as stack:
            if args.frozen:
                lookup = load_frozen_embeddings(questions).__getitem__
                stack.enter_context(patch("app.retrieval.search.embed_query", lookup))
                stack.enter_context(patch("app.embeddings.embed_query", lookup))
            pool.open(wait=True)
            if args.mode == "rerank":
                from app.retrieval.rerank import get_model

                get_model().predict([("warm up", "warm up")])
            start = time.perf_counter()
            scores = run_retrieval(questions, args.mode)
            elapsed = time.perf_counter() - start
        current = {score.id: score.rank for score in scores}
        if args.write_baseline:
            baseline = {"mode": args.mode, "ranks": current}
            BASELINE_PATH.write_text(json.dumps(baseline, indent=2) + "\n", encoding="utf-8")
            print(f"Saved baseline to {BASELINE_PATH}")
        elif args.mode == "chat":
            baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
            if baseline["mode"] != args.mode:
                raise ValueError(f"Baseline mode {baseline['mode']!r} does not match {args.mode!r}")
            comparison = compare_with_baseline(baseline["ranks"], current)
    except Exception as error:
        print(f"ERROR | {type(error).__name__}: {error}")
        return 1
    finally:
        pool.close()

    width = max(len(score.id) for score in scores)
    print(f"{'id':<{width}} | language | rank | @5  | @20")
    for score in scores:
        rank = str(score.rank) if score.rank is not None else "-"
        hit5 = "yes" if score.rank is not None and score.rank <= 5 else "no"
        hit20 = "yes" if score.rank is not None and score.rank <= 20 else "no"
        print(f"{score.id:<{width}} | {score.language:<8} | {rank:>4} | {hit5:<3} | {hit20}")

    print()
    print_summary("All", scores)
    print_summary("PL", [score for score in scores if score.language == "pl"])
    print(f"Evaluation time: {elapsed:.2f} s total, {elapsed / len(scores):.2f} s per question")
    if RERANK_SECONDS:
        from statistics import mean, median
        print(f"Rerank only: mean {mean(RERANK_SECONDS):.2f} s, median {median(RERANK_SECONDS):.2f} s, "
          f"max {max(RERANK_SECONDS):.2f} s per question")
    if comparison is not None:
        broken, fixed = comparison
        print(f"Broken ({len(broken)}): {', '.join(broken) or '-'}")
        print(f"Fixed ({len(fixed)}): {', '.join(fixed) or '-'}")
        passed = len(broken) <= len(fixed)
        print(f"Top-5 gate: {'PASS' if passed else 'FAIL'}")
        return 0 if passed else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
