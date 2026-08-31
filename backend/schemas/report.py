from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    assessment_id: UUID
    calculation_id: UUID
    document_id: Optional[UUID]
    report_type: str
    generated_at: datetime
    status: str
