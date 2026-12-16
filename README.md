# GrantPulse Grant Monitor: n8n Workflow and GitHub Action for US Federal Grants

An importable **n8n workflow** and matching **GitHub Action** that query the live [GrantPulse](https://grants.listingrail.com) US federal grant API, keep only unseen grant IDs for 30 days, flatten deadline, eligibility and USAspending median fields, and send a deadline-ordered digest to Slack with optional Google Sheets rows. It is built for 501(c)(3) nonprofit grant writers, grant consultancies, university research offices, SBIR startups and civic data teams watching federal funding opportunities.

The workflow calls the public GrantPulse REST API directly. It needs no Apify token, no LLM provider key, no Grants.gov polling script and no database. The free public tier works without an API key. Solo ($79/mo or $790/yr) and Team ($149/mo or $1,490/yr) subscribers can supply their `X-API-Key` for higher limits.

## What is in this repository

- `workflows/grantpulse-grant-monitor.json`: importable n8n workflow with sticky notes, a Set node for every search setting, a GET request to `https://grants.listingrail.com/api/grants`, a Code node with 30-day grant-ID dedupe and normalization, a Slack digest and a Google Sheets append.
- `action.yml` and `scripts/run_grantpulse_grants.py`: composite GitHub Action and standard-library Python CLI that run the same API query, paginate above 200 rows, write JSON and CSV rows plus a plain-text digest, and support a seen-ID state file for scheduled dedupe.
- `examples/real-run.json`: five real grant rows returned by the live API on 16 December 2026 for `eligibility=nonprofit-501c3`, closing within 120 days, sorted by close date.
- `examples/input-real-run.json`: the query used for that live run.
- `data/service.json`: snapshot of GrantPulse pricing, eligibility values and endpoints, checked by `scripts/generate_snapshot.py --check`.
- `tests/`: offline unit tests and a Node harness for the workflow Code node.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. In n8n, create a new workflow, choose **Import from File** and select `workflows/grantpulse-grant-monitor.json`.
2. Open **Set search settings** and edit the search values. The defaults search `education` for `nonprofit-501c3` grants closing within 60 days, sorted by `close_date`, with 25 rows, no minimum ceiling, no minimum agency median and an empty API key.
3. Optional: paste a GrantPulse `X-API-Key` into `apiKey` in **Set search settings**. Leave it empty for the free public tier.
4. Replace the Slack webhook URL in **Set search settings** and the Google Sheet ID on **Append to Google Sheets**. Disable either destination node if you only need one.
5. Click **Execute workflow** once to confirm rows, then activate **Daily schedule**.

If no grants match, or every returned grant ID was seen in the last 30 days, the Code node returns no items and the Slack and Sheets nodes are skipped.

## Search settings

| Setting | Default | What it does |
|---|---|---|
| `q` | `education` | Keyword passed to the API. Leave empty to search all open grants. |
| `eligibility` | `nonprofit-501c3` | One eligibility value: `nonprofit-501c3`, `small-business-sbir`, `state-local-gov`, `higher-ed`, `healthcare` or `tribal`. Leave empty for all. |
| `category` | empty | Category slug or name filter such as `science-technology-grants`. |
| `agency` | empty | Agency name filter such as `National Institutes of Health`. |
| `closingWithinDays` | `60` | Keeps grants closing within 1 to 365 days. Set to `0` to disable. |
| `minCeiling` | `0` | Keeps grants with an award ceiling at or above this USD amount. `0` disables it. |
| `minAgencyMedian` | `0` | Drops grants whose USAspending agency historical median is missing or below this USD amount. Applied in the Code node. |
| `sort` | `close_date` | Result ordering: `close_date`, `ceiling_desc` or `newest`. |
| `limit` | `25` | Rows requested from the public search endpoint, 1 to 200 per call. The GitHub Action runner paginates up to 5000. |
| `apiKey` | empty | Optional `X-API-Key` header value for subscriber limits. Never commit a real key. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The workflow sends `q`, `eligibility`, `category`, `agency`, `closing_within_days`, `min_ceiling`, `sort` and `limit` to the GrantPulse API. Empty values and a zero `min_ceiling` are omitted from the query string.

## Output fields

Each new grant becomes one flat row for Google Sheets and for the JSON and CSV files:

| Field | Example |
|---|---|
| `grant_id` | `359782` |
| `opp_number` | `HR001125S0011` |
| `title` | `TTO Office Wide (OW) BAA 2025` |
| `agency_name` | `DARPA - Tactical Technology Office` |
| `agency_slug` | `darpa-tactical-technology-office` |
| `category_name` | `Cross-Agency Federal Grants` |
| `eligibility_tags` | `["higher-ed", "nonprofit-501c3", "state-local-gov"]` |
| `eligibility_text` | `higher-ed, nonprofit-501c3, state-local-gov` |
| `award_ceiling` | `null` or a USD number |
| `award_floor` | `null` or a USD number |
| `estimated_funding` | `null` or a USD number |
| `agency_historical_median` | `620000.0` |
| `close_date` | `2026-12-22` |
| `days_until_close` | `6` |
| `closing_soon` | `true` |
| `cost_sharing` | `false` |
| `cfda_list` | `["12.910"]` |
| `cfda_text` | `12.910` |
| `official_url` | `https://www.grants.gov/search-results-detail/359782` |
| `synopsis` | Federal funding opportunity summary |
| `updated_at` | `2026-12-15T23:11:27+00:00` |

The Slack digest lists new grants sorted by days until close and then by agency median, with agency, close date, days left, median, ceiling when present, eligibility tags and the official Grants.gov link. Google Sheets receives the same rows.

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: US federal grant monitor

on:
  schedule:
    - cron: "0 8 * * 1-5"
  workflow_dispatch:

jobs:
  grant-monitor:
    runs-on: ubuntu-latest
    steps:
      - uses: benthepythondev00/grantpulse-n8n-workflow@v1.0.0
        with:
          api_key: ${{ secrets.GRANTPULSE_API_KEY }}
          q: "education"
          eligibility: "nonprofit-501c3"
          closing_within_days: "60"
          sort: "close_date"
          limit: "25"
          only_new: "true"
          state_path: "grantpulse-seen.json"
          output_path: "grantpulse-grants.json"
          csv_path: "grantpulse-grants.csv"
```

Leave `api_key` empty or omit the secret on the free public tier. The Action writes the JSON array to `output_path`, the flat CSV to `csv_path` and exposes four outputs: `count`, `digest`, `output_path` and `csv_path`. Use the digest in a Slack or email step and commit or cache `state_path` between scheduled runs to keep only-new dedupe working.

Run the same runner locally with Python 3.9 or newer:

```bash
python3 scripts/run_grantpulse_grants.py \
  --q "education" \
  --eligibility nonprofit-501c3 \
  --closing-within-days 60 \
  --sort close_date \
  --limit 25 \
  --output grantpulse-grants.json \
  --csv-output grantpulse-grants.csv
```

Add `--api-key "$GRANTPULSE_API_KEY"` for subscriber limits, `--only-new --state-path grantpulse-seen.json` for 30-day dedupe, `--exclude-cost-sharing` to drop cost-sharing grants, `--min-agency-median 250000` to keep larger agency medians, and `--dry-run` to print the API query without making a request.

## Cost and data sources

The workflow, Action and runner code are MIT licensed and free. GrantPulse pricing checked on 16 December 2026 from [the live API and plan catalog](https://grants.listingrail.com/federal-grant-alerts-api):

- Free public tier: no API key required. The search endpoint at `/api/grants` is public, and the CSV and JSON export endpoints return up to 25 rows per call without a key.
- Solo: $79/mo or $790/yr prepaid (2 months free), CSV and JSON exports plus saved-search webhooks for one seat.
- Team: $149/mo or $1,490/yr prepaid (2 months free), full REST API and Slack or HTTP webhooks for five seats.

GrantPulse refreshes open US federal grant opportunities daily from Grants.gov and pairs each grant with a historical agency award median from USAspending.gov. The committed snapshot taken on 16 December 2026 recorded 306 open grants, 37 active agencies, 19 grants closing within 30 days and a last ingest at `2026-12-15T23:11:27+00:00`. Check [the GrantPulse API page](https://grants.listingrail.com/federal-grant-alerts-api) for current limits before your first paid run.

The n8n Code node and the CLI both run dedupe and the `minAgencyMedian` filter after the API returns rows, so a scheduled run still requests up to `limit` rows before dropping seen grants. Keep `limit` tight for a daily monitor.

## Data attribution and terms

Grant opportunities come from Grants.gov and historical award medians come from USAspending.gov through GrantPulse. Keep the official Grants.gov opportunity link on every row and include this notice in any shared report or dashboard:

> This product uses the Grants.gov API but is not endorsed or certified by the U.S. Department of Health and Human Services.

Sources checked on 16 December 2026:

- [GrantPulse terms](https://grants.listingrail.com/terms)
- [Grants.gov API terms and attribution rules](https://grants.gov/api/terms-conditions)
- [USAspending.gov data and permissible use](https://www.usaspending.gov/about)
- [Grants.gov API](https://www.grants.gov/api)

The [Grants.gov API terms](https://grants.gov/api/terms-conditions) allow use of the API to "search, display, analyze, retrieve, view and otherwise get information from grants data" and require the attribution notice above. Do not imply endorsement by HHS or Grants.gov, and do not modify content and still claim its source.

## How it compares

Prices and facts were read from each linked page on 16 December 2026.

| Option | Price | What it is | Workflow fit |
|---|---|---|---|
| This workflow and Action | MIT code; GrantPulse free tier or $79/mo Solo, $149/mo Team | Direct GrantPulse API query with USAspending medians, 30-day grant-ID dedupe, Slack digest, Google Sheets rows and a GitHub Action | Import one n8n file or call one Action; no LLM key or Apify token |
| [Instrumentl](https://www.instrumentl.com/pricing) | $299/mo billed annually or $349/mo monthly for Discover; up to $999/mo annual for Full Lifecycle | Full grant prospecting and management platform for nonprofits; site claims 5,500+ nonprofits and 36K+ active grants | Browser-first grant CRM, no n8n workflow or GitHub Action |
| [HigherGov](https://www.highergov.com/pricing/) | $500/yr Starter (1 user); $2,500/yr Standard (up to 10 users); Enterprise custom | Federal contracting and grant market intelligence with an API and Zapier integration | Suited to procurement teams and annual budgets; no ready grant-monitor n8n workflow |
| [Grants.gov API](https://grants.gov/api/terms-conditions) | Free | Official Grants.gov API and [Simpler.Grants.gov](https://simpler.grants.gov/) | Raw grant data, but you build polling, normalization, dedupe, medians and delivery yourself |
| [n8n template 21571](https://n8n.io/workflows/21571-send-daily-federal-grant-digests-to-slack-and-google-sheets-with-specstream/) | Free template; SpecStream quote per run | Daily federal grant digest to Slack and Google Sheets through SpecStream | Similar delivery, but uses a quoted paid run flow and ships no GitHub Action or agency median field |
| [n8n template 2619](https://n8n.io/workflows/2619-deduplicate-scraping-ai-grants-for-eligibility-using-ai/) | Free template; LLM usage billed by your AI provider | Scrapes Grants.gov AI grants and scores eligibility with AI | Popular general starting point (4,817 views), but needs LLM credentials and does not include USAspending medians or a GitHub Action |

## FAQ

**Is there an n8n workflow for US federal grants that does not need an Apify token?**
Yes. This repository ships an importable n8n workflow that calls the GrantPulse API directly at `https://grants.listingrail.com/api/grants`. It needs no Apify token, no scraping code and no LLM key.

**Does the workflow need a GrantPulse API key?**
No. The free public tier works with an empty `apiKey` field. Subscribers can paste a GrantPulse `X-API-Key` into **Set search settings** for higher limits; the GitHub Action runner also paginates up to 5,000 rows.

**How do I get alerts for 501(c)(3) grants closing in 30 days?**
Set `eligibility` to `nonprofit-501c3`, `closingWithinDays` to `30` and leave `sort` on `close_date`. The digest arrives sorted by days until close.

**How does it avoid duplicate alerts across runs?**
The n8n Code node stores seen grant IDs in workflow static data for 30 days. The GitHub Action and CLI store seen IDs in `state_path` for 30 days when `only_new` or `--only-new` is enabled.

**Where does the data come from and how fresh is it?**
GrantPulse refreshes open US federal grant opportunities daily from Grants.gov and enriches each opportunity with a historical agency award median from USAspending.gov. Every row carries `updated_at`, `close_date`, `days_until_close` and the official Grants.gov `official_url`.

**Can I run it from GitHub Actions without n8n?**
Yes. Use the composite Action in `action.yml` with a cron trigger. It writes JSON and CSV files and exposes `count`, `digest`, `output_path` and `csv_path` outputs.

**Does the workflow use an LLM or AI scoring?**
No. It uses deterministic API filters, a 30-day grant-ID dedupe and a plain-text digest, so there is no OpenAI, Anthropic or OpenRouter key to manage.

**What happens when no grants match or every grant was already seen?**
The n8n Code node returns no items, so the Slack and Google Sheets nodes are skipped. The GitHub Action and CLI write an empty JSON array, a CSV header row and a digest saying zero new grants with exit code 0.

**How is this different from the GrantPulse MCP server or Python client?**
[The GrantPulse MCP server](https://grants.listingrail.com/mcp/) is for AI assistants that call tools interactively. The [Python client](https://github.com/benthepythondev00/us-federal-grant-alerts-usaspending-client) is for direct scripts. This repository packages the same data for scheduled automation in n8n and GitHub Actions, with ready Slack, Google Sheets and CSV delivery.

## Attribution

Powered by GrantPulse: https://grants.listingrail.com

GrantPulse API docs: https://grants.listingrail.com/federal-grant-alerts-api

GrantPulse machine-readable summary: https://grants.listingrail.com/llms.txt

This project is not endorsed or certified by Grants.gov, the U.S. Department of Health and Human Services or USAspending.gov.
