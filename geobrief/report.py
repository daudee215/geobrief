from __future__ import annotations

import json
from pathlib import Path

from geobrief.models import AnalysisReport, QuestionAssessment


def render_report(report: AnalysisReport, output_format: str = "markdown") -> str:
    if output_format == "json":
        return json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
    if output_format == "markdown":
        return render_markdown(report)
    raise ValueError(f"Unsupported report format: {output_format}")


def write_report(report: AnalysisReport, output_path: str | Path, output_format: str) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_report(report, output_format), encoding="utf-8")


def render_question_assessment(
    assessment: QuestionAssessment, output_format: str = "markdown"
) -> str:
    if output_format == "json":
        return json.dumps(assessment.__dict__, indent=2, ensure_ascii=False) + "\n"
    if output_format != "markdown":
        raise ValueError(f"Unsupported report format: {output_format}")

    lines = [
        "# GeoBrief Question Assessment",
        "",
        f"Question: {assessment.question}",
        "",
        f"- Category: `{assessment.category}`",
        f"- Status: `{assessment.status}`",
        f"- Reason: {assessment.reason}",
        f"- Available: {', '.join(assessment.available) or 'none'}",
        f"- Missing: {', '.join(assessment.missing) or 'none'}",
        "",
        "Suggested workflow:",
        "",
        *_numbered(assessment.suggested_workflow),
    ]
    return "\n".join(lines).strip() + "\n"


def render_markdown(report: AnalysisReport) -> str:
    metadata = report.metadata
    profile = report.semantic_profile

    lines = [
        "# GeoBrief Report",
        "",
        "## Dataset",
        "",
        f"- Path: `{metadata.path}`",
        f"- Format: `{metadata.format}`",
        f"- Feature count: `{metadata.feature_count}`",
        f"- Geometry types: `{', '.join(metadata.geometry_types) or 'none detected'}`",
        f"- CRS: `{metadata.crs or 'not detected'}`",
        f"- Bounding box: `{_format_bbox(metadata.bbox)}`",
        "",
        "## Semantic Profile",
        "",
        f"- Likely theme: **{profile.likely_theme}**",
        f"- Likely entity: **{profile.likely_entity}**",
        f"- Confidence: `{profile.confidence}`",
        "",
        "### Capabilities",
        "",
        *_bullets(profile.capabilities),
        "",
        "### Warnings",
        "",
        *_bullets(profile.warnings or ["No major warnings found."]),
        "",
        "### Limitations",
        "",
        *_bullets(profile.limitations or ["No major limitations inferred."]),
        "",
        "### Recommended Companion Data",
        "",
        *_bullets(profile.recommended_companion_data or ["No companion data recommendation inferred."]),
        "",
        "## Fields",
        "",
        "| Field | Role | Type | Non-null | Unique | Examples |",
        "|---|---|---:|---:|---:|---|",
    ]

    for field in metadata.fields:
        examples = ", ".join(field.examples[:3])
        lines.append(
            f"| `{field.name}` | {field.inferred_role} | {field.data_type} | "
            f"{field.non_null_count} | {field.unique_count} | {examples} |"
        )

    lines.extend(["", "## Question Discovery", ""])
    for index, question in enumerate(report.questions, start=1):
        lines.extend(
            [
                f"### {index}. {question.question}",
                "",
                f"- Category: `{question.category}`",
                f"- Status: `{question.status}`",
                f"- Reason: {question.reason}",
                f"- Available: {', '.join(question.available) or 'none'}",
                f"- Missing: {', '.join(question.missing) or 'none'}",
                "",
                "Suggested workflow:",
                "",
                *_numbered(question.suggested_workflow),
                "",
            ]
        )

    return "\n".join(lines).strip() + "\n"


def _format_bbox(bbox: tuple[float, float, float, float] | None) -> str:
    if not bbox:
        return "not detected"
    return ", ".join(f"{value:.6f}" for value in bbox)


def _bullets(items: list[str]) -> list[str]:
    return [f"- {item}" for item in items]


def _numbered(items: list[str]) -> list[str]:
    return [f"{index}. {item}" for index, item in enumerate(items, start=1)]
