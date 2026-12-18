#!/usr/bin/env python3
"""Run the Tor Exit Nodes Scraper Apify Actor and report new, removed or watched exits.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~tor-exit-nodes-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/tor-exit-nodes-scraper"
DEFAULT_MAX_RESULTS = 100
IPV4_RE = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$")
SNAPSHOT_FIELDS = (
    "ip_address",
    "source",
    "scraped_at",
    "watchlisted",
    "first_seen",
    "last_seen",
)


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _octet_ok(part: str) -> bool:
    return bool(re.fullmatch(r"\d{1,3}", part)) and str(int(part)) == part and int(part) <= 255


def is_ipv4(value: object) -> bool:
    text = clean(value)
    match = IPV4_RE.fullmatch(text)
    if not match:
        return False
    return all(_octet_ok(part) for part in match.groups())


def ip_to_int(ip: str) -> int:
    value = 0
    for part in ip.split("."):
        value = (value << 8) + int(part)
    return value


def split_filter(value: object, *, label: str, limit: int = 50) -> list[str]:
    if isinstance(value, (list, tuple)):
        parts = [clean(item) for item in value]
    else:
        parts = [part.strip() for part in str(value or "").split(",")]
    items: list[str] = []
    for part in parts:
        if not part:
            continue
        if len(part) > 120:
            raise ValueError(f"each {label} entry must be 120 characters or fewer")
        if part.lower() not in [item.lower() for item in items]:
            items.append(part)
    if len(items) > limit:
        raise ValueError(f"{label} accepts at most {limit} entries per run")
    return items


def normalize_cidr(entry: str) -> str:
    text = clean(entry).lower()
    if text.endswith("."):
        parts = text[:-1].split(".")
        if not 1 <= len(parts) <= 3 or not all(_octet_ok(part) for part in parts):
            raise ValueError(f"cidrFilter entry is not a valid IPv4 CIDR or prefix: {entry}")
        return text
    if "/" in text:
        try:
            return str(ipaddress.IPv4Network(text, strict=False))
        except ValueError as exc:
            raise ValueError(f"cidrFilter entry is not a valid IPv4 CIDR or prefix: {entry}") from exc
    if not is_ipv4(text):
        raise ValueError(f"cidrFilter entry is not a valid IPv4 CIDR or prefix: {entry}")
    return text


def parse_cidr_entries(cidr_filter: object) -> list[str]:
    entries: list[str] = []
    for part in split_filter(cidr_filter, label="cidrFilter"):
        value = normalize_cidr(part)
        if value not in entries:
            entries.append(value)
    return entries


def parse_watch_ips(watch_ips: object) -> list[str]:
    items: list[str] = []
    for part in split_filter(watch_ips, label="watchIps"):
        text = part.lower()
        if not is_ipv4(text):
            raise ValueError(f"watchIps entry is not a valid IPv4 address: {part}")
        if text not in items:
            items.append(text)
    return items


def build_input(*, max_results: object = DEFAULT_MAX_RESULTS) -> dict:
    if isinstance(max_results, bool):
        raise ValueError("max_results must be an integer between 1 and 1000")
    try:
        limit = int(max_results)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_results must be an integer between 1 and 1000") from exc
    if not 1 <= limit <= 1000:
        raise ValueError("max_results must be between 1 and 1000")
    return {"maxResults": limit}


def build_filters(*, cidr_filter: object = "", watch_ips: object = "") -> dict:
    cidrs = parse_cidr_entries(cidr_filter)
    watch = parse_watch_ips(watch_ips)
    return {
        "cidr_filter": ", ".join(cidrs),
        "watch_ips": ", ".join(watch),
    }


def extract_rows(response: object) -> list[object]:
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(response, dict) and isinstance(response.get("items"), list):
        rows = response["items"]
    if isinstance(rows, dict):
        rows = [rows]
    return list(rows) if isinstance(rows, list) else []


def valid_rows(response: object) -> list[dict]:
    out: list[dict] = []
    for row in extract_rows(response):
        if not isinstance(row, dict) or row.get("status") == "no_results":
            continue
        if is_ipv4(row.get("ip_address")):
            out.append(row)
    return out


def normalize_exit(row: dict) -> dict:
    return {
        "ip_address": clean(row.get("ip_address")).lower(),
        "source": clean(row.get("source")) or "Tor Project Exit List",
        "scraped_at": clean(row.get("scraped_at")),
    }


def parse_exits(response: object) -> list[dict]:
    exits: list[dict] = []
    seen: set[str] = set()
    for row in valid_rows(response):
        item = normalize_exit(row)
        if item["ip_address"] in seen:
            continue
        seen.add(item["ip_address"])
        exits.append(item)
    exits.sort(key=lambda row: ip_to_int(row["ip_address"]))
    return exits


def cidr_matches(ip: str, entries: list[str]) -> bool:
    for entry in entries:
        if entry.endswith("."):
            if ip.startswith(entry):
                return True
        elif "/" in entry:
            if ipaddress.IPv4Address(ip) in ipaddress.IPv4Network(entry, strict=False):
                return True
        elif ip == entry:
            return True
    return False


def filter_exits(exits: list[dict], cidr_filter: object = "") -> list[dict]:
    entries = parse_cidr_entries(cidr_filter)
    if not entries:
        return list(exits)
    return [row for row in exits if cidr_matches(row["ip_address"], entries)]


def load_state(path: object) -> dict:
    text = clean(path)
    if not text:
        return {"nodes": {}}
    state_path = pathlib.Path(text)
    if not state_path.is_file():
        return {"nodes": {}}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"nodes": {}}
    nodes = data.get("nodes") if isinstance(data, dict) else None
    return {"nodes": dict(nodes)} if isinstance(nodes, dict) else {"nodes": {}}


def snapshot_of(row: dict, *, first_seen: str, last_seen: str, watchlisted: bool) -> dict:
    return {
        "ip_address": clean(row.get("ip_address")),
        "source": clean(row.get("source")) or "Tor Project Exit List",
        "scraped_at": clean(row.get("scraped_at")),
        "watchlisted": bool(watchlisted),
        "first_seen": first_seen,
        "last_seen": last_seen,
    }


def sort_changes(changes: list[dict]) -> list[dict]:
    order = {"new": 0, "removed": 1}
    return sorted(
        changes,
        key=lambda change: (
            order.get(change.get("change_type", ""), 9),
            ip_to_int(change.get("ip_address", "0.0.0.0")),
        ),
    )


def detect_changes(
    candidates: list[dict],
    state: object,
    *,
    raw_count: int,
    raw_ids: set[str],
    max_results: int,
    watch_ips: object = "",
    all_exits: list[dict] | None = None,
) -> tuple[list[dict], list[str], dict]:
    previous = dict(state.get("nodes") or {}) if isinstance(state, dict) else {}
    next_nodes = dict(previous)
    watch_set = set(parse_watch_ips(watch_ips))
    current_rows = all_exits if all_exits is not None else candidates
    hits = sorted(
        [row["ip_address"] for row in current_rows if row["ip_address"] in watch_set],
        key=ip_to_int,
    )
    changes: list[dict] = []
    candidate_ids: set[str] = set()
    for row in candidates:
        ip = row["ip_address"]
        candidate_ids.add(ip)
        scraped = clean(row.get("scraped_at"))
        prev = previous.get(ip)
        watchlisted = ip in watch_set
        if not isinstance(prev, dict):
            change = dict(row)
            change.update({
                "change_type": "new",
                "watchlisted": watchlisted,
                "first_seen": scraped,
                "last_seen": scraped,
            })
            changes.append(change)
            next_nodes[ip] = snapshot_of(row, first_seen=scraped, last_seen=scraped, watchlisted=watchlisted)
            continue
        first_seen = clean(prev.get("first_seen")) or scraped
        next_nodes[ip] = snapshot_of(
            row,
            first_seen=first_seen,
            last_seen=scraped,
            watchlisted=watchlisted,
        )
    complete_snapshot = raw_count > 0 and raw_count < max_results
    if complete_snapshot:
        for ip in list(previous.keys()):
            if ip in candidate_ids or ip in raw_ids:
                continue
            prev = previous[ip]
            if not isinstance(prev, dict):
                continue
            change = {
                "ip_address": ip,
                "source": clean(prev.get("source")) or "Tor Project Exit List",
                "scraped_at": clean(prev.get("scraped_at")),
                "change_type": "removed",
                "watchlisted": ip in watch_set,
                "first_seen": clean(prev.get("first_seen")),
                "last_seen": clean(prev.get("last_seen")),
            }
            changes.append(change)
            next_nodes.pop(ip, None)
    return sort_changes(changes), hits, {"nodes": next_nodes}


def save_state(path: object, state: dict) -> None:
    text = clean(path)
    if not text:
        return
    state_path = pathlib.Path(text)
    if state_path.parent and not state_path.parent.exists():
        state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_name(state_path.name + ".tmp")
    tmp_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_path, state_path)


def change_counts(changes: list[dict]) -> dict[str, int]:
    counts = {"new": 0, "removed": 0}
    for change in changes:
        kind = change.get("change_type")
        if kind in counts:
            counts[kind] += 1
    return counts


def format_subject(changes: list[dict], watchlist_hits: list[str] | None = None) -> str:
    if changes:
        counts = change_counts(changes)
        parts = [f"{counts[label]} {label}" for label in ("new", "removed") if counts[label]]
        return f"Tor exit node update: {', '.join(parts)}"
    if watchlist_hits:
        return f"Tor exit node watchlist hit: {len(watchlist_hits)} active"
    return "Tor exit nodes: 0 changes"


def format_digest(changes: list[dict], watchlist_hits: list[str] | None = None) -> str:
    hits = list(watchlist_hits or [])
    if not changes and not hits:
        return "Tor exit nodes: 0 changes"
    subject = format_subject(changes, hits)
    blocks: list[str] = []
    for index, change in enumerate(changes, start=1):
        lines = [f"{index}. {clean(change.get('ip_address'))} ({clean(change.get('change_type')) or 'change'})"]
        lines.append(
            f"source {clean(change.get('source')) or 'Tor Project Exit List'} | "
            f"first seen {clean(change.get('first_seen')) or '(unknown)'} | "
            f"last seen {clean(change.get('last_seen')) or '(unknown)'}"
        )
        if change.get("watchlisted"):
            lines.append("WATCHLIST HIT")
        blocks.append("\n".join(lines))
    if hits:
        blocks.append(f"Watchlist hits ({len(hits)}): {', '.join(hits)}")
    return f"{subject}\n\n" + "\n\n".join(blocks) + f"\n\nPowered by {ACTOR_URL}"


def request_exits(endpoint: str, payload: dict, token: str, *, probe: bool = False, timeout: int = 300) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "tor-exit-nodes-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<TOREXIT_EOF\n{value}\nTOREXIT_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Tor Exit Nodes Scraper Actor and report changed exits.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("TOR_EXIT_APIFY_TOKEN"))
    parser.add_argument("--max-results", type=int, default=env_int("TOR_EXIT_MAX_RESULTS", DEFAULT_MAX_RESULTS))
    parser.add_argument("--cidr-filter", default=os.environ.get("TOR_EXIT_CIDR_FILTER", ""))
    parser.add_argument("--watch-ips", default=os.environ.get("TOR_EXIT_WATCH_IPS", ""))
    parser.add_argument("--state-file", default=os.environ.get("TOR_EXIT_STATE_FILE", ""))
    parser.add_argument("--output", default=os.environ.get("TOR_EXIT_OUTPUT_PATH", "tor-exit-nodes.json"))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("TOR_EXIT_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor input and filters without a request")
    args = parser.parse_args(argv)

    try:
        payload = build_input(max_results=args.max_results)
        filters = build_filters(cidr_filter=args.cidr_filter, watch_ips=args.watch_ips)
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print(json.dumps(
            {
                "endpoint": args.endpoint,
                "input": payload,
                "state_file": args.state_file,
                "filters": filters,
            },
            indent=2,
        ))
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    try:
        response = request_exits(args.endpoint, payload, args.token, probe=args.probe)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    all_exits = parse_exits(response)
    candidates = filter_exits(all_exits, filters["cidr_filter"])
    watch_set = set(parse_watch_ips(filters["watch_ips"]))
    if args.state_file:
        state = load_state(args.state_file)
        changes, hits, next_state = detect_changes(
            candidates,
            state,
            raw_count=len(all_exits),
            raw_ids={row["ip_address"] for row in all_exits},
            max_results=payload["maxResults"],
            watch_ips=filters["watch_ips"],
            all_exits=all_exits,
        )
        save_state(args.state_file, next_state)
    else:
        changes = []
        for row in candidates:
            scraped = clean(row.get("scraped_at"))
            change = dict(row)
            change.update({
                "change_type": "new",
                "watchlisted": row["ip_address"] in watch_set,
                "first_seen": scraped,
                "last_seen": scraped,
            })
            changes.append(change)
        changes = sort_changes(changes)
        hits = sorted(
            [row["ip_address"] for row in all_exits if row["ip_address"] in watch_set],
            key=ip_to_int,
        )

    digest = format_digest(changes, hits)
    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(changes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    counts = change_counts(changes)
    print(digest)
    print(f"\nSaved {len(changes)} changed exit node rows to {output_path}")
    if args.github_output:
        write_github_output(
            args.github_output,
            {
                "count": str(len(changes)),
                "new_count": str(counts["new"]),
                "removed_count": str(counts["removed"]),
                "watchlist_hit_count": str(len(hits)),
                "digest": digest,
                "output_path": str(output_path),
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
