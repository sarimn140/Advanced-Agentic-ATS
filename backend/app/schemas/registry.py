from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ModelRegistration(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    version: str = Field(min_length=1, max_length=50)
    task: str = Field(min_length=1, max_length=100)
    provider: str = Field(min_length=1, max_length=100)
    status: str = Field(default="registered", max_length=30)
    metadata: dict = Field(default_factory=dict)


class ModelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    version: str
    task: str
    provider: str
    status: str
    metadata: dict
    created_at: datetime
