# Launch week: GrantPulse Grant Monitor (github)

Date: 2026-12-16

## Day 1

- Engine job publishes `benthepythondev00/grantpulse-n8n-workflow`, pushes the verified bundle, creates the `v1.0.0` release for the GitHub Action, reads back the raw README, workflow JSON and `action.yml`, and records the asset in `ecosystem_dist` with status `live`.
- Engine job adds repository topics `n8n`, `n8n-workflow`, `grants`, `grants-gov`, `federal-grants`, `nonprofit`, `grantpulse`, `github-actions`, `workflow-automation` and `usaspending`.
- Engine job posts the repository link in the GrantPulse `/llms.txt` only if the engine can update the GrantPulse repo; otherwise the published repo README stays the attribution surface.

## Day 2-3

- Engine job reads GitHub repository traffic (views, clones), stars, forks and release downloads for `grantpulse-n8n-workflow`.
- Engine job compares the GrantPulse `/api/stats` `open_grants` change and `/health` `last_ingest_at` with the committed `data/service.json` snapshot and refreshes the snapshot if pricing or eligibility options drift.
- Draft for Ben only: one short factual reply in an n8n community or nonprofit grant thread where someone asks how to monitor Grants.gov opportunities in n8n, disclosing authorship and linking the repository. No unsolicited posts and no n8n template submission, since Ben skipped n8n template submissions on 2026-10-06.
- Engine job checks whether the GrantPulse `/federal-grant-alerts-api` page should link the repository under developer tools; if the engine cannot edit that repo in this job, open a follow-up proposal instead.

## Day 4-7

- Engine job reads GitHub repository views, clones and release downloads again and checks new issues for import or setup problems.
- Engine job runs `scripts/generate_snapshot.py --check` against the live GrantPulse API and refreshes `data/service.json` if plan names, prices, eligibility values or endpoints changed.
- Engine job checks whether the repository appears in GitHub search for `grantpulse n8n`, `grants n8n workflow` and `federal grants n8n` and records the rank in `docs/listing-research.md`.
- Engine job checks for referral traffic in GrantPulse server logs or funnel steps on URLs carrying the repository or utm source, if the engine holds the log access.

## Measure

- GitHub repository views: at least 40 by day 7
- GitHub clones and release downloads: at least 8 by day 7
- Workflow imports or Action runs reported in issues: 0 unresolved setup failures by day 7
- GrantPulse referral visits or new checkout starts attributed to the repository: at least 1 by day 30
- Search rank for `grantpulse n8n` and `grants n8n workflow`: listed in GitHub search by day 7
