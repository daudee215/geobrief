from __future__ import annotations

import re
from dataclasses import dataclass

from geobrief.models import DatasetMetadata, QuestionAssessment, SemanticProfile


@dataclass(frozen=True)
class QuestionTemplate:
    question: str
    category: str
    required: set[str]
    helpful: set[str]
    missing_reason: str
    workflow: list[str]


QUESTION_TEMPLATES = [
    QuestionTemplate(
        question="Where are the features located, and what is the overall spatial coverage?",
        category="descriptive",
        required={"geometry"},
        helpful={"bbox"},
        missing_reason="The dataset needs geometry or reliable coordinate fields to answer spatial coverage questions.",
        workflow=["Load geometries", "Map feature locations", "Calculate and describe the bounding extent"],
    ),
    QuestionTemplate(
        question="Which categories or types appear most often?",
        category="comparative",
        required={"category"},
        helpful={"geometry"},
        missing_reason="A clear category, type, class, or status field is needed.",
        workflow=["Identify the category field", "Group records by category", "Count features in each group"],
    ),
    QuestionTemplate(
        question="Which districts or neighborhoods contain the most features?",
        category="administrative summary",
        required={"geometry"},
        helpful={"administrative_area"},
        missing_reason="This needs either an administrative-area field or a boundary layer for spatial joins.",
        workflow=[
            "Add administrative boundaries if no area field exists",
            "Spatially join features to boundaries",
            "Count features per area",
        ],
    ),
    QuestionTemplate(
        question="Which places may be underserved relative to population or demand?",
        category="equity / service access",
        required={"geometry"},
        helpful={"population", "administrative_area"},
        missing_reason="Service equity needs both supply data and a demand denominator such as population.",
        workflow=[
            "Add population or demand data",
            "Choose a service threshold or catchment method",
            "Summarize served and unserved population by area",
        ],
    ),
    QuestionTemplate(
        question="Which features are nearest to each other or to a second dataset?",
        category="proximity",
        required={"geometry"},
        helpful={"projected_crs"},
        missing_reason="Proximity analysis needs geometry and ideally a local projected CRS or network distance.",
        workflow=[
            "Project data to a local CRS",
            "Add the comparison layer",
            "Calculate nearest-neighbor distances or service buffers",
        ],
    ),
    QuestionTemplate(
        question="How have the features or indicators changed over time?",
        category="temporal",
        required={"time"},
        helpful={"measurement", "category"},
        missing_reason="A date, year, timestamp, or version field is needed for temporal analysis.",
        workflow=[
            "Parse the time field",
            "Group records by time interval",
            "Compare counts, categories, or numeric indicators over time",
        ],
    ),
    QuestionTemplate(
        question="Which features have unusually high or low indicator values?",
        category="outlier / ranking",
        required={"measurement"},
        helpful={"geometry", "category"},
        missing_reason="At least one numeric measurement, score, count, capacity, or risk field is needed.",
        workflow=[
            "Select numeric indicator fields",
            "Calculate summary statistics",
            "Rank features and flag outliers",
        ],
    ),
    QuestionTemplate(
        question="Is the dataset structurally ready for GIS analysis?",
        category="data quality",
        required=set(),
        helpful={"geometry", "crs", "category"},
        missing_reason="This question can always be assessed at a basic level.",
        workflow=[
            "Check geometry, CRS, missing fields, and mixed types",
            "Review field roles and sample values",
            "List limitations before analysis",
        ],
    ),
]


def generate_questions(
    metadata: DatasetMetadata, semantic_profile: SemanticProfile
) -> list[QuestionAssessment]:
    signals = _signals(metadata)
    assessments = [
        _assess_template(template, signals)
        for template in QUESTION_TEMPLATES
    ]
    return _prioritize(assessments, semantic_profile)


def assess_user_question(metadata: DatasetMetadata, question: str) -> QuestionAssessment:
    signals = _signals(metadata)
    required, helpful, category, workflow = _infer_question_needs(question)
    required_missing = sorted(required - signals)
    helpful_missing = sorted(helpful - signals)

    if required_missing:
        status = "not_answerable"
        reason = "The dataset is missing one or more core signals needed for this question."
    elif helpful_missing:
        status = "partially_answerable"
        reason = "The core question is possible, but stronger analysis needs companion data or preparation."
    else:
        status = "answerable"
        reason = "The dataset includes the main signals needed for this question."

    return QuestionAssessment(
        question=question,
        category=category,
        status=status,
        reason=reason,
        available=sorted((required | helpful) & signals),
        missing=required_missing + [item for item in helpful_missing if item not in required_missing],
        suggested_workflow=workflow,
    )


def _signals(metadata: DatasetMetadata) -> set[str]:
    signals = set()
    roles = {field.inferred_role for field in metadata.fields}

    if metadata.geometry_types:
        signals.add("geometry")
    if metadata.bbox:
        signals.add("bbox")
    if metadata.crs:
        signals.add("crs")
    if metadata.crs and "4326" not in metadata.crs:
        signals.add("projected_crs")
    if "capacity" in roles or "population" in roles or "measurement" in roles or "risk_indicator" in roles:
        signals.add("measurement")
    signals.update(roles)
    return signals


def _infer_question_needs(question: str) -> tuple[set[str], set[str], str, list[str]]:
    tokens = _tokens(question)
    required: set[str] = set()
    helpful: set[str] = set()
    category = "general"
    workflow = [
        "Read the dataset profile",
        "Confirm field meanings and missing context",
        "Run the appropriate GIS operation",
    ]

    if tokens & {"where", "map", "located", "location", "coverage"}:
        required.add("geometry")
        helpful.add("bbox")
        category = "descriptive"
        workflow = ["Map the features", "Review the extent", "Summarize visible spatial patterns"]

    if tokens & {"district", "districts", "neighborhood", "neighborhoods", "ward", "county", "region"}:
        required.add("geometry")
        helpful.add("administrative_area")
        category = "administrative summary"
        workflow = [
            "Use an area field if present",
            "Otherwise add boundary data",
            "Summarize features or indicators by area",
        ]

    if tokens & {"near", "nearest", "within", "distance", "access", "closest", "buffer"}:
        required.add("geometry")
        helpful.add("projected_crs")
        category = "proximity"
        workflow = [
            "Project data to a local CRS",
            "Define distance or network assumptions",
            "Calculate nearest features, buffers, or service areas",
        ]

    if tokens & {"population", "people", "residents", "equity", "underserved", "demand", "per", "capita"}:
        required.add("geometry")
        helpful.add("population")
        category = "equity / service access"
        workflow = [
            "Add population or demand data",
            "Calculate supply or access by area",
            "Normalize results by population or demand",
        ]

    if tokens & {"change", "changed", "trend", "time", "year", "monthly", "annual", "before", "after"}:
        required.add("time")
        helpful.add("measurement")
        category = "temporal"
        workflow = [
            "Parse the time field",
            "Group records by time interval",
            "Compare counts or indicators across periods",
        ]

    if tokens & {"type", "types", "category", "categories", "class", "classes", "status"}:
        required.add("category")
        category = "comparative"
        workflow = ["Choose a category field", "Group records", "Compare counts or values"]

    if tokens & {"highest", "lowest", "most", "least", "rank", "score", "risk", "capacity", "count", "average"}:
        helpful.add("measurement")
        if category == "general":
            category = "outlier / ranking"
        workflow = [
            "Choose a numeric indicator or countable unit",
            "Calculate summary statistics",
            "Rank or compare results",
        ]

    if not required and not helpful:
        helpful.update({"geometry", "category"})
        category = "data exploration"

    return required, helpful, category, workflow


def _tokens(text: str) -> set[str]:
    return {token for token in re.split(r"[^a-z0-9]+", text.lower()) if token}


def _assess_template(template: QuestionTemplate, signals: set[str]) -> QuestionAssessment:
    required_missing = sorted(template.required - signals)
    helpful_missing = sorted(template.helpful - signals)

    if not required_missing and not helpful_missing:
        status = "answerable"
        reason = "The dataset includes the core signals needed for this question."
    elif not required_missing:
        status = "partially_answerable"
        reason = "The core question is possible, but stronger analysis needs companion data or preparation."
    else:
        status = "not_answerable"
        reason = template.missing_reason

    available = sorted((template.required | template.helpful) & signals)
    missing = required_missing + [item for item in helpful_missing if item not in required_missing]

    return QuestionAssessment(
        question=template.question,
        category=template.category,
        status=status,
        reason=reason,
        available=available,
        missing=missing,
        suggested_workflow=template.workflow,
    )


def _prioritize(
    questions: list[QuestionAssessment], semantic_profile: SemanticProfile
) -> list[QuestionAssessment]:
    theme = semantic_profile.likely_theme
    preferred_categories = []
    if any(word in theme for word in ["public services", "education", "healthcare", "parks"]):
        preferred_categories.extend(["equity / service access", "proximity", "administrative summary"])
    if any(word in theme for word in ["hazards", "environment"]):
        preferred_categories.extend(["outlier / ranking", "administrative summary", "temporal"])
    if any(word in theme for word in ["transportation"]):
        preferred_categories.extend(["proximity", "descriptive"])

    status_rank = {"answerable": 0, "partially_answerable": 1, "not_answerable": 2}

    return sorted(
        questions,
        key=lambda question: (
            status_rank[question.status],
            0 if question.category in preferred_categories else 1,
            question.category,
        ),
    )
