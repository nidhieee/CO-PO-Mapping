from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    role: Literal["ADMIN", "FACULTY"]
    # When the account was first seen ("Member since" on the profile page)
    created_at: datetime
