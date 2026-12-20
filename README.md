# LEAD PRO MAX · MOMO IT TECHNOLOGIES

Phase 5 local marketing workstation, qualification and research pilot. No paid API or package installation needed. The office portal remains a localhost development environment, not a production service.

## Start on Windows

Download the repository ZIP (Code → Download ZIP) or update your local checkout. With Python 3.11+ on PATH, run `Start.cmd` or `python office.py`. On first launch create the CEO password in the terminal (minimum 12 characters), then visit http://127.0.0.1:8765 and sign in as `ceo`. Ctrl+C stops the server. The local SQLite database persists in .data/demo.sqlite (excluded from Git); retain this folder privately if updating. Older databases are upgraded by adding tables.

## Explore the sales office

- CEO: overview, card pipeline, workforce, activity history, research campaigns.
- Create an executive from Workforce, then assign a research card with a due date and reason.
- Sign in as the executive to view only assigned leads, inspect their dossiers and record research notes.
- HR manages workforce without lead access. Marketing heads and supervisors assign leads and initiate research campaigns. The CEO and marketing head can edit the company profile.
- Deactivation revokes sessions and unassigns cards.
- Research, qualification, workforce task review and internal sales handover are available. Outbound delivery remains locked.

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

## Try Phase 4 qualification

Use fictional data first. From Workforce, create an active Sales closer. In Qualification, select a fictional lead and open its dossier.

1. Select Add evidence and record fictional source material for Service and customer fit, Confirmed requirement, Requested a next sales step, and Permission to contact. Each is a separate evidence entry. Mark the source as synthetic and attest that the sample is a checked fictional scenario.
2. A CEO, marketing head or supervisor selects the matching evidence during Review and score. The default rubric awards 20 + 30 + 25 = 75 points for these first three criteria. Explicit documented permission is a non-scored mandatory gate.
3. If all gates are met and the configured score threshold is met, approve an **internal** handover to the active sales closer. The sales closer logs in to accept or return it. Fictional handovers remain simulated and must never be used for real sales.
4. Try Record do-not-contact from the dossier: this removes any research assignment, cancels the active sales handover, blocks future qualification/high-score overrides, and prevents research claim for that organisation. There is no unblock action in this pilot.
5. Use Configure rubric (CEO or head only) to change the six weights, which must total 100, and the threshold (50–100). New policy versions require re-review for unhanded opportunities. Returning a handover, deactivating its closer, or submitting new evidence after a review also requires fresh approval.

Website evidence is a manually entered public URL and redacted observation/excerpt, not an automated crawl or verified technical diagnostic. Direct buying signals and contact permission require a human-entered direct prospect communication reference; public directories cannot establish them. Do not enter personal contacts, patient data, confidential client records, or private correspondence. The pilot does not independently validate operator claims.

## Try Phase 5 · Daily workstation

1. In Workforce create a fictional marketing executive and optionally a supervisor. Assign a synthetic lead from Lead intelligence to the executive with a due date.
2. Open Daily workstation as the CEO/supervisor or assigned executive. Check the seven-day IST calendar, actionable/overdue counts and assignment cards. Select **+ Task** on the card to plan research or an internal review; follow-up planning requires a reviewed contact-permission marker. Choose an IST deadline. A task never sends a message or starts a call.
3. Sign in as the assigned executive. Submit a redacted work result for review or reschedule an open/returned task. The supervisor, marketing head or CEO can approve, return with a note or cancel it. The task history captures the actor, reason, state and deadline changes.
4. Log a fictional completed interaction with a redacted note and attestation. An internal research update does not imply prospect interest. Non-opt-out outcomes do not change qualification or permission; submit separate evidence if appropriate. To test an opt-out, choose a simulated inbound email or phone interaction with outcome Opt out. The portal logs the restriction, removes the assignment and cancels incomplete tasks atomically.
5. Check supervisor workload cards. Overdue means an open/returned task's due timestamp has passed. Submitted tasks await review; they are not counted as actionable. Seven-day counts cover today plus the preceding six IST dates. Executive views only show their currently assigned leads and their own interaction records; managers retain historical task and interaction records. No employee ranking or inferred performance score is used. Calendar and due indicators update when refreshed; no external notifications/calendar sync yet.

Reassignment, deactivation, handover and contact blocking cancel open, returned or submitted work. Approved tasks remain historical. A new permission review requirement cancels active follow-up planning tasks. Do not record actual customer contacts, patient information or sensitive correspondence in this sandbox. Use synthetic test records and redacted business facts only.

## Developer checks

Run `python -m unittest -v` from this folder. The tests use temporary or in-memory data, mocked model responses and local HTTP only. Browser rendering could not be smoke-tested in the development environment. JavaScript syntax was checked.

## Boundaries

Do not expose this server to the public Internet or enter private personal/customer data. Authentication and permissions are a local development implementation, not production assurance. A matching service or evidence excerpt does not establish a requirement or purchase intent. AI research results remain unverified hypotheses and carry UNKNOWN sales readiness. Human reviewers can qualify an internal opportunity using separate evidence and mandatory gates. The score measures the weighted reviewed criteria, not likelihood of closing. Contact restriction is organisation-level within the local workspace/source identity; it is not a complete cross-channel suppression system. Outreach remains disabled.

Official interfaces referenced: [Wikidata Query Service](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service), [Ollama Generate API](https://docs.ollama.com/api/generate).
