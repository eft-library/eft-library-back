from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    query: str = Field(min_length=1, max_length=500)
    lang: str = Field(default="ko", max_length=10)
    domain: str | None = Field(default=None, max_length=50)
    rag_limit: int | None = Field(default=None, le=20)
    history_limit: int | None = Field(default=None, le=20)
