from __future__ import annotations

import math
import re
from collections import Counter
from datetime import datetime
from typing import Any

from geobrief.models import DatasetMetadata, FieldProfile, SemanticProfile


THEME_KEYWORDS = {
    "education": {"school", "university", "college", "student", "class", "education"},
    "healthcare": {"hospital", "clinic", "doctor", "health", "medical", "pharmacy"},
    "public services / facilities": {
        "facility",
        "service",
        "capacity",
        "public",
        "library",
        "office",
        "center",
    },
    "parks / green space": {"park", "garden", "green", "recreation", "playground"},
    "transportation": {"road", "street", "station", "stop", "route", "transit", "rail"},
    "hazards / risk": {"risk", "hazard", "flood", "fire", "damage", "exposure", "vulnerability"},
    "population / demographics": {"population", "income", "age", "household", "census", "density"},
    "land / property": {"parcel", "zoning", "landuse", "building", "address", "owner"},
    "environment": {"air", "water", "soil", "emission", "tree", "temperature", "noise"},
    "business / economy": {"business", "shop", "store", "employment", "revenue", "industry"},
}

ROLE_PATTERNS = {
    "coordinate": {"lat", "latitude", "lon", "lng", "long", "longitude", "x", "y"},
    "identifier": {"id", "uuid", "code", "fid", "objectid", "identifier"},
    "name": {"name", "title", "label"},
    "category": {"type", "class", "category", "status", "use", "kind"},
    "administrative_area": {"district", "ward", "county", "state", "region", "neighborhood"},
    "address": {"address", "street", "postcode", "zip"},
    "time": {"date", "year", "month", "time", "timestamp", "updated", "created"},
    "capacity": {"capacity", "seats", "beds", "places", "slots"},
    "population": {"population", "pop", "residents", "households"},
    "risk_indicator": {"risk", "hazard", "score", "index", "vulnerability", "exposure"},
    "measurement": {"area", "length", "height", "value", "amount", "count", "total", "density"},
}


def infer_field_profiles(rows: list[dict[str, Any]], fieldnames: list[str]) -> list[FieldProfile]:
    profiles = []
    for name in fieldnames:
        values = [row.get(name) for row in rows]
        present = [value for value in values if value not in (None, "")]
        examples = _examples(present)
        profiles.append(
            FieldProfile(
                name=name,
                inferred_role=infer_field_role(name, present),
                data_type=infer_data_type(present),
                non_null_count=len(present),
                unique_count=len({str(value) for value in present}),
                examples=examples,
            )
        )
    return profiles


def build_semantic_profile(metadata: DatasetMetadata) -> SemanticProfile:
    field_roles = {field.inferred_role for field in metadata.fields}
    all_text = " ".join(
        [metadata.path]
        + [field.name for field in metadata.fields]
        + [example for values in metadata.sample_values.values() for example in values]
    )
    theme, confidence = infer_theme(all_text)
    entity = infer_entity(metadata)

    capabilities = infer_capabilities(metadata, field_roles)
    warnings = infer_warnings(metadata)
    limitations = infer_limitations(metadata, field_roles)
    companion_data = infer_companion_data(theme, field_roles, metadata)

    return SemanticProfile(
        likely_theme=theme,
        likely_entity=entity,
        confidence=confidence,
        capabilities=capabilities,
        warnings=warnings,
        limitations=limitations,
        recommended_companion_data=companion_data,
    )


def infer_field_role(name: str, values: list[Any]) -> str:
    tokens = _tokens(name)
    for role, keywords in ROLE_PATTERNS.items():
        if tokens & keywords:
            return role

    data_type = infer_data_type(values)
    unique_ratio = len({str(value) for value in values}) / max(len(values), 1)
    if data_type == "date":
        return "time"
    if data_type == "number" and unique_ratio < 0.2:
        return "category"
    if data_type == "text" and unique_ratio < 0.5:
        return "category"
    if data_type == "number":
        return "measurement"
    return "attribute"


def infer_data_type(values: list[Any]) -> str:
    if not values:
        return "empty"

    total = len(values)
    numbers = sum(1 for value in values if _is_number(value))
    dates = sum(1 for value in values if _is_date(value))
    bools = sum(1 for value in values if str(value).lower() in {"true", "false", "yes", "no"})

    if numbers / total >= 0.9:
        return "number"
    if dates / total >= 0.7:
        return "date"
    if bools / total >= 0.9:
        return "boolean"
    return "text"


def infer_theme(text: str) -> tuple[str, float]:
    tokens = _tokens(text)
    scores = {
        theme: len(tokens & keywords)
        for theme, keywords in THEME_KEYWORDS.items()
    }
    best_theme, best_score = max(scores.items(), key=lambda item: item[1])
    if best_score == 0:
        return "general geospatial dataset", 0.35
    confidence = min(0.95, 0.45 + math.log1p(best_score) / 3)
    return best_theme, round(confidence, 2)


def infer_entity(metadata: DatasetMetadata) -> str:
    geometry_types = set(metadata.geometry_types)
    roles = {field.inferred_role for field in metadata.fields}
    if geometry_types == {"Point"}:
        return "point locations"
    if geometry_types & {"Polygon", "MultiPolygon"}:
        if "administrative_area" in roles:
            return "administrative or service areas"
        return "area features"
    if geometry_types & {"LineString", "MultiLineString"}:
        return "linear networks or routes"
    if not geometry_types and "coordinate" in roles:
        return "tabular records with possible spatial coordinates"
    return "mixed geospatial features"


def infer_capabilities(metadata: DatasetMetadata, roles: set[str]) -> list[str]:
    capabilities = []
    if metadata.geometry_types:
        capabilities.append("Map the dataset spatially.")
    if metadata.bbox:
        capabilities.append("Describe the geographic coverage and bounding extent.")
    if "category" in roles:
        capabilities.append("Compare features by category or class.")
    if "administrative_area" in roles:
        capabilities.append("Summarize records by administrative area.")
    if "time" in roles:
        capabilities.append("Explore temporal patterns or updates.")
    if roles & {"capacity", "population", "measurement", "risk_indicator"}:
        capabilities.append("Rank or compare numeric indicators.")
    if metadata.geometry_types and "Point" in metadata.geometry_types:
        capabilities.append("Support proximity, density, and service-area analysis with companion layers.")
    return capabilities or ["Describe basic fields and record counts."]


def infer_warnings(metadata: DatasetMetadata) -> list[str]:
    warnings = []
    if metadata.feature_count == 0:
        warnings.append("No features or rows were found.")
    if not metadata.geometry_types:
        warnings.append("No geometry was detected. Spatial analysis may require coordinate fields or a join.")
    if metadata.crs is None:
        warnings.append("No CRS was detected.")
    elif "4326" in metadata.crs:
        warnings.append("Distance and area calculations should use a local projected CRS, not raw longitude/latitude.")
    if len(metadata.geometry_types) > 1:
        warnings.append("Multiple geometry types were found, which can complicate GIS operations.")
    for field in metadata.fields:
        if field.non_null_count == 0:
            warnings.append(f"Field '{field.name}' is empty.")
        elif field.non_null_count < metadata.feature_count * 0.5:
            warnings.append(f"Field '{field.name}' has many missing values.")
    return warnings


def infer_limitations(metadata: DatasetMetadata, roles: set[str]) -> list[str]:
    limitations = []
    if "time" not in roles:
        limitations.append("Change-over-time questions are not supported without a date or time field.")
    if "population" not in roles:
        limitations.append("Equity or per-capita analysis needs population or demographic data.")
    if "administrative_area" not in roles:
        limitations.append("Neighborhood or district summaries need an administrative boundary or area field.")
    if "category" not in roles:
        limitations.append("Category comparisons are limited because no clear class/type field was found.")
    if metadata.geometry_types == ["Point"]:
        limitations.append("True accessibility analysis needs a travel network or service-area assumptions.")
    return limitations


def infer_companion_data(
    theme: str, roles: set[str], metadata: DatasetMetadata
) -> list[str]:
    companion = []
    if metadata.geometry_types and "Point" in metadata.geometry_types:
        companion.extend(["administrative boundaries", "street or walking network"])
    if "population" not in roles:
        companion.append("population or demographic layer")
    if "parks" in theme or "public services" in theme or "healthcare" in theme or "education" in theme:
        companion.append("service catchment or demand layer")
    if "hazards" in theme:
        companion.extend(["building footprints", "vulnerability indicators"])
    return sorted(set(companion))


def _tokens(text: str) -> set[str]:
    return {token for token in re.split(r"[^a-z0-9]+", text.lower()) if token}


def _examples(values: list[Any]) -> list[str]:
    examples = []
    seen = set()
    for value in values:
        text = str(value)
        if text not in seen:
            examples.append(text)
            seen.add(text)
        if len(examples) >= 5:
            break
    return examples


def _is_number(value: Any) -> bool:
    try:
        float(value)
        return True
    except (TypeError, ValueError):
        return False


def _is_date(value: Any) -> bool:
    text = str(value).strip()
    if not text:
        return False
    date_formats = ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y", "%Y")
    for fmt in date_formats:
        try:
            datetime.strptime(text, fmt)
            return True
        except ValueError:
            pass
    return False
