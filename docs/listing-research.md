# Listing research: GrantPulse Grant Monitor (github)

Date: 2026-12-16
Store: github

## Search terms

- `grantpulse n8n`: rank before: not found of 0 (GitHub repository search `grantpulse n8n` returned 0 results on 2026-12-16; n8n template search `grantpulse` returned 0)
- `grants n8n workflow`: rank before: not found of 13 (GitHub repository search `grants n8n workflow` returned 13 results; n8n template search `grants` returned 7 templates)
- `grants.gov n8n`: rank before: not found of 2 (GitHub repository search `grants.gov n8n` returned 2 repositories; n8n template search returned 2 templates)
- `federal grants n8n`: rank before: not found of 6 (GitHub repository search returned 6 results; n8n template search `federal grants` returned 1 template)
- `federal grants github action`: rank before: not found of 0 (GitHub repository search returned 0 results)
- `usaspending n8n`: rank before: not found of 0 (n8n template search returned 0 templates on 2026-12-16)
- `grant monitor n8n`: rank before: not found of 5 (n8n template search returned 5 templates)

## Rivals

- [Send daily federal grant digests to Slack and Google Sheets with SpecStream (n8n template 21571)](https://n8n.io/workflows/21571-send-daily-federal-grant-digests-to-slack-and-google-sheets-with-specstream/): free template with a SpecStream price quote per run; 15 views on 2026-12-16; leads with a daily 7:00 schedule, spending-limit quote approval, Slack digest and Google Sheets log.
- [Deduplicate scraping AI grants for eligibility using AI (n8n template 2619)](https://n8n.io/workflows/2619-deduplicate-scraping-ai-grants-for-eligibility-using-ai/): free template; 4,817 views on 2026-12-16; leads with Grants.gov scraping, AI eligibility qualification, a Remove Duplicates node and an email alert.
- [Track new government tenders and grants with Apify, Google Sheets and Slack (n8n template 24611)](https://n8n.io/workflows/24611-track-new-government-tenders-and-grants-with-apify-google-sheets-and-slack/): free template; 0 views on 2026-12-16; leads with Apify's Global Public Tenders and Grants Finder (`slvan/global-public-tenders-grants`), Google Sheets upsert and a top-10 Slack digest.
- [Instrumentl pricing](https://www.instrumentl.com/pricing): $299/month billed annually or $349/month monthly for Discover, up to $999/month billed annually or $1,159/month monthly for Full Lifecycle; site states "Trusted by more than 5,500+ nonprofits" and "over 36K+ active grants"; leads with a full grant prospecting and management CRM for nonprofits.
- [HigherGov pricing](https://www.highergov.com/pricing/): Starter $500/year for 1 user, Standard $2,500/year for up to 10 users, Enterprise custom; leads with federal and state market intelligence, unlimited searches and alerts, API access and Zapier integration.
- [hridayrungta/grants-gov-scraper on Apify Store](https://apify.com/hridayrungta/grants-gov-scraper): $1.50 per 1,000 records; 15 total users and no ratings on 2026-12-16; leads with Grants.gov scraping by keyword, agency, applicant type and status with no login or API key.

## Applied

- Title: `GrantPulse Grant Monitor: n8n Workflow and GitHub Action for US Federal Grants`
- Repository: `benthepythondev00/grantpulse-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/grantpulse-n8n-workflow@v1.0.0`
- Headline: `Importable n8n workflow and GitHub Action that query the GrantPulse US federal grant API, keep only unseen grant IDs for 30 days, flatten deadline, eligibility and USAspending median fields, and send a closing-soon digest to Slack with optional Google Sheets rows.`
- Description: Leads with the concrete output (grant_id, opp_number, title, agency, close date, days_until_close, eligibility_text, agency_historical_median, cfda_text, official Grants.gov URL), both delivery paths (n8n and GitHub Action), zero-database 30-day grant-ID dedupe, free public API with optional X-API-Key, and dated GrantPulse pricing. FAQ answers buyer questions about cost, dedupe, 501(c)(3) alerts, credentials, data sources and empty runs.
- Why: No n8n template or GitHub Action was found for GrantPulse or for an API that returns USAspending agency medians alongside open Grants.gov opportunities. The three workflow rivals depend on SpecStream run quotes, Apify actors or LLM keys, while Instrumentl and HigherGov are paid browser platforms with no importable workflow package. This repository gives both ecosystems a free, tested workflow and Action around the live GrantPulse API with a clean attribution link.

## Feature baseline

- Scheduled or recurring monitor: baseline (5 of 6 rivals; the hridayrungta/grants-gov-scraper Actor has no built-in schedule, and all three n8n templates plus the two SaaS platforms support recurring monitoring); ours: yes, tested by `test_workflow_shape` and the Action cron example in README
- Structured grant fields (title, agency, close date, official URL): baseline (6 of 6 rivals); ours: yes, tested by `test_committed_real_run_and_snapshot` and `test_runner_parse_and_normalize`
- Keyword and agency filtering: baseline (5 of 6 rivals); ours: yes, tested by `test_runner_build_query_and_validation` and `test_http_node_maps_inputs_to_grantpulse_api`
- No LLM provider key required: baseline (4 of 6 rivals; template 2619 and template 24611 include AI nodes, while 21571, Instrumentl, HigherGov and the Apify Actor need no LLM key); ours: yes, no LLM provider appears in the bundle, checked by `test_notes_and_no_embedded_credentials` and `test_docs_and_metadata`
- No Apify actor rental or SpecStream quote flow: differentiator (21571 uses SpecStream run quotes, 24611 and hridayrungta use Apify; 2619 scrapes Grants.gov HTML; Instrumentl and HigherGov are paid platforms); ours: yes, calls `https://grants.listingrail.com/api/grants` directly, tested by the live real run and `test_cli_against_mock_grantpulse_endpoint`
- 30-day grant-ID dedupe across runs: baseline (4 of 6 rivals; 2619 has Remove Duplicates, 21571 reopens the SpecStream list, 24611 upserts new rows, Instrumentl and HigherGov keep saved pipelines); ours: yes, tested by `test_runner_dedupe_state_and_digest` and `test_code_node_harness`
- Closing-soon and minimum award ceiling filters: differentiator (only the hridayrungta Actor exposes applicant and status filters; none of the three n8n templates passes a closing-window or minimum-ceiling filter to a grant API); ours: yes, tested by `test_runner_build_query_and_validation` and `test_code_node_harness`
- Eligibility filter for 501(c)(3), higher ed, SBIR and healthcare: differentiator (0 of 6 workflow options expose a structured eligibility parameter; the hridayrungta Actor filters by applicant type); ours: yes, tested by `test_runner_build_query_and_validation` and `test_committed_real_run_and_snapshot`
- USAspending historical agency median field: differentiator (0 of 6 workflow options return `agency_historical_median`); ours: yes, tested by `test_committed_real_run_and_snapshot` (620000.0 for DARPA TTO) and `test_runner_parse_and_normalize`
- Flat `eligibility_text` and `cfda_text` fields for Google Sheets: differentiator (0 of 6 workflow options ship flattened eligibility and CFDA text columns); ours: yes, tested by `test_code_node_harness` and `test_runner_parse_and_normalize`
- Slack digest: differentiator (2 of 6 rivals: n8n templates 21571 and 24611; 2619 emails, Instrumentl and HigherGov are dashboards, and the Apify Actor returns dataset rows); ours: yes, configured in the workflow JSON and digest format tested by `test_code_node_harness` and `test_runner_dedupe_state_and_digest`
- Google Sheets append: differentiator (2 of 6 rivals: n8n templates 21571 and 24611; 2619 uses Airtable); ours: yes, configured in the workflow JSON and row shape tested by `test_code_node_harness`
- GitHub Action plus release in the same package: differentiator (0 of 6 rivals); ours: yes, tested by `test_docs_and_metadata` and published as tag `v1.0.0`
- CSV export file: differentiator (0 of 6 workflow options write a local CSV; the Apify Actor returns dataset rows); ours: yes, tested by `test_cli_against_mock_grantpulse_endpoint`
- Pagination above 200 rows: differentiator (0 of 6 workflow options expose a paginated runner up to 5,000 rows); ours: yes, tested by `test_cli_paginates_limits_above_200`
- AI eligibility scoring or summaries: differentiator (n8n templates 2619 and 24611 include AI nodes; 21571 uses SpecStream); ours: no (deterministic filters and digest, no LLM key)
- Apify Actor output and attachments: differentiator (hridayrungta actor returns attachments and applicant type details); ours: no (GrantPulse rows cover opportunity metadata, deadlines, eligibility, medians and the official Grants.gov link)

## AI search (GEO/AEO)

- "Is there an n8n workflow for US federal grants that does not need an Apify token?": answered by the README intro and the FAQ question `Is there an n8n workflow for US federal grants that does not need an Apify token?`
- "How do I get daily 501(c)(3) federal grant alerts in Slack?": answered by the README FAQ `How do I get alerts for 501(c)(3) grants closing in 30 days?` and the Search settings table
- "Which API returns US federal grants with USAspending agency medians?": answered by the README Output fields table (`agency_historical_median`) and the FAQ `Where does the data come from and how fresh is it?`
- "How much does GrantPulse cost?": answered by the README Cost and data sources section and `data/service.json`
- "How do I prevent duplicate grant alerts across days?": answered by the README FAQ `How does it avoid duplicate alerts across runs?`
- "Can I run GrantPulse from GitHub Actions?": answered by the README GitHub Action section and `action.yml`

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
