import uuid
from typing import Literal

from pydantic import BaseModel


class CheckinIn(BaseModel):
    task_id: uuid.UUID
    status: Literal["done", "partly", "missed"]


class CheckinOut(BaseModel):
    task_id: uuid.UUID
    status: str
