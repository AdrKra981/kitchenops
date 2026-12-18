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

OUTPUT = Path(__file__).parent / "data" / "answers.json"


def main() -> None:
    settings = get_settings()
    answers = []
    with pool:
        for question in load_golden():
            if len(answers) == 8:
                time.sleep(30)
            chunks = search_chunks(TENANT_A, question.question)
            answer = NO_DOCUMENTS_ANSWER
            if chunks:
                messages = build_chat_messages(question.question, chunks)
                answer = ollama.chat(
                    messages, base_url=settings.ollama_base_url,
                    model=settings.ollama_chat_model, num_ctx=settings.ollama_num_ctx,
                ).content
            answers.append({
                "id": question.id, "question": question.question,
                "chunks": [
                    {"number": i, "title": chunk["title"], "content": chunk["content"]}
                    for i, chunk in enumerate(chunks, 1)
                ],
                "answer": answer,
            })
            OUTPUT.write_text(json.dumps(answers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(len(answers), question.id, flush=True)


if __name__ == "__main__":
    main()
