import argparse
import json
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from app.evals.stats import wilson_interval
from app.retrieval.fusion import reciprocal_rank_fusion


TENANT_A = UUID("00000000-0000-0000-0000-00000000000a")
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
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["chat", "vector", "text", "rrf", "rerank"], default="chat")
    args = parser.parse_args()

    from app.db import pool

    print(f"Search mode: {args.mode}")
    try:
        questions = load_golden()
        if not questions:
            raise ValueError("Golden set is empty")
        pool.open(wait=True)
        if args.mode == "rerank":
            from app.retrieval.rerank import get_model

            get_model().predict([("warm up", "warm up")])
        start = time.perf_counter()
        scores = run_retrieval(questions, args.mode)
        elapsed = time.perf_counter() - start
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
