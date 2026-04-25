from __future__ import annotations

from geobrief.models import AnalysisReport
from geobrief.questions import generate_questions
from geobrief.readers import read_dataset
from geobrief.semantic import build_semantic_profile


def analyze_dataset(path: str, max_rows: int = 5000) -> AnalysisReport:
    metadata = read_dataset(path, max_rows=max_rows)
    semantic_profile = build_semantic_profile(metadata)
    questions = generate_questions(metadata, semantic_profile)
    return AnalysisReport(
        metadata=metadata,
        semantic_profile=semantic_profile,
        questions=questions,
    )

