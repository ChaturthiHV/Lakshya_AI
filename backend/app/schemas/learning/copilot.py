from typing import Literal

from pydantic import BaseModel, Field


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class ChatOut(BaseModel):
    reply: str


class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class RecoveryOut(BaseModel):
    message: str
    source: Literal["gemini", "template"]
