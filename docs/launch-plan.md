# Launch week: Tor Exit Node Watch with n8n, Slack and Google Sheets (github)

Date: 2026-12-18

## Day 1

- Engine job publishes `benthepythondev00/tor-exit-nodes-scraper-n8n-workflow`, pushes the verified bundle, creates the `v1.0.0` release for the GitHub Action, reads back the raw README, workflow JSON and `action.yml`, and records the asset in `ecosystem_dist`.
- Engine job adds repository topics for `n8n`, `n8n-workflow`, `tor`, `tor-exit-nodes`, `threat-intelligence`, `security-monitoring`, `apify`, `github-actions`, `workflow-automation` and `slack`.

## Day 2-3

- Engine job reads GitHub repository traffic (views, clones), stars, forks and release downloads for `tor-exit-nodes-scraper-n8n-workflow`.
- Draft for Ben only: one short factual reply in an n8n community or security operations thread where someone asks for Tor exit list monitoring or Apify to Slack workflows, disclosing authorship and linking the repository. No unsolicited posts and no n8n template submission, since n8n template submissions are skipped per Ben 2026-10-06.
- Engine job watches Apify Actor runs for `tor-exit-nodes-scraper` and refreshes the real-run example and README run date after later successful runs.

## Day 4-7

- Engine job compares the Apify Actor run count for `tor-exit-nodes-scraper` with the day 1 baseline (125 total runs, 2 total users, 1 monthly user and 29 successful runs in 30 days on 2026-12-18) to check for referral runs.
- Engine job refreshes `data/actor.json` if Apify pricing or metadata drifts.
- Engine job answers any GitHub issue with setup problems and fixes the workflow JSON if a real import error is reported.

## Measure

- GitHub repository views: at least 50 by day 7
- GitHub clones and release downloads: at least 10 by day 7
- New Apify runs for `tor-exit-nodes-scraper`: at least 1 attributable to the repository by day 7
- Workflow import or CLI failures reported: 0 unresolved by day 7
