import httpx

from app.config import get_settings


EMBEDDING_DIM = 1024  # must match document_chunks.embedding vector(1024)
QUERY_INSTRUCTION = (
    "Given a question, retrieve relevant document passages that answer the question"
)


def embed_documents(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []

    settings = get_settings()
    response = httpx.post(
        f"{settings.ollama_base_url.rstrip('/')}/api/embed",
        json={"model": settings.ollama_embed_model, "input": texts},
        timeout=120.0,
    )
    response.raise_for_status()
    embeddings = response.json()["embeddings"]
    if len(embeddings) != len(texts):
        raise ValueError(f"Expected {len(texts)} embeddings, got {len(embeddings)}")
    for vector in embeddings:
        if len(vector) != EMBEDDING_DIM:
            raise ValueError(f"Expected dimension {EMBEDDING_DIM}, got {len(vector)}")
    return embeddings


def embed_query(question: str) -> list[float]:
    text = f"Instruct: {QUERY_INSTRUCTION}\nQuery:{question}"
    return embed_documents([text])[0]
