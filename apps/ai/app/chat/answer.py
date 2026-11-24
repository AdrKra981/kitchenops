from dataclasses import dataclass
from uuid import UUID

from app.chat.citations import extract_citations
from app import ollama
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
        response = ollama.chat(
            messages,
            base_url=settings.ollama_base_url,
            model=settings.ollama_chat_model,
            num_ctx=settings.ollama_num_ctx,
        )
    except ollama.OllamaUnavailable as exc:
        raise ChatUnavailable(str(exc)) from exc 
    except ollama.OllamaResponseError as exc:
        raise ChatError(str(exc)) from exc

    valid, invalid = extract_citations(response.content, len(chunks))
    sources = []
    for number in valid:
        chunk = chunks[number - 1]
        sources.append(ChatSource(
            number=number,
            title=chunk["title"],
            source_url=chunk["source_url"],
            scope=chunk["scope"],
        ))

    return ChatAnswer(
        answer=response.content,
        sources=sources,
        warning=CITATION_WARNING if invalid or not valid else None
    )
