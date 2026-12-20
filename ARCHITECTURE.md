# Architecture decision record · 01

## Current boundary
Browser → loopback Python HTTP server → local SQLite. GET / serves the development view. GET /status reads the fixed demo workspace. No public write endpoints. The local database is separate from Cloudflare validation D1. No office key, external API, AI inference, email or voice dependency. The logo remains MOMO branding.

## Queue contract
A composite workspace, lead and job type prevents duplicate seed tasks. A single atomic update issues a five-minute lease. A matching workspace and unexpired token can commit once. If interrupted the job is eligible again at expiry. Execution can repeat, so never attach external sends to this retry loop. The local functions are exercised by tests. No automatic scheduler runs.

## Planned internal edition
Use a modular Python application with separate identity, research, permissions, assignment and reporting modules. Add authenticated sessions before real data. Derive workspace from verified membership on every request. Add cross-workspace denial tests, audit trails, backups and restore drills before onboarding. Use PostgreSQL for shared deployments if needed. Keep hosting adapters separate. GitHub and Cloudflare are hosted services, optional for local execution.

CEO sees company outcomes. Marketing heads approve campaigns. Supervisors assign selected cards to one executive with due date and reason. Sales accepts or returns a handover. HR manages staff lifecycle without lead access. AI can draft and recommend only. Deactivation revokes access and requeues assignments.

## Office worker and outreach
During 09:00–17:00 IST a future authenticated client pulls jobs over HTTPS. Ollama stays local. When offline show last heartbeat and pending count. Store evidence, source and timestamp separately from buying intent. Opt-outs survive imports and reassignments. Uncertain permissions require review. Recheck restrictions at delivery and require human approval. Voice is deferred. V3 benchmarking paused. No automatic outreach.

## Next milestone
Add membership and role checks, a lead activity trail and a visual assignment board. Keep validation infrastructure isolated. This development server must be replaced before deployment.

## Phase 2 implementation

Adds local identity, random session tokens stored as hashes, PBKDF2 password hashing, same-origin POST checks, CSRF tokens, and role-scoped reads/writes. First CEO credentials are entered via terminal, never committed. Identity is workspace-scoped. Activity events record assignment and research-note changes. Sessions expire after eight hours; deactivation removes sessions and assignments. The pipeline deliberately blocks sales handover and all outbound actions. No production deployment is authorized. The old GET /status demo endpoint has been replaced with authenticated GET /api/office. Existing queue tables and functions remain unchanged.

Remaining production work includes hardened HTTP framework, TLS, robust rate limits, full authorization review, account recovery, password change, secure remote identity, audit retention, backups, tenant isolation testing, and cloud worker integration. Sales-ready and opt-out qualification issues remain open from validation. No real lead onboarding until those gates are addressed.

## Phase 3 implementation

The research department stores a company service/ICP profile and makes immutable profile snapshots per campaign. The initial pilot supports hospitals, universities and hotels in Andhra Pradesh. Each campaign is queued separately from its research jobs. The worker runs on the office PC with a local SQLite connection and a 15-second loop interval. It starts tasks only during 09:00–17:00 IST except for explicit synthetic-only override. A single worker instance is recommended. No Windows auto-start service is installed. The portal displays the last recorded worker heartbeat.

Discovery uses either labelled synthetic fixtures or a fixed Wikidata SPARQL endpoint, under explicit operator selection. The latter requests at most 20 rows and stores only organisation-level labels, source entity URL, query-match context, optional listed website metadata, and collection time. It makes no arbitrary URL fetches or personal-contact collection. Deduplication uses source entity IDs, not fuzzy company name matching. Exact-class and administrative-location joins deliberately limit coverage. The source adapter may need adjustment as Wikidata infrastructure changes.

Newly inserted prospects are queued with an immutable structured source snapshot and campaign profile. Earlier phase demo cards without snapshots cannot be analysed. Existing leads are never overwritten or automatically duplicated on later campaigns. Research workers use source-mode filters, expiring five-minute leases, bounded interruption attempts and atomic completion checks. Explicit network/model failures terminate in review-only state; no rapid retries. A human may retry failed research. A stale or duplicate lease cannot write new leads or overwrite the outcome. Blocking a lead before completion suppresses its analysis result.

The local Qwen adapter uses the fixed loopback Ollama generate endpoint with a structured schema. Only service names from the snapshot and exact excerpt substrings are accepted. The model's hypothesis and question are unverified suggestions. The result cannot set contact permission, confirmed requirement or sales-ready status. The demo worker returns explicitly simulated analysis. No autonomous tools, first-party site crawling, confidence score or outbound delivery are implemented.

The public-source adapter and local Qwen integration are implemented but not live-tested on this development machine. The synthetic pipeline, model response validation, interrupted lease recovery, duplicate protection, role checks and authenticated HTTP flow have passed automated tests. An actual browser smoke test could not run because the available Chromium launcher has no executable. The next pilot should validate the UI and local inference on the office PC before expanding source coverage.

## Phase 4 implementation

Adds an append-only human evidence ledger (source type, source reference, redacted excerpt, signal, actor and collection time), versioned configurable qualification policy, immutable review snapshots, and internal sales handovers with active assignment uniqueness. This is a local pilot. Website evidence is manually supplied; the system does not fetch arbitrary URLs, verify technical defects or independently authenticate a prospect response. Synthetic leads accept synthetic evidence only; real organisation records cannot be qualified using synthetic evidence. Direct need, engagement, authority, budget, timing and contact-permission signals require prospect-communication evidence on real organisation records. Explicit opt-out is handled immediately, not sent to the model.

The default rubric weights fit 20, confirmed need 30, explicit next sales step 25, authority 10, budget 10 and timing 5. The default threshold is 75/100, a design starting point rather than a calibrated conversion predictor. Permission is an additional non-scored gate; fit, need, engagement and permission must all have reviewed evidence, independently of score. An observed gap cannot satisfy confirmed need. Managers choose evidence IDs from the same workspace, lead and matching signal, then explicitly approve handover to an active sales closer. The human judgement and local permission marker do not establish regulatory compliance.

The policy is editable by CEO/head. Review snapshots store policy version, weights, evidence IDs, score, reviewer and note. New rubric versions invalidate unhanded readiness. New evidence clears prior approval; returned handovers and deactivated sales owners reset approval. Active handovers retain their review snapshot until returned/cancelled. The sales closer can see only current handovers assigned to them; sales accepts or returns. Research assignment and stage changes are disallowed during handover. Opt-out clears assignment, cancels handover and sets a sticky organisation-level BLOCKED permission. Research workers already avoid blocked leads and suppress results when a lead is blocked during analysis. Dedupe preserves existing restrictions. This is not cross-source entity resolution or contact-level suppression, and no outbound service is enabled.

The qualification centre exposes score-ranked cards, configurable rubric, per-lead evidence and gate dossier, and internal handover operations. Human judgement remains mandatory. Prior AI classification benchmark failures do not control this deterministic workflow, and no claim of model accuracy is made. Live AI and browser UI smoke testing remain outstanding. Automated tests exercise evidence constraints, invalid/stale approvals, role/workspace scoping, score gates, opt-outs, sales handover and authenticated HTTP integration against fictional records.
