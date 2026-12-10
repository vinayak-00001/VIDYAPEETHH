import uuid

from pydantic import BaseModel, Field


class BranchCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=120)


class BranchOut(BaseModel):
    id: int
    code: str
    name: str

    model_config = {"from_attributes": True}


class SemesterOut(BaseModel):
    id: int
    number: int
    label: str

    model_config = {"from_attributes": True}


class SubjectOfferingIn(BaseModel):
    branch_code: str = Field(min_length=2, max_length=32)
    semester_number: int = Field(ge=1, le=8)
    offering_code: str | None = Field(default=None, max_length=32)


class SubjectOfferingOut(BaseModel):
    id: uuid.UUID
    branch_code: str
    semester_number: int
    offering_code: str | None


class SubjectCreate(BaseModel):
    official_code: str = Field(min_length=2, max_length=32)
    official_name: str = Field(min_length=2, max_length=255)
    needs_review: bool = False
    offerings: list[SubjectOfferingIn] = Field(default_factory=list)


class SubjectOut(BaseModel):
    id: uuid.UUID
    official_code: str
    official_name: str
    needs_review: bool
    offerings: list[SubjectOfferingOut] = Field(default_factory=list)


class SyllabusTopicIn(BaseModel):
    module_number: int = Field(ge=1, le=50)
    title: str = Field(min_length=2, max_length=255)
    description: str | None = None


class SyllabusVersionCreate(BaseModel):
    version_label: str = Field(min_length=2, max_length=64)
    effective_year: int | None = Field(default=None, ge=2000, le=2100)
    is_active: bool = True
    topics: list[SyllabusTopicIn] = Field(min_length=1)


class SyllabusTopicOut(BaseModel):
    id: uuid.UUID
    module_number: int
    title: str
    description: str | None

    model_config = {"from_attributes": True}


class SyllabusVersionOut(BaseModel):
    id: uuid.UUID
    subject_id: uuid.UUID
    version_label: str
    effective_year: int | None
    is_active: bool
    topics: list[SyllabusTopicOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}
