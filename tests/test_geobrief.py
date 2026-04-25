from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer

from geobrief.pipeline import analyze_dataset
from geobrief.questions import assess_user_question
from geobrief.report import render_question_assessment, render_report
from geobrief.web import GeoBriefWebHandler


ROOT = Path(__file__).resolve().parents[1]


class GeoBriefTests(unittest.TestCase):
    def test_csv_analysis_detects_spatial_semantics(self) -> None:
        report = analyze_dataset(str(ROOT / "sample_data" / "public_facilities.csv"))

        self.assertEqual(report.metadata.format, "CSV")
        self.assertEqual(report.metadata.feature_count, 5)
        self.assertEqual(report.metadata.geometry_types, ["Point"])
        self.assertIn("public services", report.semantic_profile.likely_theme)
        self.assertTrue(any(q.status == "answerable" for q in report.questions))

    def test_geojson_analysis_detects_polygon_and_time(self) -> None:
        report = analyze_dataset(str(ROOT / "sample_data" / "parks.geojson"))
        roles = {field.inferred_role for field in report.metadata.fields}

        self.assertEqual(report.metadata.format, "GeoJSON")
        self.assertEqual(report.metadata.geometry_types, ["Polygon"])
        self.assertIn("time", roles)
        self.assertIsNotNone(report.metadata.bbox)

    def test_json_report_is_machine_readable(self) -> None:
        report = analyze_dataset(str(ROOT / "sample_data" / "public_facilities.csv"))
        payload = json.loads(render_report(report, "json"))

        self.assertEqual(payload["metadata"]["format"], "CSV")
        self.assertIn("questions", payload)

    def test_markdown_report_contains_answerability(self) -> None:
        report = analyze_dataset(str(ROOT / "sample_data" / "public_facilities.csv"))
        markdown = render_report(report, "markdown")

        self.assertIn("# GeoBrief Report", markdown)
        self.assertIn("Question Discovery", markdown)
        self.assertIn("answerable", markdown)

    def test_user_question_assessment_detects_missing_population(self) -> None:
        report = analyze_dataset(str(ROOT / "sample_data" / "public_facilities.csv"))
        assessment = assess_user_question(
            report.metadata,
            "Which districts are underserved relative to population?",
        )

        self.assertEqual(assessment.status, "partially_answerable")
        self.assertIn("population", assessment.missing)
        self.assertIn("equity", assessment.category)

    def test_user_question_assessment_renders_json(self) -> None:
        report = analyze_dataset(str(ROOT / "sample_data" / "public_facilities.csv"))
        assessment = assess_user_question(report.metadata, "Where are the facilities located?")
        payload = json.loads(render_question_assessment(assessment, "json"))

        self.assertEqual(payload["status"], "answerable")
        self.assertEqual(payload["category"], "descriptive")


class GeoBriefWebTests(unittest.TestCase):
    server: ThreadingHTTPServer
    thread: threading.Thread
    base_url: str

    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), GeoBriefWebHandler)
        host, port = self.server.server_address
        self.base_url = f"http://{host}:{port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_frontend_page_is_served(self) -> None:
        html = self._get("/geobrief")

        self.assertIn("<title>GeoBrief</title>", html)
        self.assertIn("Question Discovery", html)

    def test_tools_homepage_is_served(self) -> None:
        html = self._get("/")

        self.assertIn("<title>GIS Tools Lab</title>", html)
        self.assertIn("GeoBrief", html)

    def test_analyze_api_returns_semantic_profile(self) -> None:
        payload = self._post("/api/analyze", {"sample": "public_facilities.csv"})

        self.assertEqual(payload["metadata"]["format"], "CSV")
        self.assertIn("public services", payload["semantic_profile"]["likely_theme"])

    def test_ask_api_returns_missing_population(self) -> None:
        payload = self._post(
            "/api/ask",
            {
                "sample": "public_facilities.csv",
                "question": "Which districts are underserved relative to population?",
            },
        )

        self.assertEqual(payload["assessment"]["status"], "partially_answerable")
        self.assertIn("population", payload["assessment"]["missing"])

    def _get(self, path: str) -> str:
        with urllib.request.urlopen(f"{self.base_url}{path}", timeout=5) as response:
            return response.read().decode("utf-8")

    def _post(self, path: str, payload: dict[str, str]) -> dict[str, object]:
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
