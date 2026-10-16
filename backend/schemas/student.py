from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class StudentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    class_id: UUID
    student_identifier: str
    name: str
    sap_id: Optional[str] = None
    roll_no: Optional[str] = None
    created_at: datetime
