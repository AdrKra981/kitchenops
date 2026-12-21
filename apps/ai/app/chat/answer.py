import logging
from collections.abc import Iterator
from contextlib import closing
from dataclasses import asdict, dataclass
from uuid import UUID

from app.chat.citations import extract_citations
from app import llm_gateway, ollama
from app.config import get_settings
from app.chat.prompt import build_chat_messages
from app.retrieval.search import search_chunks

NO_DOCUMENTS_ANSWER = "I couldn't find that in the available documents."
CITATION_WARNING = "The answer may not be based on the available documents."


class ChatUnavailable(Exception):
    """The response generation service is temporarily unavailable."""


class ChatError(Exception):
    """Ollama returned an unreliable response"""


@dataclass
class ChatSource:
    number: int
    title: str
    source_url: str | None
    scope: str


@dataclass
class ChatAnswer:
    answer: str
    sources: list[ChatSource]
    warning: str | None

def answer_question(tenant_id: UUID, question: str) -> ChatAnswer:
    """Return a ChatAnswer with the answer text and only the validly cited sources.

    Include a warning if the model cites an out-of-range excerpt number or gives
    no valid citations. If retrieval finds no excerpts, skip the model call and
    return NO_DOCUMENTS_ANSWER with an empty source list and no warning.
    """
    
    chunks = search_chunks(tenant_id, question)
    if not chunks:
        return ChatAnswer(answer=NO_DOCUMENTS_ANSWER, sources=[], warning=None)

    messages = build_chat_messages(question, chunks)
    settings = get_settings()
    try: 
        response = llm_gateway.chat(
            messages,
            policy=llm_gateway.CHAT_POLICY,
            base_url=settings.ollama_base_url,
            model=settings.ollama_chat_model,
            num_ctx=settings.ollama_num_ctx,
        )
    except ollama.OllamaUnavailable as exc:
        raise ChatUnavailable(str(exc)) from exc 
    except ollama.OllamaResponseError as exc:
        raise ChatError(str(exc)) from exc

    sources, warning = _cited_sources(response.content, chunks)
    return ChatAnswer(answer=response.content, sources=sources, warning=warning)


def _cited_sources(content: str, chunks: list[dict]) -> tuple[list[ChatSource], str | None]:
    valid, invalid = extract_citations(content, len(chunks))
    sources = []
    for number in valid:
        chunk = chunks[number - 1]
        sources.append(ChatSource(
            number=number,
            title=chunk["title"],
            source_url=chunk["source_url"],
            scope=chunk["scope"],
        ))

    warning = CITATION_WARNING if invalid or not valid else None
    return sources, warning


def stream_answer(question: str, chunks: list[dict]) -> Iterator[dict]:
    if not chunks:
        yield {"event": "done", "data": {"answer": NO_DOCUMENTS_ANSWER, "sources": [], "warning": None}}
        return

    messages = build_chat_messages(question, chunks)
    settings = get_settings()
    try:
        with closing(ollama.chat_stream(
            messages,
            base_url=settings.ollama_base_url,
            model=settings.ollama_chat_model,
            num_ctx=settings.ollama_num_ctx,
        )) as pieces:
            for piece in pieces:
                if isinstance(piece, str):
                    yield {"event": "token", "data": {"text": piece}}
                else:
                    sources, warning = _cited_sources(piece.content, chunks)
                    yield {
                        "event": "done",
                        "data": {
                            "answer": piece.content,
                            "sources": [asdict(source) for source in sources],
                            "warning": warning,
                        },
                    }
                    return
    except (ollama.OllamaUnavailable, ollama.OllamaResponseError):
        yield {"event": "error", "data": {"message": "Chat could not complete the answer."}}
