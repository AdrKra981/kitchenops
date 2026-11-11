import collections
from uuid import UUID

def reciprocal_rank_fusion(rankings: list[list[UUID]], k: int = 60) -> list[tuple[UUID, float]]:
    """Fuse rankings with Reciprocal Rank Fusion: score = sum of 1 / (k + rank), ranks from 1.

    Return (id, score) pairs sorted by score descending; ties are broken by id, so the
    result does not depend on the order of the rankings. A duplicate id within one
    ranking raises ValueError, since it indicates a bug earlier in the pipeline.
    """
    scores: dict[UUID, float] = collections.defaultdict(float)
    for ranking in rankings:
        seen: set[UUID] = set()
        for rank, chunk_id in enumerate(ranking, start=1):
            if chunk_id in seen:
                raise ValueError(f"Duplicate id {chunk_id} in one ranking")
            seen.add(chunk_id)
            scores[chunk_id] += 1/(k + rank)
    sorted_items = sorted(scores.items(), key=lambda x: (-x[1], str(x[0])))

    return sorted_items
