# Changelog

All notable releases of **LEAD PRO MAX** by **MOMO IT TECHNOLOGIES**.

## Phase 21 (`v21.0.0`) — 2026-12-21
- **24/7 Continuous Operation:** Removed the `09:00–17:00 IST` time constraint across `worker.py`, `bridge.py`, `commandcentre.py`, `cloud/worker.mjs`, and `cloud/ui.mjs`. Local workers and Office Connect now operate 24/7 whenever online.
- **AI-First Plain-English Lead Discovery (`POST /api/smart-discover`):** Added natural-language discovery bar with one-click starter chips (`Hospitals in Vijayawada`, `Pharmacies in Bengaluru`, `Banks in Hyderabad`, `Hotels in Kochi`, `Sample demo`), city aliases (`vizag`, `bangalore`, `hyd`, `cochin`, `trivandrum`, `baroda`), automatic directory/bbox selection, and one-click launch.
- **Critical DNC & UX Fixes (paying-customer audit remediation):**
  - Stripped legal suffixes (`Pvt Ltd`, `Private Limited`, `Ltd`, `LLP`, `Inc`, `Corp`, `Co`) in `identity.normalize_org_name()`, closing the fuzzy DNC bypass (`Orchid Retail` vs `Orchid Retails Pvt Ltd`).
  - Upgraded `#/board` DNC badges to fuzzy `>= 0.86` matching (`qualification.py`) and added **Delete** on queued/errored campaigns without linked leads (`POST /api/campaign-delete`).
  - Overhauled responsive CSS (`minmax(0,1fr)`, `min-width:0`, scrollable mobile nav, balanced `#/board` toolbar, compact 2-column card actions) eliminating horizontal overflow across `390×844`, `1024×768`, and `1440×900`.
  - Added `hashchange` routing, logout hash reset, role-aware landing views (`CEO → command`, `HR → team`, `Sales → sales`, `Exec → workstation`, `Head/Supervisor → board`), hard `must_change_password` modal lock, unsaved-changes confirmation, checkbox attestation, valid-only `Add evidence` origin filtering, pre-submit permission reset warning, pinpointed email-draft validation errors, human-readable sales activity labels, hidden raw UUIDs in deal timeline, pluralization helper, inline SVG `/favicon.ico`, and upgraded SVG trend chart with Y-axis & value labels.
- **Health endpoint version:** Bumped `GET /api/health` to `21.0` with `schedule: '24/7'`.

## Phase 20 (`v20.0.0`) — 2026-12-21
- **Silent AI worker scheduling & ops hardening:** Updated `worker.py` to call `redirect_if_windowless('worker.log')` (after `--diagnose`/`--smoke-ai` early exits so terminal diagnostics remain on stdout). Added optional `-IncludeWorker` and `-WorkerMode demo|local-ai|live` (default `live`) parameters to `Install-Office-Schedule.ps1` to register a third silent `pythonw.exe` task (**LEAD PRO MAX AI Worker**), keeping the default 2-task install with a tip when omitted. Updated `Status-Office.ps1` (`LEAD PRO MAX AI Worker` + `worker.log`), `Stop-Office.ps1` (stops task and matching `worker.py` processes), and `Verify-All.ps1` (`node --check cloud/ui.mjs`).
- **Curated discovery expansion (`research.py`):** Expanded from 3 to **5 curated sectors** by adding `PHARMACY` (`Pharmacies`, `wd:Q13107184`, OSM `amenity=pharmacy`) and `BANKING` (`Banks`, `wd:Q22687`, OSM `amenity=bank`), each with 20 fictional fixtures. Expanded from 5 states / 16 cities to **7 states / 22 curated city bounding boxes** by adding `Kerala` (`IN-KL`, `wd:Q1186`: `Kochi`, `Thiruvananthapuram`, `Kozhikode`) and `Gujarat` (`IN-GJ`, `wd:Q1061`: `Ahmedabad`, `Surat`, `Vadodara`).
- **Read-only duplicate-name review queue (`GET /api/duplicates`):** Added manager-only `research.duplicate_candidates(db, user, threshold=0.86, limit=50)` (uses `identity.normalize_org_name` + `difflib.SequenceMatcher`, never merges/deletes leads). Exposed `GET /api/duplicates` and added the **Review duplicates** button (`#review-dupes-btn`) in `#board` opening a modal with `DNC conflict` and `Cross-source` badges, similarity %, and Qualification dossier links whose `← Back` action returns to the duplicates list.
- **Health endpoint version:** Bumped `GET /api/health` to `20.0`.
- **Tests:** Added `test_worker_redirects_windowless_and_cloud_ui_syntax` (`test_infrastructure.py`), `test_phase20_sectors_regions_and_duplicate_candidates` (`test_research.py`), and `test_phase20_duplicates_http` (`test_research_http.py`); updated health assertions to `20.0`.

## Phase 19 — 2026-12-21
- **Campaign retry (`POST /api/campaign-retry`):** Added manager-only **Retry campaign** button on errored discovery campaigns (`research.retry_campaign()`), respecting the single-pending-per-source guard and recording an immutable `CAMPAIGN_REQUEUED` audit entry.
- **Overpass diagnostics & transient error guidance:** Added `python worker.py --diagnose --check-overpass` (minimal 1-result Vijayawada bbox probe) and classified `HTTP 502`/`503`/`504` as `UPSTREAM_GATEWAY` with actionable retry/bbox guidance.
- **Lead intelligence source filter & DNC badge:** Added `#board-source-filter` (`OpenStreetMap`, `Wikidata`, `CSV import`, `Manual intake`, `Synthetic`) and surfaced `Possible DNC match` warning badges directly on Kanban cards.
- **Health endpoint version:** Bumped `GET /api/health` to `19.0`.

## Phase 18 — 2026-12-21
- **Curated city bounding-box Overpass discovery (`OSM_CITIES`):** Added strictly enumerated city/hub bounding boxes across all 5 supported states (`Visakhapatnam`, `Vijayawada`, `Tirupati`, `Guntur`, `Kadapa`, `Hyderabad`, `Warangal`, `Bengaluru`, `Mysuru`, `Mangaluru`, `Chennai`, `Coimbatore`, `Madurai`, `Mumbai`, `Pune`, `Nagpur`). Replaces slow full-state `admin_level="4"` scans with fast spatial-index bbox queries while preserving zero arbitrary QL injection. Added idempotent `campaign.city` migration.
- **Inline CSV dry-run preview modal:** Dry-run preview now stays inside the modal showing structured chips & lists (`Ready to import`, `Skipped fuzzy duplicates`, `Blocked — DNC`, `Row errors`) with **Edit CSV** and one-click **Confirm & import N rows**.
- **Campaign modal progressive disclosure & dossier fix:** Dynamically shows **City / hub** only for Overpass and offset/subclass options only for Wikidata; hides public-source approval on Synthetic sandbox; fixed `OVERPASS` research dossier heading to display **OpenStreetMap source snapshot**.
- **Health endpoint version:** Bumped `GET /api/health` to `18.0`.

## Phase 17 — 2026-12-21
- **OpenStreetMap / Overpass discovery (`OVERPASS`):** Added fixed-endpoint ODbL Overpass QL connector (`overpass-api.de`) across `AP`, `TS`, `KA`, `TN`, and `MH` for hospitals, universities, and hotels. Extracts org-level metadata only and explicitly drops `phone`/`email`/`contact:email` tags. Includes idempotent SQLite table migration preserving existing rows and foreign keys.
- **Provenance-tagged CSV importer (`POST /api/import-csv`):** Dry-run preview + commit import (up to 100 rows), ignores personal contact columns, runs `difflib` fuzzy deduplication, and blocks near-matches against sticky `DO_NOT_CONTACT` organisations.
- **SSRF-safe single-page public text extractor (`POST /api/fetch-page-summary`):** Operator-initiated only (never bulk crawling). DNS-checks and blocks all non-global/loopback/metadata IPs, enforces `robots.txt` (fails closed), `NoRedirect` + `ProxyHandler({})`, 200 KB HTML limit, stdlib `HTMLParser`, and redacts emails/Indian phone numbers for human review & attestation.
- **Health endpoint version:** Bumped `GET /api/health` to `17.0`.

## Phase 16 — 2026-12-21
- **Silent background Windows operation:** Added `redirect_if_windowless()` (`office.py`, reused by `bridge.py`) so `pythonw.exe` writes line-buffered UTF-8 logs to `.data/logs/portal.log` and `.data/logs/bridge.log` (with 5 MB rotation) and fails cleanly if no initial CEO password exists.
- **Task Scheduler suite:** Upgraded `Install-Office-Schedule.ps1` to register both **LEAD PRO MAX Portal** and **LEAD PRO MAX Office Connect** silently via `pythonw.exe` (limited user privilege, no admin needed). Added `Status-Office.ps1` and `Stop-Office.ps1` (supports `-Disable`).
- **Tests & CI:** Added `test_redirect_if_windowless_and_rotation` and PowerShell AST checks for all new scripts in `Verify-All.ps1` and `.github/workflows/ci.yml`.

## Phase 15 — 2026-12-21
- Added **Prune old cancelled** button in `cloud/ui.mjs` (`POST /api/archive-requests`), updated `cloud/DEPLOYMENT.md` to `wrangler.jsonc.example`, added cross-language Python ↔ Node snapshot contract test (`test_infrastructure.py`), and JSONC CI validation.

## v14.0.0 — 2026-12-21
- **Asset optimization:** Resized `logo.png` from `2020×340` (`371 KB`) to crisp retina `560×94` (`38 KB`, **90% smaller**).
- **Modular frontend helpers:** Extracted shared DOM/formatting utilities into `ui/format.js` and accessible inline SVG trend chart rendering into `ui/charts.js` (zero bundler, strict `script-src 'self'` CSP, `ETag`/`304` cached).
- **Health endpoint version:** Bumped `GET /api/health` version to `14.0`.
- **Governance:** Added `CHANGELOG.md` and published official `v14.0.0` release notes.

## Phase 13 — 2026-12-21
- Added verbatim **Apache License 2.0** (`LICENSE`), trademark/safety `NOTICE`, and corporate `SECURITY.md`.
- Added minimal loopback liveness check `GET /api/health`, read-only `python backup.py verify <file>`, safe 30-day cancelled-row pruning (`POST /api/archive-requests`) on Cloudflare Office Connect, and self-service **Sign out other devices now** in the password modal.
- Added GitHub Actions CI concurrency cancellation and removed duplicate branch push triggers; added README badges and updated `cloud/DEPLOYMENT.md`.
- Protected `cloud/wrangler.jsonc` and `cloud/wrangler.json` in `.gitignore`.

## Phase 12 — 2026-12-20
- Added explicit CEO/HEAD **repeat-opportunity renewal cycles** (`opportunity_cycle`, `POST /api/opportunity-reopen`) preserving immutable `WON`/`LOST` history and sticky opt-outs.
- Replaced sidebar Unicode glyphs with crisp inline `aria-hidden` SVG icons; added `aria-current="page"`, `/` search shortcut, modal focus restoration, and `ETag`/`304` static asset caching.
- Fixed 6 UI issues discovered during live browser walkthrough (immediate Activity log refresh after `Backup now`, top-aligned `<main>`, CEO badge height, single-line INR currency formatting, empty-search copy, duplicate role label).
- Reused WDQS policy-compliant `User-Agent` and classified `HTTP 429` as `RATE_LIMITED`.

## Phase 11 — 2026-12-20
- Wired multi-region (`Andhra Pradesh`, `Telangana`, `Karnataka`, `Tamil Nadu`, `Maharashtra`), `query_offset`, and `include_subclasses` discovery campaigns end-to-end.
- Added `python worker.py --smoke-ai` and tuned live local `qwen3:4b` prompts (`~2.3s` exact research quote, `~3.4s` MOMO-signed 46-word draft).
- Added search/source filters across departments, forced initial-password banner, Command Centre period-over-period delta chips, inline SVG MOMO brand mark in Office Connect, CEO `POST /api/backup`, formula-safe redacted `GET /api/export/pipeline.csv`, and Node 20–compatible `cloud/test_relay_compat.mjs`.

## Phase 10 — 2026-12-20
- **10A (Critical fixes):** Fixed P0 Windows `os.fsync()` `'rb'` backup regression (`r+b`), unclosed SQLite handle in tests, pre-filter `LIMIT 100` activity visibility, swallowed domain error messages, 180s unified staleness threshold, and UTF-8 reads.
- **10B (Security & concurrency):** `ThreadingHTTPServer` with 15s timeout, SQLite WAL mode, strict JSON parsing, `Referrer-Policy` / `Permissions-Policy`, per-username exponential login backoff, password change/reset/session revocation, HR peer-deactivation guard, database-level immutability triggers across 6 ledger tables, optional two-person Segregation of Duties (`workspace_policy`), and best-effort OS ACL hardening (`icacls`/`chmod`).
- **10C (Performance):** Eliminated N+1 queries across 4 views, added 8 indexes, modular `/api/section/*` pagination, and fair round-robin worker scheduling with adaptive sleep.
- **10D (Research & diagnostics):** `python worker.py --diagnose`, loopback-only `.data/worker.json` tuning (`keep_alive='5m'`), `<think>` leak detection, richer Wikidata SPARQL (`schema:description`, area labels), 20 fictional fixtures/sector, manual organisation intake, expanded English/Telugu stop hints, and immutable `ai_feedback` ledger.
- **10E (UI polish):** Hash routing, modal `← Back` navigation, deactivation impact counts, consistent IST timestamps, live email word counter, accessible SVG trend chart, and print-only internal deal summaries.
- **10F (Office Connect):** Web Crypto `timingSafeEqual()`, structured error logs, custom HTTPS origin support, `backup_status`/`bridge_error`/`imported_requests` snapshot parity, `cloud/wrangler.jsonc.example` with logs/traces enabled, and `Verify-All.ps1`.

## Phases 1–9 — Prior Foundation
- Local SQLite workspace, RBAC (6 roles), Wikidata/synthetic research worker, evidence-based qualification rubric & sticky opt-outs, daily IST workstation, draft-only email intelligence, supervised sales closing, CEO Command Centre, and optional Cloudflare Worker/D1 Office Connect relay.
