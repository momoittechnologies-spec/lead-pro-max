# LEAD PRO MAX · MOMO IT TECHNOLOGIES

Phase 3 local research pilot. No paid API or package installation needed. The office portal remains a localhost development environment, not a production service.

## Start on Windows

Download the repository ZIP (Code → Download ZIP) or update your local checkout. With Python 3.11+ on PATH, run `Start.cmd` or `python office.py`. On first launch create the CEO password in the terminal (minimum 12 characters), then visit http://127.0.0.1:8765 and sign in as `ceo`. Ctrl+C stops the server. The local SQLite database persists in .data/demo.sqlite (excluded from Git); retain this folder privately if updating. Older databases are upgraded by adding tables.

## Explore the sales office

- CEO: overview, card pipeline, workforce, activity history, research campaigns.
- Create an executive from Workforce, then assign a research card with a due date and reason.
- Sign in as the executive to view only assigned leads, inspect their dossiers and record research notes.
- HR manages workforce without lead access. Marketing heads and supervisors assign leads and initiate research campaigns. The CEO and marketing head can edit the company profile.
- Deactivation revokes sessions and unassigns cards.
- Research and human review are available. Sales handover and outbound delivery remain locked.

## Try the research workflow

1. Open AI Research and inspect/edit the seeded MOMO service profile. It is a suggested starting profile, not a fresh website audit.
2. Create a campaign. Select Synthetic sandbox and one of the three pilot sectors. Only Andhra Pradesh is available in this pilot.
3. Double-click `Start-Research-Demo.cmd` in a second terminal. It processes synthetic campaigns and simulates AI results, even outside office hours. Keep the main portal running.
4. Refresh the Research Department to view discovery counts, worker heartbeat and jobs finished. Then open Lead intelligence → View research dossier. Each report is explicitly marked simulated, with source facts, research questions and unknown buying intent.
5. Stop the demo worker with Ctrl+C. Keep at most one worker running.

## Local Qwen and live-source pilot (optional)

- For synthetic data with actual local model inference, first start your existing Ollama installation and confirm `qwen3:4b` is available with `ollama list`. Run `Start-Research.cmd` (or `python worker.py --mode local-ai`). Create a fresh synthetic campaign for a sector you have not yet processed. Previously discovered organisations are not duplicated.
- For real organisation-level Wikidata records, choose the Wikidata source in a campaign and explicitly confirm public-source discovery. Run `python worker.py --mode live` in the second terminal. Only this mode processes Wikidata tasks. Starts new jobs between 09:00 and 17:00 IST; an in-flight operation may finish after hours. The PC must be on; a worker restart reclaims expired leases. It does not automatically start with Windows yet.
- The discovery connector makes one small query using fixed sector and geographic identifiers (up to 20 rows). Coverage is incomplete; listed websites are metadata only and are not crawled. No personal contacts are collected. The source rendering is a structured snapshot, not a first-party statement. Validate it during review.
- Live source and model runtime were not executed in the development environment. The API contract was exercised with fixtures and a mocked local model. The first real pilot must be observed on the office PC. A failed job displays an error and remains review-only; retry from its dossier after checking the endpoint. Discovery errors require a new campaign.
- No automatic cloud model fallback, Google Maps extraction, LinkedIn automation, email or AI voice. No paid API dependency.

## Developer checks

Run `python -m unittest -v` from this folder. The tests use temporary or in-memory data, mocked model responses and local HTTP only. Browser rendering could not be smoke-tested in the development environment. JavaScript syntax was checked.

## Boundaries

Do not expose this server to the public Internet or enter private personal/customer data. Authentication and permissions are a local development implementation, not production assurance. A matching service or evidence excerpt does not establish a requirement or purchase intent. Research results are unverified hypotheses; sales readiness remains UNKNOWN. Outreach remains disabled.

Official interfaces referenced: [Wikidata Query Service](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service), [Ollama Generate API](https://docs.ollama.com/api/generate).
