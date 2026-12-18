from functools import cache
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder


@cache
def get_model() -> "CrossEncoder":
    from sentence_transformers import CrossEncoder

    return CrossEncoder("BAAI/bge-reranker-v2-m3", max_length=512)


def rerank(
    question: str, chunks: list[dict[str, Any]], limit: int
) -> list[dict[str, Any]]:
    if not chunks or limit <= 0:
        return []

    pairs = [(question, chunk["content"]) for chunk in chunks]
    scores = get_model().predict(pairs)

    ranked = list(zip(chunks, scores, strict=True))
    ranked.sort(key=lambda item: (-float(item[1]), str(item[0]["id"])))
    return [chunk for chunk, _ in ranked[:limit]]
