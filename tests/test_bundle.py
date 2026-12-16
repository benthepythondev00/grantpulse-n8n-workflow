#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "grantpulse-grant-monitor.json"
SERVICE_URL = "https://grants.listingrail.com"
RUNNER_PATH = ROOT / "scripts" / "run_grantpulse_grants.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("run_grantpulse_grants", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.runner = load_runner()

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Send new US federal grants digest to Slack and Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        expected = {
            "Daily schedule",
            "Set search settings",
            "Run GrantPulse search",
            "Keep new grants and build digest",
            "Send Slack digest",
            "Split grant rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(
            self.workflow["connections"]["Daily schedule"]["main"][0][0]["node"],
            "Set search settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Set search settings"]["main"][0][0]["node"],
            "Run GrantPulse search",
        )
        self.assertEqual(
            self.workflow["connections"]["Run GrantPulse search"]["main"][0][0]["node"],
            "Keep new grants and build digest",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Keep new grants and build digest"]["main"][0]
        ]
        self.assertEqual(targets, ["Send Slack digest", "Split grant rows"])
        self.assertEqual(
            self.workflow["connections"]["Split grant rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 4)
        all_text = json.dumps(self.workflow)
        self.assertIn(SERVICE_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("gp_live_", all_text)
        self.assertIn("X-API-Key", all_text)
        self.assertIn("Powered by GrantPulse", all_text)
        self.assertIn("Grants.gov", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_api_query(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set search settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "q": "string",
            "eligibility": "string",
            "category": "string",
            "agency": "string",
            "closingWithinDays": "number",
            "minCeiling": "number",
            "sort": "string",
            "limit": "number",
            "minAgencyMedian": "number",
            "apiKey": "string",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)

    def test_http_node_maps_inputs_to_grantpulse_api(self):
        params = self.nodes["Run GrantPulse search"]["parameters"]
        self.assertEqual(params["method"], "GET")
        url_expression = params["url"]
        self.assertTrue(url_expression.startswith("={{") and url_expression.endswith("}}"))
        self.assertIn("https://grants.listingrail.com/api/grants?", url_expression)
        for field in ("q", "eligibility", "category", "agency", "closing_within_days", "min_ceiling", "sort", "limit"):
            self.assertIn(field, url_expression)
        headers = params["headerParameters"]["parameters"]
        self.assertEqual(headers[0]["name"], "X-API-Key")
        self.assertEqual(headers[0]["value"], "={{ $json.apiKey }}")

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_query_and_validation(self):
        query = self.runner.build_query(
            q="education",
            eligibility="nonprofit-501c3",
            category="science-technology-grants",
            agency="National Institutes of Health",
            closing_within_days=120,
            min_ceiling=250000,
            sort="ceiling_desc",
            limit=50,
        )
        self.assertEqual(
            query,
            {
                "sort": "ceiling_desc",
                "limit": 50,
                "q": "education",
                "eligibility": "nonprofit-501c3",
                "category": "science-technology-grants",
                "agency": "National Institutes of Health",
                "closing_within_days": 120,
                "min_ceiling": 250000.0,
            },
        )
        minimal = self.runner.build_query()
        self.assertEqual(minimal, {"sort": "close_date", "limit": 25})
        for bad in (
            {"q": "x" * 161},
            {"eligibility": "not-a-real-type"},
            {"category": "x" * 81},
            {"agency": "x" * 121},
            {"sort": "newest_first"},
            {"limit": 0},
            {"limit": 5001},
            {"limit": "abc"},
            {"limit": True},
            {"closing_within_days": 0},
            {"closing_within_days": 366},
            {"closing_within_days": "soon"},
            {"closing_within_days": True},
            {"min_ceiling": -1},
            {"min_ceiling": "lots"},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_query(**bad)

    def test_runner_parse_and_normalize(self):
        rows = [
            {
                "id": "359782",
                "opp_number": "HR001125S0011",
                "title": "TTO Office Wide (OW) BAA 2025",
                "agency_name": "DARPA - Tactical Technology Office",
                "agency_slug": "darpa-tactical-technology-office",
                "category_name": "Cross-Agency Federal Grants",
                "eligibility_tags": ["higher-ed", " nonprofit-501c3 ", ""],
                "award_ceiling": "500000",
                "award_floor": None,
                "estimated_funding": None,
                "agency_historical_median": 620000.0,
                "close_date": "2026-12-22",
                "days_until_close": 6,
                "closing_soon": True,
                "cost_sharing": False,
                "cfda_list": ["12.910"],
                "official_url": "https://www.grants.gov/search-results-detail/359782",
                "synopsis": "Federal funding opportunity.",
                "updated_at": "2026-12-15T23:11:27+00:00",
            },
            {
                "id": "361080",
                "title": "",
                "eligibility_tags": [],
                "agency_historical_median": None,
                "close_date": "2027-01-01",
                "days_until_close": 16,
                "cost_sharing": True,
            },
            {"id": ""},
            "not a row",
        ]
        grants = self.runner.parse_grants({"total": 2, "items": rows})
        self.assertEqual([row["grant_id"] for row in grants], ["359782", "361080"])
        first = grants[0]
        self.assertEqual(first["eligibility_tags"], ["higher-ed", "nonprofit-501c3"])
        self.assertEqual(first["eligibility_text"], "higher-ed, nonprofit-501c3")
        self.assertEqual(first["award_ceiling"], 500000.0)
        self.assertEqual(first["cfda_text"], "12.910")
        self.assertEqual(first["agency_historical_median"], 620000.0)
        self.assertTrue(first["closing_soon"])
        self.assertFalse(first["cost_sharing"])
        second = grants[1]
        self.assertEqual(second["title"], "Untitled grant")
        self.assertIsNone(second["agency_historical_median"])
        self.assertIsNone(second["award_ceiling"])
        self.assertTrue(second["cost_sharing"])
        self.assertEqual(grants[0]["days_until_close"], 6)
        no_cost = self.runner.parse_grants({"items": rows}, exclude_cost_sharing=True)
        self.assertEqual([row["grant_id"] for row in no_cost], ["359782"])
        high_median = self.runner.parse_grants(rows, min_agency_median=500000)
        self.assertEqual([row["grant_id"] for row in high_median], ["359782"])
        self.assertEqual(len(self.runner.parse_grants([rows[0]])), 1)

    def test_runner_dedupe_state_and_digest(self):
        rows = [
            {"grant_id": "1", "title": "Alpha", "agency_name": "Agency A", "close_date": "2026-12-22", "days_until_close": 6, "agency_historical_median": 620000.0, "official_url": "https://www.grants.gov/search-results-detail/1"},
            {"grant_id": "2", "title": "Beta", "agency_name": "Agency B", "close_date": "2026-12-31", "days_until_close": 15, "agency_historical_median": 280000.0, "official_url": "https://www.grants.gov/search-results-detail/2"},
        ]
        now = 1_800_000_000.0
        fresh, seen = self.runner.filter_new_grants(rows, {}, now=now)
        self.assertEqual([row["grant_id"] for row in fresh], ["1", "2"])
        self.assertEqual(set(seen), {"1", "2"})
        again, seen = self.runner.filter_new_grants(rows, seen, now=now + 3600)
        self.assertEqual(again, [])
        stale = {"1": now - 40 * 86400, "old": now - 40 * 86400}
        fresh, pruned = self.runner.filter_new_grants(rows[:1], stale, now=now, dedupe_days=30)
        self.assertEqual([row["grant_id"] for row in fresh], ["1"])
        self.assertNotIn("old", pruned)
        self.assertEqual(pruned["1"], now)
        scope = self.runner.build_scope(
            {"eligibility": "nonprofit-501c3", "closing_within_days": 60, "sort": "close_date"}
        )
        self.assertEqual(scope, "eligibility nonprofit-501c3 | closing within 60 days | sort close_date")
        digest = self.runner.format_digest(rows, scope)
        self.assertIn("GrantPulse grants: 2 new grants (eligibility nonprofit-501c3 | closing within 60 days | sort close_date)", digest)
        self.assertIn("1. Alpha\nAgency A | closes 2026-12-22 (6 days left) | agency median $620,000", digest)
        self.assertIn("https://www.grants.gov/search-results-detail/1", digest)
        self.assertIn("Powered by GrantPulse: https://grants.listingrail.com", digest)
        single = self.runner.format_digest(rows[:1])
        self.assertIn("GrantPulse grants: 1 new grant", single)
        self.assertIn("GrantPulse grants: 0 new grants", self.runner.format_digest([]))

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--q", "education", "--eligibility", "nonprofit-501c3",
                "--closing-within-days", "90", "--min-ceiling", "100000",
                "--sort", "ceiling_desc", "--limit", "7",
                "--only-new", "--min-agency-median", "250000",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(
            data["query"],
            {
                "sort": "ceiling_desc",
                "limit": 7,
                "q": "education",
                "eligibility": "nonprofit-501c3",
                "closing_within_days": 90,
                "min_ceiling": 100000.0,
            },
        )
        self.assertEqual(
            data["filters"],
            {
                "onlyNew": True,
                "dedupeDays": 30,
                "excludeCostSharing": False,
                "minAgencyMedian": 250000.0,
            },
        )

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_grantpulse_endpoint(self):
        captured = []
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        raw_rows = []
        for row in rows:
            raw = dict(row)
            raw["id"] = raw.pop("grant_id")
            raw.pop("eligibility_text", None)
            raw.pop("cfda_text", None)
            raw_rows.append(raw)

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                params = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
                captured.append(
                    {
                        "path": parsed.path,
                        "params": params,
                        "api_key": self.headers.get("X-API-Key"),
                        "probe": self.headers.get("X-IE-Probe"),
                    }
                )
                payload = json.dumps({"total": len(raw_rows), "limit": len(raw_rows), "offset": 0, "items": raw_rows}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "grants.json"
                csv_path = pathlib.Path(tmp) / "grants.csv"
                state_path = pathlib.Path(tmp) / "seen.json"
                gh_path = pathlib.Path(tmp) / "github-output.txt"
                env = {k: v for k, v in os.environ.items() if not k.startswith("GRANTPULSE_")}
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--api-key", "test-key",
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/api/grants",
                        "--q", "education",
                        "--eligibility", "nonprofit-501c3",
                        "--closing-within-days", "120",
                        "--sort", "close_date",
                        "--limit", "5",
                        "--only-new",
                        "--state-path", str(state_path),
                        "--output", str(out_path),
                        "--csv-output", str(csv_path),
                        "--github-output", str(gh_path),
                        "--probe",
                    ],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=60,
                    env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(len(captured), 1)
                self.assertEqual(captured[0]["path"], "/api/grants")
                self.assertEqual(
                    captured[0]["params"],
                    {
                        "q": "education",
                        "eligibility": "nonprofit-501c3",
                        "closing_within_days": "120",
                        "sort": "close_date",
                        "limit": "5",
                    },
                )
                self.assertEqual(captured[0]["api_key"], "test-key")
                self.assertEqual(captured[0]["probe"], "1")
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(written), 5)
                self.assertEqual(written[0]["grant_id"], "359782")
                csv_text = csv_path.read_text(encoding="utf-8")
                self.assertIn("grant_id,opp_number,title", csv_text)
                self.assertIn("359782,HR001125S0011", csv_text)
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("count=5", gh_text)
                self.assertIn("output_path=", gh_text)
                self.assertIn("csv_path=", gh_text)
                self.assertIn("GP_EOF", gh_text)

                # Second run with only_new keeps the seen IDs and writes an empty result.
                captured.clear()
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/api/grants",
                        "--eligibility", "nonprofit-501c3",
                        "--closing-within-days", "120",
                        "--limit", "5",
                        "--only-new",
                        "--state-path", str(state_path),
                        "--output", str(out_path),
                        "--csv-output", str(csv_path),
                    ],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=60,
                    env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")), [])
                seen = json.loads(state_path.read_text(encoding="utf-8"))["seen"]
                self.assertEqual(set(seen), {row["grant_id"] for row in rows})
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_paginates_limits_above_200(self):
        pages = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                params = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items()}
                pages.append(params)
                offset = int(params.get("offset", "0"))
                size = int(params["limit"])
                start = offset
                chunk = [
                    {
                        "id": str(index + 1),
                        "title": f"Grant {index + 1}",
                        "agency_name": "Agency",
                        "close_date": "2027-01-01",
                        "days_until_close": 16,
                        "eligibility_tags": ["nonprofit-501c3"],
                        "official_url": f"https://www.grants.gov/search-results-detail/{index + 1}",
                    }
                    for index in range(start, min(start + size, 205))
                ]
                payload = json.dumps({"total": 205, "limit": size, "offset": offset, "items": chunk}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "grants.json"
                csv_path = pathlib.Path(tmp) / "grants.csv"
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/api/grants",
                        "--limit", "205",
                        "--eligibility", "nonprofit-501c3",
                        "--output", str(out_path),
                        "--csv-output", str(csv_path),
                    ],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=60,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(len(pages), 2)
                self.assertEqual(pages[0]["limit"], "200")
                self.assertNotIn("offset", pages[0])
                self.assertEqual(pages[1]["limit"], "5")
                self.assertEqual(pages[1]["offset"], "200")
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(written), 205)
                self.assertEqual(written[-1]["grant_id"], "205")
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure(self):
        for status, expected in ((500, "HTTP 500"), (401, "check the API key")):
            class Handler(BaseHTTPRequestHandler):
                def do_GET(self):
                    payload = b'{"detail":"upstream error"}'
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)

                def log_message(self, *args):
                    pass

            server = self._serve(Handler)
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    proc = subprocess.run(
                        [
                            sys.executable, str(RUNNER_PATH),
                            "--endpoint", f"http://127.0.0.1:{server.server_port}/api/grants",
                            "--output", str(pathlib.Path(tmp) / "grants.json"),
                            "--csv-output", str(pathlib.Path(tmp) / "grants.csv"),
                        ],
                        cwd=ROOT,
                        text=True,
                        capture_output=True,
                        timeout=60,
                    )
                    self.assertEqual(proc.returncode, 1)
                    self.assertIn(expected, proc.stderr)
            finally:
                server.shutdown()
                server.server_close()

    def test_committed_real_run_and_snapshot(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 5)
        required = {
            "grant_id", "opp_number", "title", "agency_name", "agency_slug",
            "category_name", "eligibility_tags", "eligibility_text", "award_ceiling",
            "award_floor", "estimated_funding", "agency_historical_median", "close_date",
            "days_until_close", "closing_soon", "cost_sharing", "cfda_list", "cfda_text",
            "official_url", "synopsis", "updated_at",
        }
        for row in rows:
            self.assertTrue(required.issubset(row), required - set(row))
            self.assertTrue(row["official_url"].startswith("https://www.grants.gov/"))
            self.assertGreater(row["days_until_close"], 0)
        self.assertEqual(rows[0]["grant_id"], "359782")
        self.assertEqual(rows[0]["agency_historical_median"], 620000.0)
        titles = {row["title"] for row in rows}
        self.assertIn("TTO Office Wide (OW) BAA 2025", titles)
        self.assertIn("ERDC Broad Agency Announcement", titles)
        input_data = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(
            input_data,
            {
                "q": "",
                "eligibility": "nonprofit-501c3",
                "closing_within_days": 120,
                "min_ceiling": None,
                "sort": "close_date",
                "limit": 5,
            },
        )
        snapshot = json.loads((ROOT / "data" / "service.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["service"], "grantpulse")
        self.assertEqual(snapshot["base_url"], SERVICE_URL)
        plans = snapshot["pricing_plans"]
        self.assertEqual(plans["solo"]["price_usd"], 79.0)
        self.assertEqual(plans["solo_annual"]["price_usd"], 790.0)
        self.assertEqual(plans["team"]["price_usd"], 149.0)
        self.assertEqual(plans["team_annual"]["price_usd"], 1490.0)
        self.assertEqual(plans["solo"]["interval"], "month")
        self.assertEqual(plans["solo_annual"]["interval"], "year")
        eligibility = [item["value"] for item in snapshot["eligibility_options"]]
        self.assertIn("nonprofit-501c3", eligibility)
        self.assertIn("small-business-sbir", eligibility)
        self.assertFalse(snapshot["free_tier"]["api_key_required"])

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("n8n", readme)
        self.assertIn(SERVICE_URL, readme)
        self.assertIn("Import from File", readme)
        self.assertIn("X-API-Key", readme)
        self.assertIn("GitHub Action", readme)
        self.assertIn("FAQ", readme)
        self.assertIn("This product uses the Grants.gov API but is not endorsed or certified by the U.S. Department of Health and Human Services.", readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("n8n", llms)
        self.assertIn(SERVICE_URL, llms)
        self.assertIn("GitHub Action", llms)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        self.assertIn("using: composite", action)
        self.assertIn("github.action_path", action)
        self.assertIn("GRANTPULSE_API_KEY", action)
        self.assertIn("closing_within_days", action)
        self.assertIn("output_path", action)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for heading in ("# Listing research:", "## Search terms", "## Rivals", "## Applied", "## Feature baseline", "## AI search"):
            self.assertIn(heading, listing)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for heading in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(heading, launch)
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts:
                continue
            if "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in ("github.io", "stripe.com", "gumroad.com", "rapidapi.com", "paypal.com", "lemonsqueezy", "apify_api_"):
                self.assertNotIn(bad, text.lower(), f"{bad} in {path.relative_to(ROOT)}")
            if path.suffix != ".json":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
