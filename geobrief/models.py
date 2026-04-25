from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


AnswerStatus = Literal["answerable", "partially_answerable", "not_answerable"]


@dataclass(frozen=True)
class FieldProfile:
    name: str
    inferred_role: str
    data_type: str
    non_null_count: int
    unique_count: int
    examples: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DatasetMetadata:
    path: str
    format: str
    feature_count: int
    geometry_types: list[str]
    crs: str | None
    bbox: tuple[float, float, float, float] | None
    fields: list[FieldProfile]
    sample_values: dict[str, list[str]]


@dataclass(frozen=True)
class SemanticProfile:
    likely_theme: str
    likely_entity: str
    confidence: float
    capabilities: list[str]
    warnings: list[str]
    limitations: list[str]
    recommended_companion_data: list[str]


@dataclass(frozen=True)
class QuestionAssessment:
    question: str
    category: str
    status: AnswerStatus
    reason: str
    available: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    suggested_workflow: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AnalysisReport:
    metadata: DatasetMetadata
    semantic_profile: SemanticProfile
    questions: list[QuestionAssessment]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

