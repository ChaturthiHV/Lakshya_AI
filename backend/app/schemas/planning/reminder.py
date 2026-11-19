import uuid

from pydantic import BaseModel


class ReminderOut(BaseModel):
    id: uuid.UUID
    message: str
    created_at: str
    read: bool
