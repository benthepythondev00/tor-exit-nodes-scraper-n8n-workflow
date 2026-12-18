# Listing research: Tor Exit Node Watch with n8n, Slack and Google Sheets (github)

Date: 2026-12-18
Store: github

## Search terms

- `tor exit nodes n8n`: rank before: not found of 0 (GitHub repository search API 2026-12-18)
- `tor exit nodes workflow`: rank before: not found of 0 (GitHub repository search API 2026-12-18)
- `tor exit list`: rank before: not found of 53 (GitHub repository search API 2026-12-18)
- `tor exit monitor`: rank before: not found of 14 (GitHub repository search API 2026-12-18)
- `tor exit nodes list`: our Actor `benthepythondev/tor-exit-nodes-scraper` rank before: #24 of 100 (Apify Store API search 2026-12-18, first page of 100 returned rows)
- `tor exit list`: our Actor rank before: #29 of 100 (Apify Store API search 2026-12-18, first page of 100 returned rows)
- `tor exit nodes`: our Actor rank before: not found in the first 100 returned rows (Apify Store API search 2026-12-18)

## Rivals

- [TOR Scraper - Dark Web & .onion Site Data Extractor](https://apify.com/igolaizola/tor-dark-web-scraper): "Scrape .onion hidden services and websites anonymously over TOR."; from $0.70 per 1,000 results (Free plan $0.001 start plus $0.001 per result); 177 total users, 14 monthly users, no ratings; 546 succeeded, 23 timed out, 5 failed and 16 aborted of 590 runs in 30 days; leads with `.onion` scraping, keyword search and CSS selectors, with no Tor exit list monitoring, n8n workflow or GitHub Action.
- [Tor Exit Nodes List Scraper](https://apify.com/kawsar/tor-exit-nodes-list-scraper): "Download the complete list of active Tor exit nodes or check specific IPs, CIDRs, and hostnames for matches."; from $2.99 per 1,000 results (Free plan $0.00599 per result); 2 total users, 1 monthly user, no ratings; 7 successful runs in 30 days; leads with full list plus IP, CIDR and hostname lookup modes, with no change detection, Slack or Sheets delivery, n8n workflow or GitHub Action.
- [IP Origin Check: Tor Exit Nodes and Cloud Provider Ranges](https://apify.com/accountable_eel/ip-origin-check): "Check whether an IP address is an active Tor exit node or hosted on AWS, Google Cloud, or Cloudflare."; from $0.60 per 1,000 ip checked (Free plan $0.0012 per IP plus $0.00005 start); 2 total users, 1 monthly user, no ratings; 11 successful runs in 30 days; leads with cloud provider, region and CIDR prefix per IP, and its limits section says Tor matching checks IPv4 exit addresses in v1; no workflow or alerting package.
- [IP Risk Checker - Tor Exit, Datacenter & Cloud IP Detection](https://apify.com/gazidev/ip-risk-checker): "Screen thousands of IPv4/IPv6 addresses for fraud and abuse signals: Tor exit node or relay, datacenter/cloud/hosting network (AWS, Google, Azure, Hetzner, OVH...), bogon/private, ASN and AS name, plus a 0-100 risk score with reasons."; $0.30 per 1,000 IPs (Free plan $0.0003 per IP plus $0.00005 start); 2 total users, 1 monthly user, no ratings; 5 successful runs in 30 days; README says "It is not a VPN or residential-proxy detector" and "The risk score is a simple, transparent rule ... Use it as a signal, not as a verdict."; no workflow or alerting package.
- [IP Intelligence - Geolocation, ASN, Hosting, Tor, Abuse Contact](https://apify.com/yadroo/ip-intel): "Bulk IPv4/IPv6 lookup: country/city, ASN & BGP prefix, reverse DNS (FCrDNS), cloud/hosting detection ..., Tor exits, RDAP abuse contacts and a risk score. No API key."; from $2.70 per 1,000 result items; 30 total users, 5 monthly users, no ratings; 11 succeeded and 1 aborted of 12 runs in 30 days; leads with IP enrichment, with no exit list monitoring workflow, n8n import or GitHub Action.

## Applied

- Title: `Tor Exit Node Watch with n8n, Slack and Google Sheets`
- Repository: `benthepythondev00/tor-exit-nodes-scraper-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/tor-exit-nodes-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the Tor Exit Nodes Scraper Apify Actor, keep a snapshot of IPv4 exit addresses from the Tor Project bulk exit list, report new, removed and watchlisted exits, and send a digest to Slack with optional Google Sheets rows.
- Description: Leads with the concrete output (`ip_address`, `source`, `scraped_at`, `change_type`, `watchlisted`, `first_seen`, `last_seen`), both delivery paths (n8n and GitHub Action), static-data or state-file change detection, capped-run and empty-run protection, local CIDR or prefix filters, watchlist checks and dated Apify cost facts. FAQ answers cost, the 1,350 row list versus 1,000 Actor cap, Tor terms, missing enrichment fields and empty runs.
- Why: No GitHub repository matched `tor exit nodes n8n` or `tor exit nodes workflow` on 18 December 2026 (0 results each), and n8n template search for `tor` returned 1 unrelated Jellyfin torrents workflow. The closest same-source actor (`kawsar/tor-exit-nodes-list-scraper`) charges $0.00599 per result on Free (about 2x our $0.003), has 2 total users and ships no workflow or alerts. Our package also plugs the real gap in the category: none of the 5 rivals ships snapshot diffs, Slack or Sheets delivery, a watchlist or a GitHub Action.

## Feature baseline

- Tor exit node list or membership lookup: baseline (4 of 5 rivals: kawsar, accountable_eel, gazidev, yadroo; igolaizola scrapes `.onion` pages instead); ours: yes, tested by `test_committed_real_run_and_snapshot` and `test_runner_build_and_parse`
- Scheduled refresh of exit data: baseline (5 of 5 rivals can be scheduled through Apify or document scheduled use); ours: yes, tested by `test_workflow_shape` (daily trigger) and the Action cron example in README
- Apify Actor run over HTTP with one token: baseline (5 of 5 rivals are Apify Actors); ours: yes, tested by `test_http_node_maps_inputs_to_actor` and `test_cli_against_mock_apify_endpoint`
- IP or CIDR lookup or filter: baseline (4 of 5 rivals: kawsar, accountable_eel, gazidev, yadroo); ours: yes, tested by `test_code_node_harness` and `test_runner_build_and_parse`
- JSON, CSV or Excel dataset export: baseline (5 of 5 rivals through Apify datasets); ours: yes, tested by `test_committed_real_run_and_snapshot` and the CLI output test
- No API key for the data source: baseline (5 of 5 rivals); ours: yes, only an Apify token is needed, checked by `test_notes_and_no_embedded_credentials`
- No external database or LLM key required: baseline (5 of 5 Apify Actors are serverless); ours: yes, tested by `test_code_node_harness` with n8n static data and `test_runner_change_detection` with a JSON state file
- Country, ASN, cloud provider, reverse DNS or numeric risk score fields: baseline (3 of 5 rivals: accountable_eel, gazidev, yadroo); ours: missing (the Actor returns `ip_address`, `source`, `scraped_at` only)
- Snapshot change detection for new and removed exits: differentiator (0 of 5 rivals); ours: yes, tested by `test_code_node_harness` and `test_runner_change_detection`
- Capped-run and empty-run protection against false removals: differentiator (0 of 5 rivals); ours: yes, tested by `test_code_node_harness` and `test_runner_change_detection`
- Watchlist IP flag and hit report independent of changes: differentiator (0 of 5 rivals); ours: yes, tested by `test_code_node_harness` and `test_cli_against_mock_apify_endpoint`
- Slack digest plus Google Sheets rows: differentiator (0 of 5 rivals); ours: yes, configured in the workflow JSON and digest format tested by `test_code_node_harness`
- Importable n8n workflow and composite GitHub Action with release in the same package: differentiator (0 of 5 rivals and 0 matching n8n templates); ours: yes, tested by `test_workflow_shape`, `test_code_node_harness` and `test_docs_and_metadata`

## AI search (GEO/AEO)

- "How do I get n8n alerts for new Tor exit nodes?": answered by README "Quick start in n8n", the workflow sticky notes and `workflows/tor-exit-node-watch.json`.
- "Is there an n8n workflow for tor-exit-nodes-scraper?": answered by the README intro, "What is in this repository" and `workflows/tor-exit-node-watch.json`.
- "Can I run the Tor Exit Nodes Scraper from GitHub Actions?": answered by README "GitHub Action" and `action.yml`.
- "How much does the Tor Exit Nodes Scraper cost per run?": answered by README "Cost" with dated Free plan prices and row-cap math.
- "Why does the Tor exit list workflow not report removed nodes at maxResults 1000?": answered by README "How the change detection works" and FAQ "Why does a capped run not report removed exits?".
- "Does the Tor Project bulk exit list need an API key?": answered by README FAQ "Do I need a Tor Project API key?".
- "What happens when a Tor exit node disappears from a complete result?": answered by README "How the change detection works" and `tests/workflow_code_harness.mjs`.

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
