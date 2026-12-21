import argparse
import json
import time
from pathlib import Path

from app import ollama
from app.chat.answer import NO_DOCUMENTS_ANSWER
from app.chat.prompt import build_chat_messages
from app.config import get_settings
from app.db import pool
from app.evals.retrieval import TENANT_A, load_golden
from app.retrieval.search import search_chunks

DATA = Path(__file__).parent / "data"


def load_questions(path: Path | None) -> list[tuple[str, str]]:
    """(id, question) pairs: the golden set by default, or a JSON list of {"id", "question"}."""
    if path is None:
        return [(question.id, question.question) for question in load_golden()]
    return [(item["id"], item["question"]) for item in json.loads(path.read_text(encoding="utf-8"))]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", type=Path, help="JSON list of {id, question}; default: retrieval golden set")
    parser.add_argument("--output", type=Path, default=DATA / "answers.json")
    args = parser.parse_args()

    settings = get_settings()
    answers = []
    with pool:
        for question_id, question_text in load_questions(args.questions):
            if len(answers) == 8:
                time.sleep(30)
            chunks = search_chunks(TENANT_A, question_text)
            answer = NO_DOCUMENTS_ANSWER
            if chunks:
                messages = build_chat_messages(question_text, chunks)
                answer = ollama.chat(
                    messages, base_url=settings.ollama_base_url,
                    model=settings.ollama_chat_model, num_ctx=settings.ollama_num_ctx,
                ).content
            answers.append({
                "id": question_id, "question": question_text,
                "chunks": [
                    {"number": i, "title": chunk["title"], "content": chunk["content"]}
                    for i, chunk in enumerate(chunks, 1)
                ],
                "answer": answer,
            })
            output = {"chat_model": settings.ollama_chat_model, "answers": answers}
            args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(len(answers), question_id, flush=True)


if __name__ == "__main__":
    main()
