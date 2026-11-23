from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from app.db import pool
from app.embeddings import embed_query
from app.retrieval.fusion import reciprocal_rank_fusion


CANDIDATES_PER_RANKING = 20


def vector_search(
    conn: psycopg.Connection, query_embedding: list[float], limit: int
) -> list[UUID]:
    """Return chunk IDs ordered by increasing cosine distance."""
    vector_literal = "[" + ",".join(str(value) for value in query_embedding) + "]"
    with conn.cursor(row_factory=dict_row) as cursor:
        # An additional sort key could prevent the use of HNSW, and ties are practically nonexistent at these distances
        rows = cursor.execute(
            "SELECT id FROM v_document_chunks_search ORDER BY embedding <=> %s::vector LIMIT %s",
            (vector_literal, limit),
        ).fetchall()
    return [row["id"] for row in rows]


def text_search(conn: psycopg.Connection, question: str, limit: int) -> list[UUID]:
    """Use OR to broaden candidates for hybrid fusion, ordered by text rank.

    Punctuation-only questions produce an empty tsquery and no results;
    PostgreSQL may emit a notice.
    """
    with conn.cursor(row_factory=dict_row) as cursor:
        rows = cursor.execute(
            """
            SELECT id
            FROM v_document_chunks_search
            CROSS JOIN (
                SELECT replace(plainto_tsquery('simple', %s)::text, '&', '|')::tsquery AS q
            ) AS search_query
            WHERE content_tsv @@ q
            ORDER BY ts_rank(content_tsv, q) DESC, id
            LIMIT %s
            """,
            (question, limit),
        ).fetchall()
    return [row["id"] for row in rows]


def search_chunks(
    tenant_id: UUID, question: str, limit: int = 5
) -> list[dict[str, Any]]:
    """Fuse tenant-scoped vector/text candidates and return chunk details in RRF order."""
    if not question.strip():
        return []
    embedding = embed_query(question)

    with pool.connection() as conn:
        with conn.transaction():
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
            vector_ids = vector_search(conn, embedding, CANDIDATES_PER_RANKING)
            text_ids = text_search(conn, question, CANDIDATES_PER_RANKING)
            best_ids = [
                chunk_id
                for chunk_id, _ in reciprocal_rank_fusion([vector_ids, text_ids])[:limit]
            ]
            if not best_ids:
                return []

            rows = conn.execute(
                """
                SELECT id, content, title, source_url, scope
                FROM v_document_chunks_search
                WHERE id = ANY(%s)
                """,
                (best_ids,),
            ).fetchall()

    positions = {chunk_id: rank for rank, chunk_id in enumerate(best_ids)}
    return sorted(rows, key=lambda row: positions[row["id"]])
