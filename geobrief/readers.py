from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from geobrief.models import DatasetMetadata, FieldProfile
from geobrief.semantic import infer_field_profiles


class DatasetReadError(ValueError):
    """Raised when GeoBrief cannot read a dataset."""


LAT_NAMES = {"lat", "latitude", "y", "ycoord", "y_coord", "lat_dd"}
LON_NAMES = {"lon", "lng", "long", "longitude", "x", "xcoord", "x_coord", "lon_dd"}


def read_dataset(path: str | Path, max_rows: int = 5000) -> DatasetMetadata:
    dataset_path = Path(path)
    if not dataset_path.exists():
        raise DatasetReadError(f"Dataset does not exist: {dataset_path}")

    suffix = dataset_path.suffix.lower()
    if suffix == ".csv":
        return read_csv(dataset_path, max_rows=max_rows)
    if suffix in {".geojson", ".json"}:
        return read_geojson(dataset_path, max_rows=max_rows)

    raise DatasetReadError(
        f"Unsupported file type '{suffix}'. GeoBrief currently supports CSV and GeoJSON."
    )


def read_csv(path: Path, max_rows: int = 5000) -> DatasetMetadata:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise DatasetReadError("CSV has no header row.")

        rows = []
        for index, row in enumerate(reader):
            if index >= max_rows:
                break
            rows.append({key: _clean_value(value) for key, value in row.items()})

    fields = infer_field_profiles(rows, list(reader.fieldnames))
    sample_values = _sample_values(rows, list(reader.fieldnames))
    lat_field, lon_field = _find_coordinate_fields(reader.fieldnames)
    bbox = _bbox_from_rows(rows, lat_field, lon_field)
    geometry_types = ["Point"] if bbox else []
    crs = "EPSG:4326" if bbox else None

    return DatasetMetadata(
        path=str(path),
        format="CSV",
        feature_count=len(rows),
        geometry_types=geometry_types,
        crs=crs,
        bbox=bbox,
        fields=fields,
        sample_values=sample_values,
    )


def read_geojson(path: Path, max_rows: int = 5000) -> DatasetMetadata:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    if payload.get("type") != "FeatureCollection":
        raise DatasetReadError("GeoJSON reader expects a FeatureCollection.")

    features = payload.get("features", [])
    if not isinstance(features, list):
        raise DatasetReadError("GeoJSON 'features' must be a list.")

    rows: list[dict[str, Any]] = []
    geometry_types: Counter[str] = Counter()
    bbox_values: list[tuple[float, float]] = []

    for feature in features[:max_rows]:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties") or {}
        if isinstance(props, dict):
            rows.append({str(key): _clean_value(value) for key, value in props.items()})
        geometry = feature.get("geometry")
        if isinstance(geometry, dict):
            geometry_type = geometry.get("type")
            if isinstance(geometry_type, str):
                geometry_types[geometry_type] += 1
            bbox_values.extend(_coordinates_from_geometry(geometry))

    fieldnames = sorted({key for row in rows for key in row})
    fields = infer_field_profiles(rows, fieldnames)
    sample_values = _sample_values(rows, fieldnames)

    crs = None
    crs_payload = payload.get("crs")
    if isinstance(crs_payload, dict):
        properties = crs_payload.get("properties")
        if isinstance(properties, dict):
            crs_name = properties.get("name")
            if isinstance(crs_name, str):
                crs = crs_name

    return DatasetMetadata(
        path=str(path),
        format="GeoJSON",
        feature_count=len(features[:max_rows]),
        geometry_types=sorted(geometry_types),
        crs=crs or "EPSG:4326 (assumed GeoJSON default)",
        bbox=_bbox_from_points(bbox_values),
        fields=fields,
        sample_values=sample_values,
    )


def _find_coordinate_fields(fieldnames: list[str]) -> tuple[str | None, str | None]:
    normalized = {field.lower().strip(): field for field in fieldnames}
    lat = next((normalized[name] for name in LAT_NAMES if name in normalized), None)
    lon = next((normalized[name] for name in LON_NAMES if name in normalized), None)
    return lat, lon


def _bbox_from_rows(
    rows: list[dict[str, Any]], lat_field: str | None, lon_field: str | None
) -> tuple[float, float, float, float] | None:
    if not lat_field or not lon_field:
        return None

    points = []
    for row in rows:
        lat = _to_float(row.get(lat_field))
        lon = _to_float(row.get(lon_field))
        if lat is None or lon is None:
            continue
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            points.append((lon, lat))
    return _bbox_from_points(points)


def _bbox_from_points(points: list[tuple[float, float]]) -> tuple[float, float, float, float] | None:
    if not points:
        return None
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return (min(xs), min(ys), max(xs), max(ys))


def _coordinates_from_geometry(geometry: dict[str, Any]) -> list[tuple[float, float]]:
    coordinates = geometry.get("coordinates")
    points: list[tuple[float, float]] = []

    def visit(value: Any) -> None:
        if (
            isinstance(value, list)
            and len(value) >= 2
            and isinstance(value[0], (int, float))
            and isinstance(value[1], (int, float))
        ):
            points.append((float(value[0]), float(value[1])))
            return
        if isinstance(value, list):
            for child in value:
                visit(child)

    visit(coordinates)
    return points


def _sample_values(rows: list[dict[str, Any]], fieldnames: list[str]) -> dict[str, list[str]]:
    samples: dict[str, list[str]] = {}
    for field in fieldnames:
        values = []
        seen = set()
        for row in rows:
            value = row.get(field)
            if value in (None, ""):
                continue
            text = str(value)
            if text not in seen:
                values.append(text)
                seen.add(text)
            if len(values) >= 5:
                break
        samples[field] = values
    return samples


def _clean_value(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip()
    return value


def _to_float(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None

