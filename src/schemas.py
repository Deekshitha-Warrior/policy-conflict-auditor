from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(Strict):
    doc_name: str
    version: str
    effective_date: str
    section_id: str
    page: int


class Clause(Strict):
    source: Source
    text: str


class ConflictItem(Strict):
    conflict_type: Literal["DIRECT", "SCOPE", "TEMPORAL", "AMBIGUITY"]
    severity: Literal["HIGH", "MEDIUM", "LOW"]
    clause_a: str
    clause_b: str
    source_a: Source
    source_b: Source
    explanation: str
    recommended_resolution: str


class Decision(Strict):
    status: Literal["CONFLICT", "NO_CONFLICT"]
    conflicts: list[ConflictItem]


class AuditReport(Strict):
    engine: str
    comparisons: int
    conflicts: list[ConflictItem] = Field(default_factory=list)
