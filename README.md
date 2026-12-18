# Tor Exit Node Watch with n8n, Slack and Google Sheets

This repository contains an importable **n8n workflow** and a matching **GitHub Action** that run the [Tor Exit Nodes Scraper](https://apify.com/benthepythondev/tor-exit-nodes-scraper) Apify Actor on a schedule. Each run compares the returned Tor Project exit IPv4 addresses with the previous snapshot, reports new exits, removed exits and watchlisted IPs, and sends a plain-text digest to Slack with optional Google Sheets rows. It is built for security operations, threat intelligence, fraud and risk teams that block, rate-limit or review Tor exit traffic.

The workflow needs one Apify API token and n8n workflow static data. It needs no database, LLM key or separate scraping code. The Actor reads the public Tor Project bulk exit list without a login or API key.

## What is in this repository

- `workflows/tor-exit-node-watch.json`: importable n8n workflow with sticky notes, a Set node for every watch setting, snapshot change detection, a Slack digest and Google Sheets append.
- `action.yml` and `scripts/run_tor_exit_nodes.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, write a JSON array of changed exit rows plus a plain-text digest, and keep state in an optional JSON file.
- `examples/real-run.json`: five real exit rows from the live Actor run on 18 December 2026. Rows include `171.25.193.25`, `80.67.167.81` and `109.70.100.4` from the `Tor Project Exit List`.
- `examples/input-real-run.json`: the input used for the live run (`maxResults: 5`).
- `data/actor.json`: snapshot of the public Apify Store metadata and pricing events.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never put a token in the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/tor-exit-node-watch.json`.
3. Open **Set watch settings** and edit the watch values. The default requests 100 rows, applies no CIDR filter or watchlist, and leaves the Slack webhook placeholder to replace.
4. Select your Header Auth credential on **Run Tor Exit Nodes Scraper**.
5. Replace the Slack webhook URL in **Set watch settings** and the Google Sheet ID on **Append to Google Sheets**. Disable either destination node if you only need one.
6. Click **Execute workflow** once to seed the snapshot, then activate **Daily schedule**. The first run reports every returned exit as new. Later runs report new exits, removed exits on complete results, and watchlist hits.

If the Actor returns no rows, or every returned exit matches the stored snapshot and no watchlist IP matched, the Code node returns no items and the Slack and Sheets nodes are skipped.

## Watch settings

| Setting | Default | What it does |
|---|---|---|
| `maxResults` | `100` | Maximum exit-node rows returned by the Actor. Accepts 1 to 1000. |
| `cidrFilter` | empty | Comma-separated IPv4 CIDRs, dotted prefixes or full addresses such as `185.220.101.0/24, 171.25.193., 80.67.167.81`, applied locally after the Actor returns. Case-insensitive. |
| `watchIps` | empty | Comma-separated IPv4 addresses to flag on every run, such as IPs from your server logs. A match sets `watchlisted` to true, adds a `WATCHLIST HIT` line and reports the hit even when no exit changed. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The HTTP Request node sends the Actor input schema field `maxResults`. `cidrFilter` and `watchIps` are applied locally in the Code node after the Actor returns rows. Both local settings accept at most 50 entries per run.

## How the change detection works

The Code node keeps a snapshot of every exit IP it has seen in n8n workflow static data under `torExitNodesSeen`, keyed by IPv4 address.

- **new**: the IP is not in the snapshot. The first run reports every returned exit as new.
- **removed**: the IP was in the snapshot and is missing from a complete result. A run is complete when it returned more than 0 rows and fewer than `maxResults` rows. Capped runs and empty runs never report removals, so a truncated result or a temporary upstream failure does not look like a drop.
- **watchlist hit**: the IP appears in `watchIps` among the rows returned by the Actor. Hits are reported even when there are no new or removed exits, and a hit only covers the rows returned in that run.
- **filtered rows**: an exit returned by the Actor but excluded by `cidrFilter` stays in the snapshot and is not reported as removed.
- **cap and coverage**: the Tor Project list had 1,350 IPv4 addresses on 18 December 2026 and the Actor caps `maxResults` at 1,000. With a cap of 1,000, a normal run is capped and removal alerts stay off; new exits and watchlist hits still cover the returned slice. Removal alerts fire when the list is shorter than `maxResults`.

## Output fields

Each changed exit becomes one row with these fields:

| Field | Example from the live run |
|---|---|
| `ip_address` | `171.25.193.25` |
| `source` | `Tor Project Exit List` |
| `scraped_at` | `2026-12-18T04:12:58.933640+00:00` |
| `change_type` | `new` or `removed` |
| `watchlisted` | `false`, or `true` when the IP is in `watchIps` |
| `first_seen` | first run timestamp for this IP |
| `last_seen` | current run timestamp |

The Actor exposes `ip_address`, `source` and `scraped_at` only. The workflow does not add country, ASN, cloud provider, risk score or reverse DNS fields; use the links in the comparison table below if you need that enrichment.

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: Tor exit node digest

on:
  schedule:
    - cron: "0 8 * * *"
  workflow_dispatch:

jobs:
  tor-exit-nodes:
    runs-on: ubuntu-latest
    steps:
      - uses: benthepythondev00/tor-exit-nodes-scraper-n8n-workflow@v1.0.0
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          max_results: "1000"
          cidr_filter: ""
          watch_ips: "171.25.193.25"
          state_file: "tor-exit-nodes-state.json"
          output_path: "tor-exit-nodes.json"
```

The Action writes the JSON array to `output_path`, updates the optional `state_file` so later runs report only new or removed IPs plus watchlist hits, and exposes six outputs: `count`, `new_count`, `removed_count`, `watchlist_hit_count`, `digest` and `output_path`. Use the digest in a Slack or email step. Commit or cache the state file if you want change detection across workflow runs. Leave `state_file` empty to report every returned exit as new.

Run the same runner locally with Python 3.9 or newer:

```bash
APIFY_TOKEN=your_token python3 scripts/run_tor_exit_nodes.py \
  --max-results 100 \
  --cidr-filter "185.220.101.0/24" \
  --watch-ips "171.25.193.25, 8.8.8.8" \
  --state-file tor-exit-nodes-state.json \
  --output tor-exit-nodes.json
```

Add `--dry-run` to print the Actor input and filters without making a request.

## Cost

The workflow and runner code are MIT licensed and free. Apify bills the Actor separately under pay-per-event pricing. Every run charges a start event plus the per-result event for each exit row the Actor saves to its dataset.

As of 18 December 2026, the Apify Store page listed the Actor from $2.40 per 1,000 results, and the Free plan event prices were $0.00005 per run start and $0.003 per saved row (about $3.00 per 1,000 results plus the start event). Bronze is $0.000045 per start and $0.0027 per row, Silver $0.0000425 and $0.00255, Gold $0.00004 and $0.0024. A run saving 100 rows costs about $0.30 plus the start event and platform usage; a 1,000-row run costs about $3.00. Check the [Actor page](https://apify.com/benthepythondev/tor-exit-nodes-scraper) for current rates before your first paid run.

The snapshot comparison, CIDR filter and watchlist checks run after the Actor returns rows, so a scheduled run still pays for every row the Actor saves, including rows seen on earlier runs. Start with a small `maxResults` and a schedule that matches your monitoring need, then raise the cap if you need wider coverage.

## Data source, terms and responsible use

The Actor reads the public Tor Project bulk exit list at `https://check.torproject.org/torbulkexitlist`. On 18 December 2026 that endpoint returned 1,350 IPv4 addresses. The Actor caps `maxResults` at 1,000, so it can return only part of the list that day.

The [Tor Project copyright, trademark and brand policy](https://www.torproject.org/about/trademark/) states: "Content on this site is © The Tor Project, Inc. Unless otherwise noted, copyrightable content on this site is licensed under a Creative Commons Attribution 4.0 International License." The same policy says the Tor word marks may be used in truthfully describing a related offering as long as the use does not imply that the offering is official or endorsed by the Tor Project; logos and design marks need written permission. The [Tor Metrics about page](https://metrics.torproject.org/about.html) states that data on that site is available under a CC0 no copyright declaration. This repository wraps the already-listed Apify Actor, adds no new scraping code, credits The Tor Project with a link to `https://www.torproject.org`, and is not affiliated with or endorsed by The Tor Project. Tor and the Tor logo are trademarks of The Tor Project.

Exit node lists can be stale on other services for days or longer. Treat a missing IP as "not among the rows returned in this run", not proof that the address is not a Tor exit. Do not use this package to harass or discriminate against Tor users. If an IP drives a legal, fraud or compliance decision, verify it against the authoritative source and your own policy.

## Compared with other Tor and IP tools

Store statistics and event prices below were read from the Apify Store API on 18 December 2026.

| Option | What it offers | How this repository differs |
|---|---|---|
| [Tor Exit Nodes Scraper](https://apify.com/benthepythondev/tor-exit-nodes-scraper) (this Actor) | Tor Project bulk exit list rows with `ip_address`, `source`, `scraped_at`; from $2.40 per 1,000 results; Free event $0.003 per saved row plus $0.00005 start; 2 total users, 1 monthly user, 125 total runs; no ratings. | Base Actor only. This repository adds the n8n import, GitHub Action, snapshot change detection, CIDR/prefix filter, watchlist flag, Slack digest and Google Sheets rows. |
| [TOR Scraper - Dark Web & .onion Site Data Extractor](https://apify.com/igolaizola/tor-dark-web-scraper) | Scrapes `.onion` and regular URLs over TOR with optional keyword search and CSS selectors; from $0.70 per 1,000 results (Free $0.001 start plus $0.001 per item); 177 total users, 14 monthly users, no ratings; 546 succeeded, 23 timed out, 5 failed and 16 aborted of 590 runs in 30 days. | This workflow watches the public Tor exit list instead of scraping hidden services. It has no TOR browser dependency, no page parsing, and ships a tested n8n and GitHub Action alerting package. |
| [Tor Exit Nodes List Scraper](https://apify.com/kawsar/tor-exit-nodes-list-scraper) | Full exit list or lookup by IP, CIDR or hostname; from $2.99 per 1,000 results (Free $0.00599 per result); 2 total users, 1 monthly user, no ratings; 7 successful runs in 30 days. | Ours returns rows at $0.003 per row on Free, supports a local CIDR or prefix filter and watchlist, and adds snapshot diffs, capped-run protection, Slack and Google Sheets, plus a GitHub Action. |
| [IP Origin Check: Tor Exit Nodes and Cloud Provider Ranges](https://apify.com/accountable_eel/ip-origin-check) | Checks supplied IPs for Tor exit status plus AWS, Google Cloud or Cloudflare ranges; from $0.60 per 1,000 IP checked (Free $0.0012 per IP plus $0.00005 start); 2 total users, 1 monthly user, no ratings; README limits Tor matching to IPv4 exit addresses in v1. | Ours watches the list over time and alerts on new, removed or watchlisted exits. Accountable Eel enriches a supplied IP with cloud provider, region and matched CIDR, which ours does not. |
| [IP Risk Checker - Tor Exit, Datacenter & Cloud IP Detection](https://apify.com/gazidev/ip-risk-checker) | Screens IPs for Tor exit or relay, datacenter or cloud hosting, ASN and a 0 to 100 risk score; $0.30 per 1,000 IPs (Free $0.0003 per IP plus $0.00005 start); 2 total users, 1 monthly user, no ratings; README says it is not a VPN or residential-proxy detector and the score is a rule-based signal. | Ours tracks exit list changes and sends alerts through n8n, Slack, Sheets or a GitHub Action. Gazi Dev returns richer scoring per IP, which ours does not. |
| [IP Intelligence - Geolocation, ASN, Hosting, Tor, Abuse Contact](https://apify.com/yadroo/ip-intel) | Bulk IPv4/IPv6 lookup with country, city, ASN, BGP prefix, reverse DNS, hosting, Tor exit status, RDAP abuse contact and risk score; from $2.70 per 1,000 result items; 30 total users, 5 monthly users, no ratings; 11 succeeded and 1 aborted of 12 runs in 30 days. | Ours is a monitoring workflow for the exit list with a free MIT package around the $0.003 per row Actor. Yadroo enriches individual IPs with geography, ASN and abuse contacts, which ours does not. |

## FAQ

### What does the workflow return?

One row per new or removed Tor exit IP with `ip_address`, `source`, `scraped_at`, `change_type`, `watchlisted`, `first_seen` and `last_seen`, plus a plain-text digest. Watchlist hits are listed in the digest on every run where a watched IP appears among the returned rows.

### How is this different from an IP intelligence actor?

IP intelligence actors look up a list of IPs and return fields such as country, ASN, cloud provider and risk score. This workflow tracks the public Tor exit list over time: which exit IPs are new, which disappeared from a complete result, and whether any watched IP is present. It does not return country, ASN or risk scores.

### Do I need a Tor Project API key?

No. The Actor reads the public Tor Project bulk exit list without a key. Only your Apify API token is needed to run the Actor.

### Why does a capped run not report removed exits?

The Actor returns at most `maxResults` rows. On 18 December 2026 the Tor Project list had 1,350 addresses, and the Actor caps `maxResults` at 1,000. A capped run cannot tell whether a missing IP left the list or sits below the row cap, so removals are reported only when the run returns fewer rows than `maxResults`.

### Can I monitor only my own ranges or a watchlist?

Yes. Put IPv4 CIDRs, dotted prefixes or full addresses in `cidrFilter` to keep matching rows, and put IPv4 addresses in `watchIps` to flag them. Both run locally after the Actor returns rows, so local filtering does not reduce Apify per-row charges. A watched IP only matches when it appears among the rows returned in that run.

### What happens when a run returns no rows or fails?

An empty Actor response leaves the saved snapshot intact and sends no Slack or Sheets rows. An HTTP request error stops the GitHub Action with a non-zero exit code and keeps the previous state file. In n8n, a failed HTTP Request node marks the execution failed and stops before the digest nodes.

### Can I monitor more than one range or schedule?

The workflow and the GitHub Action run one configuration per execution. Add another `cidrFilter` entry for more ranges in the same run, or duplicate the workflow or Action step with another state file when you need separate schedules or alert channels.

### Does it send a Slack message when nothing changed?

No, unless a `watchIps` address is present in the returned rows. When there are no new or removed exits and no watchlist hits, the Code node returns no items, so the Slack and Google Sheets nodes are skipped.

### Can I run it without n8n?

Yes. The composite GitHub Action or `scripts/run_tor_exit_nodes.py` runs the same Actor from any GitHub Actions workflow or Python 3.9+ environment and writes the changed rows plus a digest.

### Does the Actor return IPv6 exit addresses?

The Tor Project bulk exit list returned IPv4 addresses on 18 December 2026, and the workflow validates IPv4 rows only. If you need IPv6 or relay data, use a dedicated IP intelligence actor listed above.

## Development

```bash
python3 -m unittest discover -s tests -v
node tests/workflow_code_harness.mjs
python3 scripts/generate_snapshot.py --check
```

The test suite validates the workflow structure, input mapping, empty-result and HTTP-failure handling, snapshot change detection, capped-run protection, CIDR and prefix filters, watchlist hits, digest format, mock HTTP requests, the committed real run and the live Actor snapshot.

## Attribution

Built on the **Tor Exit Nodes Scraper** Actor by benthepythondev on Apify: [https://apify.com/benthepythondev/tor-exit-nodes-scraper](https://apify.com/benthepythondev/tor-exit-nodes-scraper). Use the Actor page for the live input schema, output schema and pricing. Every digest ends with `Powered by https://apify.com/benthepythondev/tor-exit-nodes-scraper`.
