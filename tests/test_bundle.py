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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "tor-exit-node-watch.json"
ACTOR_URL = "https://apify.com/benthepythondev/tor-exit-nodes-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_tor_exit_nodes.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("run_tor_exit_nodes", RUNNER_PATH)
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
        cls.real_rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Watch Tor exit nodes with Slack and Google Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        self.assertEqual(self.workflow["versionId"], "tor-exit-node-watch-v1")
        expected = {
            "Daily schedule",
            "Set watch settings",
            "Run Tor Exit Nodes Scraper",
            "Compare exit node snapshot",
            "Send Slack digest",
            "Split exit rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(
            self.workflow["connections"]["Daily schedule"]["main"][0][0]["node"],
            "Set watch settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Run Tor Exit Nodes Scraper"]["main"][0][0]["node"],
            "Compare exit node snapshot",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Compare exit node snapshot"]["main"][0]
        ]
        self.assertEqual(targets, ["Send Slack digest", "Split exit rows"])
        self.assertEqual(
            self.workflow["connections"]["Split exit rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 4)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        self.assertIn("torExitNodesSeen", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_actor_inputs(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set watch settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "maxResults": "number",
            "cidrFilter": "string",
            "watchIps": "string",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)
        self.assertEqual(assignments["maxResults"]["value"], 100)

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run Tor Exit Nodes Scraper"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/acts/benthepythondev~tor-exit-nodes-scraper/run-sync-get-dataset-items",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        body = params["body"]
        self.assertTrue(body.startswith("={{ JSON.stringify("))
        self.assertIn("maxResults", body)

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

    def test_runner_build_and_parse(self):
        self.assertEqual(self.runner.build_input(), {"maxResults": 100})
        self.assertEqual(self.runner.build_input(max_results=25), {"maxResults": 25})
        for bad in ("", 0, 1001, "abc", True, None):
            with self.assertRaises(ValueError):
                self.runner.build_input(max_results=bad)
        filters = self.runner.build_filters(
            cidr_filter="185.220.101.5/24, 171.25.193., 185.220.101.0/24, 80.67.167.81",
            watch_ips="171.25.193.25, 8.8.8.8, 171.25.193.25",
        )
        self.assertEqual(
            filters,
            {
                "cidr_filter": "185.220.101.0/24, 171.25.193., 80.67.167.81",
                "watch_ips": "171.25.193.25, 8.8.8.8",
            },
        )
        self.assertEqual(
            self.runner.build_filters(),
            {"cidr_filter": "", "watch_ips": ""},
        )
        for bad_cidr in ("185.220.101.0/33", "999.1.1.1", "185.220.101", "1.2.3.4/", "185..1."):
            with self.assertRaises(ValueError):
                self.runner.build_filters(cidr_filter=bad_cidr)
        for bad_ip in ("8.8.8", "999.1.1.1", "01.2.3.4", "example.com"):
            with self.assertRaises(ValueError):
                self.runner.build_filters(watch_ips=bad_ip)
        with self.assertRaises(ValueError):
            self.runner.build_filters(cidr_filter=",".join(f"10.0.{i}.0/24" for i in range(51)))
        with self.assertRaises(ValueError):
            self.runner.build_filters(watch_ips=",".join(f"10.0.0.{i}" for i in range(51)))
        with self.assertRaises(ValueError):
            self.runner.build_filters(cidr_filter="1" * 121)

        parsed = self.runner.parse_exits(
            self.real_rows + [
                {"status": "no_results"},
                {"ip_address": "", "source": "x"},
                {"ip_address": "999.1.1.1", "source": "x"},
                {"ip_address": "171.25.193.25", "source": "Duplicate"},
            ]
        )
        self.assertEqual(len(parsed), 5)
        self.assertEqual(
            [row["ip_address"] for row in parsed],
            [
                "80.67.167.81",
                "109.70.100.4",
                "171.25.193.25",
                "192.42.116.44",
                "192.42.116.99",
            ],
        )
        first = next(row for row in parsed if row["ip_address"] == "171.25.193.25")
        self.assertEqual(first["source"], "Tor Project Exit List")
        self.assertTrue(first["scraped_at"].startswith("2026-12-18T04:12:58"))
        self.assertEqual(len(self.runner.parse_exits({"data": [self.real_rows[0]]})), 1)
        self.assertEqual(len(self.runner.parse_exits({"items": [self.real_rows[0]]})), 1)
        self.assertEqual(
            [row["ip_address"] for row in self.runner.filter_exits(parsed, "192.42.")],
            ["192.42.116.44", "192.42.116.99"],
        )
        self.assertEqual(
            [row["ip_address"] for row in self.runner.filter_exits(parsed, "171.25.193.0/24")],
            ["171.25.193.25"],
        )
        self.assertEqual(
            [row["ip_address"] for row in self.runner.filter_exits(parsed, "80.67.167.81")],
            ["80.67.167.81"],
        )
        self.assertEqual(self.runner.filter_exits(parsed, "185.220.101.0/24"), [])
        self.assertEqual(len(self.runner.filter_exits(parsed, "")), 5)

    def test_runner_change_detection(self):
        exits = self.runner.parse_exits(self.real_rows)
        raw_ids = {row["ip_address"] for row in exits}
        changes, hits, state = self.runner.detect_changes(
            exits,
            {"nodes": {}},
            raw_count=5,
            raw_ids=raw_ids,
            max_results=10,
            watch_ips="",
            all_exits=exits,
        )
        self.assertEqual(len(changes), 5)
        self.assertEqual(hits, [])
        self.assertTrue(all(change["change_type"] == "new" for change in changes))
        self.assertEqual(len(state["nodes"]), 5)
        self.assertEqual(state["nodes"]["171.25.193.25"]["source"], "Tor Project Exit List")
        self.assertEqual(state["nodes"]["171.25.193.25"]["first_seen"], state["nodes"]["171.25.193.25"]["last_seen"])
        again, again_hits, state2 = self.runner.detect_changes(
            exits,
            state,
            raw_count=5,
            raw_ids=raw_ids,
            max_results=10,
            watch_ips="",
            all_exits=exits,
        )
        self.assertEqual(again, [])
        self.assertEqual(again_hits, [])
        self.assertEqual(state2["nodes"], state["nodes"])

        new_row = {"ip_address": "203.0.113.10", "source": "Tor Project Exit List", "scraped_at": "2026-12-19T08:00:00+00:00"}
        extended = self.runner.parse_exits(self.real_rows + [new_row])
        changes, hits, state = self.runner.detect_changes(
            extended,
            state,
            raw_count=6,
            raw_ids={row["ip_address"] for row in extended},
            max_results=10,
            watch_ips="",
            all_exits=extended,
        )
        self.assertEqual([change["ip_address"] for change in changes], ["203.0.113.10"])
        self.assertEqual(changes[0]["change_type"], "new")
        self.assertEqual(hits, [])

        first = next(row for row in self.real_rows if row["ip_address"] == "171.25.193.25")
        second = next(row for row in self.real_rows if row["ip_address"] == "80.67.167.81")
        pair = self.runner.parse_exits([first, second])
        pair_changes, _, removal_state = self.runner.detect_changes(
            pair,
            {"nodes": {}},
            raw_count=2,
            raw_ids={"171.25.193.25", "80.67.167.81"},
            max_results=10,
            all_exits=pair,
        )
        self.assertEqual(len(pair_changes), 2)
        single = self.runner.parse_exits([first])
        changes, hits, removal_state = self.runner.detect_changes(
            single,
            removal_state,
            raw_count=1,
            raw_ids={"171.25.193.25"},
            max_results=10,
            all_exits=single,
        )
        self.assertEqual([change["ip_address"] for change in changes], ["80.67.167.81"])
        self.assertEqual(changes[0]["change_type"], "removed")
        self.assertNotIn("80.67.167.81", removal_state["nodes"])
        changes, _, removal_state = self.runner.detect_changes(
            pair,
            removal_state,
            raw_count=2,
            raw_ids={"171.25.193.25", "80.67.167.81"},
            max_results=10,
            all_exits=pair,
        )
        self.assertEqual(changes[0]["ip_address"], "80.67.167.81")
        self.assertEqual(changes[0]["change_type"], "new")

        _, _, capped_state = self.runner.detect_changes(
            pair,
            {"nodes": {}},
            raw_count=2,
            raw_ids={"171.25.193.25", "80.67.167.81"},
            max_results=10,
            all_exits=pair,
        )
        capped, _, capped_state = self.runner.detect_changes(
            single,
            capped_state,
            raw_count=1,
            raw_ids={"171.25.193.25"},
            max_results=1,
            all_exits=single,
        )
        self.assertEqual(capped, [])
        self.assertIn("80.67.167.81", capped_state["nodes"])
        empty, _, capped_state = self.runner.detect_changes(
            [],
            capped_state,
            raw_count=0,
            raw_ids=set(),
            max_results=10,
            all_exits=[],
        )
        self.assertEqual(empty, [])
        self.assertIn("80.67.167.81", capped_state["nodes"])

        _, _, filter_state = self.runner.detect_changes(
            pair,
            {"nodes": {}},
            raw_count=2,
            raw_ids={"171.25.193.25", "80.67.167.81"},
            max_results=10,
            all_exits=pair,
        )
        filtered, _, filter_state = self.runner.detect_changes(
            single,
            filter_state,
            raw_count=2,
            raw_ids={"171.25.193.25", "80.67.167.81"},
            max_results=10,
            all_exits=pair,
        )
        self.assertEqual(filtered, [])
        self.assertIn("80.67.167.81", filter_state["nodes"])

        watch_changes, watch_hits, watch_state = self.runner.detect_changes(
            pair,
            {"nodes": {}},
            raw_count=2,
            raw_ids={"171.25.193.25", "80.67.167.81"},
            max_results=10,
            watch_ips="171.25.193.25, 8.8.8.8",
            all_exits=pair,
        )
        self.assertEqual(watch_hits, ["171.25.193.25"])
        self.assertTrue(next(row for row in watch_changes if row["ip_address"] == "171.25.193.25")["watchlisted"])
        self.assertFalse(next(row for row in watch_changes if row["ip_address"] == "80.67.167.81")["watchlisted"])
        no_changes, watch_hits, watch_state = self.runner.detect_changes(
            pair,
            watch_state,
            raw_count=2,
            raw_ids={"171.25.193.25", "80.67.167.81"},
            max_results=10,
            watch_ips="171.25.193.25, 8.8.8.8",
            all_exits=pair,
        )
        self.assertEqual(no_changes, [])
        self.assertEqual(watch_hits, ["171.25.193.25"])
        with self.assertRaises(ValueError):
            self.runner.detect_changes(pair, {"nodes": {}}, raw_count=2, raw_ids=set(), max_results=10, watch_ips="8.8.8")

        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "nested" / "state.json"
            self.runner.save_state(state_path, watch_state)
            roundtrip = self.runner.load_state(state_path)
            self.assertEqual(roundtrip, watch_state)
            self.assertEqual(self.runner.load_state(pathlib.Path(tmp) / "missing.json"), {"nodes": {}})
            bad = pathlib.Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            self.assertEqual(self.runner.load_state(bad), {"nodes": {}})

    def test_runner_format_digest(self):
        exits = self.runner.parse_exits(self.real_rows)
        changes, _, state = self.runner.detect_changes(
            exits,
            {"nodes": {}},
            raw_count=5,
            raw_ids={row["ip_address"] for row in exits},
            max_results=10,
            all_exits=exits,
        )
        digest = self.runner.format_digest(changes, [])
        self.assertEqual(self.runner.format_subject(changes, []), "Tor exit node update: 5 new")
        self.assertIn("Tor exit node update: 5 new", digest)
        self.assertIn("80.67.167.81 (new)", digest)
        self.assertIn("source Tor Project Exit List", digest)
        self.assertIn(ACTOR_URL, digest)
        self.assertEqual(self.runner.format_digest([], []), "Tor exit nodes: 0 changes")
        self.assertEqual(self.runner.change_counts(changes), {"new": 5, "removed": 0})
        self.assertEqual(
            self.runner.format_subject([], ["171.25.193.25"]),
            "Tor exit node watchlist hit: 1 active",
        )
        watch_digest = self.runner.format_digest([], ["171.25.193.25"])
        self.assertIn("Watchlist hits (1): 171.25.193.25", watch_digest)
        removed_digest = self.runner.format_digest([
            {
                "ip_address": "80.67.167.81",
                "source": "Tor Project Exit List",
                "change_type": "removed",
                "watchlisted": False,
                "first_seen": "2026-12-17T08:00:00+00:00",
                "last_seen": "2026-12-17T08:00:00+00:00",
            }
        ], [])
        self.assertIn("Tor exit node update: 1 removed", removed_digest)
        self.assertIn("80.67.167.81 (removed)", removed_digest)

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--max-results", "25",
                "--cidr-filter", "185.220., 171.25.193.0/24",
                "--watch-ips", "171.25.193.25, 8.8.8.8",
                "--state-file", "state.json",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["input"], {"maxResults": 25})
        self.assertEqual(data["state_file"], "state.json")
        self.assertEqual(
            data["filters"],
            {"cidr_filter": "185.220., 171.25.193.0/24", "watch_ips": "171.25.193.25, 8.8.8.8"},
        )

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_endpoint(self):
        captured = {}
        rows = self.real_rows

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                captured["path"] = self.path
                captured["auth"] = self.headers.get("Authorization")
                captured["probe"] = self.headers.get("X-IE-Probe")
                captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                payload = json.dumps(rows).encode("utf-8")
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
                out_path = pathlib.Path(tmp) / "exits.json"
                gh_path = pathlib.Path(tmp) / "github-output.txt"
                state_path = pathlib.Path(tmp) / "state.json"
                env = {k: v for k, v in os.environ.items() if k not in ("APIFY_TOKEN", "TOR_EXIT_APIFY_TOKEN")}
                args = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                    "--max-results", "10",
                    "--cidr-filter", "171.25.193.0/24",
                    "--watch-ips", "171.25.193.25",
                    "--state-file", str(state_path),
                    "--output", str(out_path),
                    "--github-output", str(gh_path),
                    "--probe",
                ]
                proc = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(captured["auth"], "Bearer test-token")
                self.assertEqual(captured["probe"], "1")
                self.assertIn("timeout=300", captured["path"])
                self.assertEqual(captured["body"], {"maxResults": 10})
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual([row["ip_address"] for row in written], ["171.25.193.25"])
                self.assertEqual(written[0]["change_type"], "new")
                self.assertTrue(written[0]["watchlisted"])
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("count=1", gh_text)
                self.assertIn("new_count=1", gh_text)
                self.assertIn("removed_count=0", gh_text)
                self.assertIn("watchlist_hit_count=1", gh_text)
                self.assertIn("output_path=", gh_text)
                self.assertIn("TOREXIT_EOF", gh_text)
                self.assertIn("WATCHLIST HIT", gh_text)
                saved_state = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(len(saved_state["nodes"]), 1)
                self.assertIn("171.25.193.25", saved_state["nodes"])
                proc2 = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env)
                self.assertEqual(proc2.returncode, 0, proc2.stderr)
                self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")), [])
                self.assertIn("Tor exit node watchlist hit: 1 active", proc2.stdout)
                self.assertIn("Watchlist hits (1): 171.25.193.25", proc2.stdout)
                self.assertEqual(len(json.loads(state_path.read_text(encoding="utf-8"))["nodes"]), 1)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":{"message":"actor failed"}}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                state_path = pathlib.Path(tmp) / "state.json"
                original = json.dumps({"nodes": {"171.25.193.25": {"ip_address": "171.25.193.25", "source": "Keep"}}})
                state_path.write_text(original, encoding="utf-8")
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--token", "test-token",
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                        "--state-file", str(state_path),
                        "--output", str(pathlib.Path(tmp) / "exits.json"),
                    ],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=60,
                )
                self.assertEqual(proc.returncode, 1)
                self.assertIn("HTTP 500", proc.stderr)
                self.assertEqual(state_path.read_text(encoding="utf-8"), original)
        finally:
            server.shutdown()
            server.server_close()

    def test_committed_real_run_and_snapshot(self):
        rows = self.real_rows
        self.assertEqual(len(rows), 5)
        required = {"ip_address", "source", "scraped_at"}
        for row in rows:
            self.assertTrue(required.issubset(row), required - set(row))
            self.assertNotEqual(row.get("status"), "no_results")
        ips = {row["ip_address"] for row in rows}
        self.assertEqual(
            ips,
            {"171.25.193.25", "80.67.167.81", "109.70.100.4", "192.42.116.99", "192.42.116.44"},
        )
        self.assertTrue(all(row["source"] == "Tor Project Exit List" for row in rows))
        input_data = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(input_data, {"maxResults": 5})
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/tor-exit-nodes-scraper")
        self.assertEqual(snapshot["actor_id"], "4PKWnQDGJsia8khir")
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        prices = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertIn("apify-actor-start", prices)
        self.assertIn("apify-default-dataset-item", prices)
        self.assertEqual(prices["apify-actor-start"], 0.00005)
        self.assertEqual(prices["apify-default-dataset-item"], 0.003)

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("n8n", readme)
        self.assertIn(ACTOR_URL, readme)
        self.assertIn("Import from File", readme)
        self.assertIn("Authorization: Bearer", readme)
        self.assertIn("GitHub Action", readme)
        self.assertIn("FAQ", readme)
        self.assertIn("Creative Commons", readme)
        self.assertIn("not affiliated", readme)
        self.assertNotIn("OPENAI_API_KEY", readme)
        self.assertNotIn("ANTHROPIC_API_KEY", readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("n8n", llms)
        self.assertIn(ACTOR_URL, llms)
        self.assertIn("tor-exit-node-watch.json", llms)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        self.assertIn("using: composite", action)
        self.assertIn("apify_token", action)
        self.assertIn("github.action_path", action)
        self.assertIn("output_path", action)
        self.assertIn("state_file", action)
        self.assertIn("max_results", action)
        self.assertIn("cidr_filter", action)
        self.assertIn("watch_ips", action)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for heading in (
            "# Listing research:", "## Search terms", "## Rivals", "## Applied",
            "## Feature baseline", "## AI search",
        ):
            self.assertIn(heading, listing)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for heading in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(heading, launch)
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in (
                "github.io", "stripe.com", "gumroad.com", "rapidapi.com",
                "paypal.com", "lemonsqueezy", "apify_api_", "whop.com",
                "api.market", "mcpize", "listingrail",
            ):
                self.assertNotIn(bad, text.lower(), f"{bad} in {path.relative_to(ROOT)}")
            if path.suffix != ".json":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
