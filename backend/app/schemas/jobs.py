from datetime import datetime

from pydantic import BaseModel, Field, model_validator


class JobCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    description: str = Field(min_length=30)

    required_skills: list[str] | None = None
    preferred_skills: list[str] | None = None

    min_experience_years: float | None = Field(default=None, ge=0)
    max_experience_years: float | None = Field(default=None, ge=0)

    education_requirements: list[str] | None = None
    responsibilities: list[str] | None = None

    @model_validator(mode="after")
    def validate_experience(self):
        if (
            self.min_experience_years is not None
            and self.max_experience_years is not None
            and self.max_experience_years < self.min_experience_years
        ):
            raise ValueError(
                "Maximum experience cannot be less than minimum experience."
            )

        return self


class JobRequirementsUpdate(BaseModel):
    required_skills: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_skills(self):
        cleaned = [skill.strip() for skill in self.required_skills]
        if any(not skill for skill in cleaned):
            raise ValueError("Required skills cannot contain blank values.")
        if len({skill.casefold() for skill in cleaned}) != len(cleaned):
            raise ValueError("Required skills must be unique.")
        self.required_skills = cleaned
        return self


class JobResponse(BaseModel):
    id: int
    title: str
    description: str
    required_skills: list[str]
    preferred_skills: list[str]
    min_experience_years: float | None
    max_experience_years: float | None
    education_requirements: list[str]
    responsibilities: list[str]
    extraction_metadata: dict
    status: str
    created_at: datetime
