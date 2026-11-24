from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class ChatRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class ChatSourceResponse(BaseModel):
    number: int
    title: str
    source_url: str | None
    scope: str


class ChatResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    answer: str
    sources: list[ChatSourceResponse]
    warning: str | None
