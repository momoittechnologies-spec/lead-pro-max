# LEAD PRO MAX · MOMO IT TECHNOLOGIES

[![CI (Offline Checks)](https://github.com/momoittechnologies-spec/lead-pro-max/actions/workflows/ci.yml/badge.svg)](https://github.com/momoittechnologies-spec/lead-pro-max/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Outreach: Disabled](https://img.shields.io/badge/Automated_Outreach-Disabled-00897f.svg)](#boundaries)
[![Local AI: Ollama Qwen3:4b](https://img.shields.io/badge/Local_AI-Ollama_Qwen3%3A4b-2449e8.svg)](#local-qwen-and-live-source-pilot-optional)

Enterprise-grade, human-in-the-loop virtual sales office through **Phase 19 (`v19.0.0`)**: Office Connect control plane, CEO command centre, local sales closing, email intelligence, daily marketing workstation, evidence-based qualification, multi-region AI research pilot (Wikidata + OpenStreetMap Overpass city bounding boxes), provenance-tagged CSV import with inline dry-run preview & DNC protection, SSRF-safe single-page public summaries, silent Windows background operation, and repeat-opportunity renewal cycles. **Zero paid APIs, zero external runtime packages (Python stdlib), zero AI voice agents, and zero automated outreach.** The office portal remains a localhost operational workspace, not an internet-facing public SaaS server. Source code is published under [Apache License 2.0](LICENSE) (see [NOTICE](NOTICE), [SECURITY.md](SECURITY.md), and [CHANGELOG.md](CHANGELOG.md)); private `.data/`, databases, backups, and deployment configs remain strictly local and excluded by `.gitignore`.

## Start on Windows

Download the repository ZIP (Code → Download ZIP) or update your local checkout. With Python 3.11+ on PATH, run `Start.cmd` or `python office.py`. On first launch create the CEO password in the terminal (minimum 12 characters), then visit http://127.0.0.1:8765 and sign in as `ceo`. Ctrl+C stops the server. The local SQLite database persists in .data/demo.sqlite (excluded from Git); retain this folder privately if updating. Older databases are upgraded by adding tables.

### Silent background mode (no open `cmd` windows)

After initial setup, run `.\Install-Office-Schedule.ps1` once in PowerShell to register silent `pythonw.exe` Windows Task Scheduler tasks for both **LEAD PRO MAX Portal** and **LEAD PRO MAX Office Connect** (logs go to `.data\logs\portal.log` and `.data\logs\bridge.log` with automatic 5 MB rotation). Use `.\Status-Office.ps1` to check status/health and `.\Stop-Office.ps1` (or `.\Stop-Office.ps1 -Disable`) to stop cleanly.

## Phases 17–19 · Compliant discovery, city bounding boxes & operational polish

- **OpenStreetMap Overpass (`OVERPASS`):** Free ODbL public directory connector across `Andhra Pradesh`, `Telangana`, `Karnataka`, `Tamil Nadu`, and `Maharashtra` for hospitals, universities, and hotels—now with **16 curated city/hub bounding boxes** (`Visakhapatnam`, `Vijayawada`, `Tirupati`, `Guntur`, `Kadapa`, `Hyderabad`, `Warangal`, `Bengaluru`, `Mysuru`, `Mangaluru`, `Chennai`, `Coimbatore`, `Madurai`, `Mumbai`, `Pune`, `Nagpur`) for fast spatial-index queries. Collects organisation-level metadata only and explicitly drops `phone`/`email`/`contact:email` tags.
- **CSV organisation importer (`POST /api/import-csv`):** Manager-only inline **dry-run preview modal** with chips (`Ready to import`, `Fuzzy duplicates`, `DNC blocked`, `Row errors`), **Edit CSV**, and one-click **Confirm & import** (up to 100 rows). Requires provenance, ignores personal contact columns, and blocks sticky `DO_NOT_CONTACT` near-matches.
- **Single-page public summary (`POST /api/fetch-page-summary`):** Operator-initiated inside **Add evidence** on organisation records (hidden on synthetic scenarios, never bulk crawling). Blocks all private/loopback/metadata IPs, enforces `robots.txt` (fails closed), disables redirects/proxies, caps HTML at 200 KB, and redacts emails/Indian phone numbers for human review & attestation.
- **Campaign retry & diagnostics:** Manager-only `POST /api/campaign-retry` (**Retry campaign** button on failed campaign cards), `python worker.py --diagnose --check-overpass` (minimal 1-result Vijayawada bbox probe), and actionable `UPSTREAM_GATEWAY` guidance for transient `HTTP 502`/`503`/`504` responses.
- **Lead pipeline filters & DNC badge:** Source dropdown (`OpenStreetMap`, `Wikidata`, `CSV import`, `Manual intake`, `Synthetic`) and `Possible DNC match` advisory badges directly on Kanban cards.

## Explore the sales office

- CEO: executive command centre, overview, card pipeline, workforce, activity history and research campaigns.
- Create an executive from Workforce, then assign a research card with a due date and reason.
- Sign in as the executive to view only assigned leads, inspect their dossiers and record research notes.
- HR manages workforce without lead access. Marketing heads and supervisors assign leads and initiate research campaigns. The CEO and marketing head can edit the company profile.
- Deactivation revokes sessions and unassigns cards.
- Research, qualification, workforce task review and internal sales handover are available. Outbound delivery remains locked.

## Try the research workflow

1. Open AI Research and inspect/edit the seeded MOMO service profile. It is a suggested starting profile, not a fresh website audit.
2. Create a campaign. Select Synthetic sandbox and one of the three pilot sectors across five supported India regions (`Andhra Pradesh`, `Telangana`, `Karnataka`, `Tamil Nadu`, `Maharashtra`).
3. Double-click `Start-Research-Demo.cmd` in a second terminal. It processes synthetic campaigns and simulates AI results, even outside office hours. Keep the main portal running.
4. Refresh the Research Department to view discovery counts, worker heartbeat and jobs finished. Then open Lead intelligence → View research dossier. Each report is explicitly marked simulated, with source facts, research questions and unknown buying intent.
5. Stop the demo worker with Ctrl+C. Keep at most one worker running.

## Local Qwen and live-source pilot (optional)

- For synthetic data with actual local model inference, first start your existing Ollama installation and confirm `qwen3:4b` is available with `ollama list`. Run `Start-Research.cmd` (or `python worker.py --mode local-ai`). Create a fresh synthetic campaign for a sector you have not yet processed. Previously discovered organisations are not duplicated.
- For real organisation-level Wikidata records, choose the Wikidata source in a campaign and explicitly confirm public-source discovery. Run `python worker.py --mode live` in the second terminal. Only this mode processes Wikidata tasks. Starts new jobs between 09:00 and 17:00 IST; an in-flight operation may finish after hours. The PC must be on; a worker restart reclaims expired leases. It does not automatically start with Windows yet.
- The discovery connector makes one small query using fixed sector and geographic identifiers (up to 20 rows). Coverage is incomplete; listed websites are metadata only and are not crawled. No personal contacts are collected. The source rendering is a structured snapshot, not a first-party statement. Validate it during review.
- Failed research jobs display an error and remain review-only; retry from the dossier after checking the endpoint. Failed discovery campaigns can be re-queued via **Retry campaign** (managers only, respecting the 1-pending-per-source guard). Run `python worker.py --diagnose --check-live --check-overpass` to check external Wikidata and Overpass reachability.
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

## Try Phase 6 · Email intelligence

Use fictional organisations and redacted text in this sandbox.

1. On **AI Research → Company intelligence**, confirm the service profile. Create or reuse a fictional executive and assign a synthetic lead from Lead intelligence.
2. Open **Email intelligence** as a manager. Create a service campaign, selecting one of the profile's services and a reusable template (Introduction, Neutral follow-up or Service discussion). The campaign stores its own company/service/template snapshot. All drafts in a campaign use this snapshot; changing the company profile does not rewrite older campaigns.
3. Select **+ Draft**, choose the campaign and assigned organisation. Template mode is immediate and requires no model. Local Qwen mode queues a generation job. For a synthetic lead, start the existing `Start-Research.cmd` worker during office hours or run `python worker.py --mode local-ai --once --after-hours-demo` for a single synthetic test outside office hours. For real organisation-level records (if already approved for the research pilot), the existing `--mode live` worker processes Qwen jobs only during 09:00–17:00 IST. Do not start two workers. Refresh the portal after a generation finishes. AI text is unverified and must be reviewed; invalid/incomplete model outputs fail closed with an error. A manager can retry it or the owner can write a manual draft.
4. Open a draft, verify the wording and edit it if necessary. Submit for review with a content attestation. A manager can return the draft or approve its exact revision only when the current qualification review includes documented contact permission. For a fictional lead, record synthetic permission evidence in Qualification, then select it in Review and score. Content approval is internal; it never grants a sending authorization. Managers can also prepare drafts for assigned executives and review those drafts.
5. An approved draft can create one linked internal follow-up task (IST due time). Find it in Daily workstation; reschedule, submit and review there. No email is scheduled for actual delivery. Cancellation, reassignment, handover, permission withdrawal, policy change (approved drafts) or opt-out cancel affected draft plans and open linked tasks.
6. Record a fictional response with a redacted note, human classification, explicit stop-request decision and actual/simulated response time. A confirmed opt-out overrides other categories and atomically logs evidence, blocks the organisation, removes its assignment and cancels all active work. Unclear/declined responses and possible stop wording cancel preparation and reset reviewed permission for fresh human assessment. Interest and questions do not promote a lead or grant permission. The keyword hint is intentionally limited (some English and Telugu phrases), is not a comprehensive opt-out classifier, and cannot substitute for human interpretation. All response labels are human-entered except the conservative hold/stop overrides.
7. Review the service campaign cards, draft queue and human-recorded reply counts. Draft history retains content revisions and actor/time; cancelled records remain visible to managers. Metrics are preparation activity, not email deliverability, opens, clicks, conversion or revenue.

The Email Intelligence module has **no SMTP, mailbox synchronization, mail credentials, delivery endpoint, recipient address collection or tracking**. Actual messaging remains disabled, including for approved drafts. The local Qwen integration uses the existing fixed loopback endpoint and office-hours worker. The model sees only provider/service, organisation name, template and structured industry context, not private messages, personal data or raw websites. Real-world model quality has not been validated. All 3 templates are reusable internal starting points, not calibrated sales copy. User-entered text must be redacted; basic checks reject obvious links, email addresses and markup but cannot ensure privacy or factual accuracy. Sales closers retain their separate handover workflow; HR does not receive email data.

## Try Phase 7 · Sales closing department

Use the fictional seeded records. Do not enter actual personal contacts, sensitive client details, contracts or confidential quotation data in this development sandbox.

1. From Workforce, create an active sales closer. In Qualification, add fictional fit, need, next-step and permission evidence; review and approve the handover. Open **Sales closing**. Only the assigned sales closer can accept the pending handover. Acceptance creates exactly one Discovery deal; older accepted handovers are migrated when the database opens.
2. Sign in as the sales closer. Open the deal and document a confirmed requirement or a question with a redacted source reference. Confirmed records are human-attested, not inferred by AI. Archive a superseded or mistaken record and enter its correction. Adding or archiving requirements supersedes current quote revisions and returns the deal to Discovery.
3. Create a meeting/demo plan with an IST due time, duration and agenda. The portal prevents overlapping active internal plans for the same closer. Reschedule, cancel or attest that a meeting actually occurred once its planned start has passed. These records never book meetings or send invitations to any external calendar.
4. Prepare an internal quotation/proposal with the documented scope, exact INR amount, commercial terms and validity date. At least one active confirmed requirement is required. A closer submits the immutable revision; a manager reviews and approves or returns it. A new revision supersedes the previous approval. A submitted quote must be returned before revision. The amount is stored in integer paise; the portal does not calculate GST, issue a tax invoice, create a payment request or generate a customer-facing document.
5. Once the current quote is approved and not expired, log a redacted negotiation discussion/source. The deal moves into Negotiation. If the prospect accepts the exact approved terms, the closer requests Won closure with a redacted written-acceptance reference and evidence summary. For Lost closure, provide a documented decision and reason. A manager separately approves or returns the closure request. Pending closure freezes other deal edits. A win requires an unexpired approved quote, documented negotiation and human attestation; no AI or software can confirm actual contractual acceptance.
6. View stage cards, pending approvals, meeting plans, loss-reason counts and the sales team activity cards. The hypothetical quote forecast sums current approved, unexpired quotes on open actionable deals (excluding pending lost closures), without probability multipliers. Won contract value is the approved quote amount on reviewed Won deals; it is not collected cash, invoiced revenue, or accounting recognition. All synthetic and other organisation totals are separate. Real-world data remains unvalidated.
7. Returning a handover, deactivating its closer or recording opt-out cancels unfinished deal work, pending closure and quote/meeting plans. Won/lost outcomes remain historical and cannot be reopened through this pilot. The organisation-level opt-out remains sticky, including after closure. Sales closers get only their current accepted deals; managers retain all scoped history. HR and marketing executives do not receive commercial records. Commercial detail is not copied into the general activity log.

Phase 7 deliberately has no automatic customer calls, emails, meeting invites, proposal dispatch, e-signatures, invoices, accounting or payment processing. The current one-terminal-outcome-per-lead model does not yet support repeat purchases or reopening a lost deal; that requires a later account/opportunity history design. Commercial records are operator-attested and must be verified before real use.

## Phase 8 · CEO Executive Command Centre

The CEO now lands on the executive dashboard after signing in. Choose **Organisation records** (default, excludes fictional records) or **Fictional simulation**, and a 7, 30 or 90 day activity window. Press Refresh to read a new workspace snapshot.

- **Commercial indicators:** open quotation value is the sum of valid approved quotations on actionable accepted deals, excluding pending lost closures. Won contract value and win rate use reviewed deal outcomes in the selected period. Won contract value is not cash received, and no win rate is calculated without closed won/lost deals.
- **Funnel:** all-time distinct recorded leads, human-reviewed leads, approved handovers, accepted sales deals and won leads. These are historical milestones, not current stages. Repeated reviews and handovers do not multiply a lead. Seed records without timestamps contribute to the fictional all-time funnel but not to the activity trend.
- **Activity trend:** switch between discovery, first review, first acceptance, won and lost. Periods start at midnight IST and include today up to the current snapshot. Seven-day views use daily bins; longer periods use up to seven days per bin.
- **Management action queue:** overdue assignments/tasks/meetings, stale work leases, research or generation exceptions, review and approval queues, expired quotes and worker availability/mode issues are derived from recorded states. Counts can overlap; this is not automated root-cause diagnosis.
- **Departments:** discovery, Qwen and simulated analysis, qualification gates, human marketing workload, email draft status and sales stages. Seed-only research jobs lacking input are not counted as actionable queued AI work. Email delivery stays disabled.
- **Workforce:** workspace-wide active role counts; drill into marketing executive and sales closer activity cards. Workload/financial counts are filtered by source and period where indicated. Counts are descriptive, not staff ratings or commission calculations.
- **Worker status:** current workspace heartbeat, reported mode and state, 09:00–17:00 IST schedule, source/Qwen compatibility. A heartbeat older than 180 seconds is stale. Telemetry does not prove that Ollama or the GPU is healthy. The portal cannot process AI work when its office worker is unavailable.

Click a department/action link to investigate the underlying workflow. The sales link sets the selected source; other departments retain their own source visibility and can include both sources. The executive analytics endpoint is read-only and requires an authenticated CEO session. All queries are workspace-scoped and omit raw lead evidence, notes, contact details and email bodies. Reporting reads the current local database; no cloud sync/export, automatic actions, external analytics, model calls or paid services are added. The dashboard uses responsive cards and native progress charts rather than spreadsheets.

## Phase 9 · Office Connect & infrastructure

Office Connect adds an independent Cloudflare Worker/D1 control portal, with a persistent synthetic research-request queue, status snapshots and separate CEO access/machine credentials. The office PC connects outbound over HTTPS, imports each request once, and processes jobs with the existing office-hours worker. If the PC is off, the cloud request remains queued and the last snapshot is labelled stale. The full employee application stays local; it is not served from Cloudflare.

The connected worker also creates verified local database backups, supports non-destructive restore staging and uses an OS lock to avoid simultaneous local workers. Optional Windows Task Scheduler registration starts it at logon/9 AM. Real organisation aggregates are opt-in and actual lead-level information is not published. No new paid dependencies, voice agents or sending features.

Follow the **[Phase 9 deployment and pairing runbook](cloud/DEPLOYMENT.md)**. Deployment requires a new dedicated D1 database, actual Worker origin and locally generated independent secret fingerprints; no secrets are preconfigured. Until paired and tested, the existing localhost office remains fully independent.

## Developer checks

Run `python -m unittest -v` from this folder, or `.\Verify-All.ps1` for the full offline verification suite (Python tests, `python worker.py --diagnose`, JS syntax checks, PowerShell AST checks, and `cloud/test_worker.mjs` on Node 22.13+). The tests use temporary or in-memory data, mocked model responses and local HTTP only. Live local UI smoke checks run against an isolated disposable fictional database.

## Phase 10 · Hardening, diagnostics & UX upgrades

- **Windows backup fix:** fixed `backup.py` `os.fsync()` file mode (`r+b`) so automated daily backups, `Start-Backup.cmd`, and `stage-restore` work reliably on Windows NTFS; `bridge.py` reports safe error diagnostics on failure.
- **Security & concurrency:** `office.py` uses `ThreadingHTTPServer` with socket timeouts, SQLite WAL mode, strict JSON parsing (`NaN`/`Infinity` rejected), `Referrer-Policy` / `Permissions-Policy` headers, per-username exponential login backoff, login/logout audit events, self-service password change, CEO password reset/session revocation, HR peer-deactivation guard, database-level immutability triggers on audit/evidence/event ledgers, optional two-person Segregation of Duties (`workspace_policy`), and best-effort NTFS ACL restriction (`icacls`) on `.data/` and `.data/bridge.json`.
- **Performance & worker fairness:** eliminated N+1 SQL queries in qualification, email, workstation, and sales views; added missing indexes and paginated `/api/section/*` endpoints; updated `worker.py` with fair round-robin scheduling and adaptive sleep (1s while busy, 15s idle).
- **Research & local AI:** added `python worker.py --diagnose` (with optional `--check-live`), loopback-only `.data/worker.json` tuning (`keep_alive='5m'`), `<think>` leak detection, richer Wikidata queries (`schema:description`, district/area, optional subclass/offset, curated multi-region registry), 20 fictional fixtures per sector, manual organisation intake, expanded English/Telugu stop hints, `Start-Research-Live.cmd`, and local `ai_feedback` benchmarking.
- **UI & Office Connect:** hash routing, dossier `← Back` navigation, deactivation impact counts, consistent IST timestamps, live email word counter, inline SVG Command Centre trend chart, printable internal deal summary, Web Crypto `timingSafeEqual`, enabled Worker logs/traces in `cloud/wrangler.jsonc.example` and `cloud/wrangler.toml.example`, structured error logging, and backup/bridge health reporting in cloud snapshots. Outbound delivery and voice agents remain disabled.

## Phase 11–12 · Live Qwen validation, CEO operations & repeat opportunities

- **Live `qwen3:4b` smoke test:** `python worker.py --smoke-ai` runs read-only fictional loopback checks; tuned prompts cut research quotes to concise excerpts (`low_info=False`, ~2.3s warm) and natural MOMO-signed email drafts (~3.4s, ~46 words).
- **Multi-region campaigns & department filters:** New discovery campaigns expose region (`Andhra Pradesh`, `Telangana`, `Karnataka`, `Tamil Nadu`, `Maharashtra`), Wikidata page offset, and subclass matching. Search/source filters now span Qualification, Daily workstation, Email intelligence, Sales, and Activity log, with a forced initial-password banner and Command Centre period-over-period delta chips.
- **Safe CEO operations:** CEO-only `POST /api/backup` triggers verified local SQLite backups from Command Centre; CEO/HEAD-only `GET /api/export/pipeline.csv` exports strictly redacted summary columns with CSV formula-injection neutralization.
- **Repeat opportunities & modern polish:** Explicit CEO/HEAD `opportunity_cycle` renewal flow (`POST /api/opportunity-reopen`) opens a fresh qualification cycle after closed `WON`/`LOST` deals while keeping prior deal history immutable and opt-outs permanently sticky. Added inline SVG navigation icons, `aria-current="page"`, `/` search shortcut, modal focus restoration, `ETag`/`304` static asset caching, MOMO SVG brand mark in Office Connect, and Node 20–compatible `cloud/test_relay_compat.mjs`.

## Boundaries

Do not expose this server to the public Internet or enter private personal/customer data. Authentication and permissions are a local development implementation, not production assurance. A matching service or evidence excerpt does not establish a requirement or purchase intent. AI research results remain unverified hypotheses and carry UNKNOWN sales readiness. Human reviewers can qualify an internal opportunity using separate evidence and mandatory gates. The score measures the weighted reviewed criteria, not likelihood of closing. Contact restriction is organisation-level within the local workspace/source identity; it is not a complete cross-channel suppression system. Outreach remains disabled.

Official interfaces referenced: [Wikidata Query Service](https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service), [Ollama Generate API](https://docs.ollama.com/api/generate).
