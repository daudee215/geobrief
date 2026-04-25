from __future__ import annotations

import json
import mimetypes
import tempfile
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from geobrief.pipeline import analyze_dataset
from geobrief.questions import assess_user_question
from geobrief.readers import DatasetReadError


ROOT = Path(__file__).resolve().parents[1]
SITE_DIR = ROOT / "site"
SAMPLE_DIR = ROOT / "sample_data"
ALLOWED_SUFFIXES = {".csv", ".geojson", ".json"}


def run_server(host: str = "127.0.0.1", port: int = 8765) -> None:
    server = ThreadingHTTPServer((host, port), GeoBriefWebHandler)
    print(f"GeoBrief web server running at http://{host}:{port}/geobrief")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nGeoBrief web server stopped.")
    finally:
        server.server_close()


class GeoBriefWebHandler(BaseHTTPRequestHandler):
    server_version = "GeoBriefWeb/0.1"

    def do_GET(self) -> None:
        if self.path in {"/", "/tools", "/tools/"}:
            self._serve_file(ROOT / "index.html", "text/html; charset=utf-8")
            return
        if self.path in {"/geobrief", "/geobrief/", "/site/geobrief.html"}:
            self._serve_file(SITE_DIR / "geobrief.html", "text/html; charset=utf-8")
            return
        if self.path == "/api/samples":
            samples = sorted(path.name for path in SAMPLE_DIR.iterdir() if path.suffix.lower() in ALLOWED_SUFFIXES)
            self._send_json({"samples": samples})
            return
        if self.path.startswith("/assets/"):
            relative = self.path.removeprefix("/assets/")
            self._serve_static_asset(SITE_DIR / "assets" / relative)
            return
        if self.path.startswith("/site/assets/"):
            relative = self.path.removeprefix("/site/assets/")
            self._serve_static_asset(SITE_DIR / "assets" / relative)
            return
        if self.path.startswith("/sample_data/"):
            relative = Path(self.path.removeprefix("/sample_data/")).name
            self._serve_sample(SAMPLE_DIR / relative)
            return
        self._send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        try:
            payload = self._read_json()
            if self.path == "/api/analyze":
                report = _analyze_payload(payload)
                self._send_json(report)
                return
            if self.path == "/api/ask":
                question = str(payload.get("question") or "").strip()
                if not question:
                    self._send_error(HTTPStatus.BAD_REQUEST, "Question is required.")
                    return
                report = _analyze_payload(payload)
                assessment = assess_user_question_from_payload(payload, question)
                self._send_json(
                    {
                        "assessment": asdict(assessment),
                        "semantic_profile": report["semantic_profile"],
                        "metadata": report["metadata"],
                    }
                )
                return
            self._send_error(HTTPStatus.NOT_FOUND, "Not found")
        except (DatasetReadError, ValueError, OSError) as exc:
            self._send_error(HTTPStatus.BAD_REQUEST, str(exc))
        except json.JSONDecodeError:
            self._send_error(HTTPStatus.BAD_REQUEST, "Request body must be valid JSON.")

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8")
        payload = json.loads(body or "{}")
        if not isinstance(payload, dict):
            raise ValueError("Request body must be a JSON object.")
        return payload

    def _serve_static_asset(self, path: Path) -> None:
        resolved = path.resolve()
        if SITE_DIR.resolve() not in resolved.parents:
            self._send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return
        content_type = mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
        self._serve_file(resolved, content_type)

    def _serve_sample(self, path: Path) -> None:
        resolved = path.resolve()
        if SAMPLE_DIR.resolve() not in resolved.parents or resolved.suffix.lower() not in ALLOWED_SUFFIXES:
            self._send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return
        content_type = mimetypes.guess_type(resolved.name)[0] or "text/plain"
        self._serve_file(resolved, content_type)

    def _serve_file(self, path: Path, content_type: str) -> None:
        if not path.exists() or not path.is_file():
            self._send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_error(self, status: HTTPStatus, message: str) -> None:
        self._send_json({"error": message}, status)


def assess_user_question_from_payload(payload: dict[str, Any], question: str):
    with _payload_path(payload) as path:
        report = analyze_dataset(str(path))
        return assess_user_question(report.metadata, question)


def _analyze_payload(payload: dict[str, Any]) -> dict[str, Any]:
    with _payload_path(payload) as path:
        report = analyze_dataset(str(path))
        result = report.to_dict()
        result["display_name"] = payload.get("sample") or payload.get("filename") or path.name
        return result


class _payload_path:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.temp_dir: tempfile.TemporaryDirectory[str] | None = None
        self.path: Path | None = None

    def __enter__(self) -> Path:
        sample = self.payload.get("sample")
        if sample:
            sample_name = Path(str(sample)).name
            sample_path = (SAMPLE_DIR / sample_name).resolve()
            if SAMPLE_DIR.resolve() not in sample_path.parents or not sample_path.exists():
                raise ValueError("Unknown sample dataset.")
            self.path = sample_path
            return sample_path

        filename = Path(str(self.payload.get("filename") or "upload.csv")).name
        suffix = Path(filename).suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            raise ValueError("Only CSV, GeoJSON, and JSON files are supported.")

        content = self.payload.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("File content is required.")

        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / filename
        self.path.write_text(content, encoding="utf-8")
        return self.path

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        if self.temp_dir is not None:
            self.temp_dir.cleanup()
