from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class StudentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    class_id: UUID
    student_identifier: str
    name: str
    created_at: datetime
