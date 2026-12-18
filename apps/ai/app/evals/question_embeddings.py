import json
from pathlib import Path

from app.config import get_settings
from app.embeddings import embed_query
from app.evals.retrieval import load_golden

OUTPUT = Path(__file__).parent / "data" / "question_embeddings.json"


def main() -> None:
    settings = get_settings()
    embeddings = {
        question.id: embed_query(question.question) for question in load_golden()
    }
    data = {"model": settings.ollama_embed_model, "embeddings": embeddings}
    OUTPUT.write_text(json.dumps(data, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
