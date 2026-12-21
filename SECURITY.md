# Security Policy

**LEAD PRO MAX** · **MOMO IT TECHNOLOGIES**

## Supported Scope

Security fixes target the latest commit on the `main` branch.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.
Report suspected issues privately to **info@momoittechnologies.com** with:

- A concise description of the issue and affected file/endpoint
- Steps to reproduce using **fictional/synthetic data only**
- Potential impact and any suggested remediation

We will acknowledge receipt and coordinate a fix before public disclosure.

## Built-in Security Boundaries

- **Local-first authoritative store:** The staff portal runs on `127.0.0.1:8765` only and must **not** be exposed directly to the public Internet without a hardened reverse proxy, TLS, MFA, and dedicated production hosting.
- **No automated outreach or voice agents:** SMTP/mailbox integrations, delivery endpoints (`/api/email-send`), and AI voice agents are intentionally absent.
- **Loopback-only AI inference:** Ollama (`qwen3:4b`) calls are restricted to `http://127.0.0.1:<port>/api/generate` with redirects and proxies disabled.
- **Secrets & private data:** `.data/`, SQLite databases, local backups, `cloud/wrangler.toml`, `cloud/wrangler.jsonc`, `cloud/wrangler.json`, and `.dev.vars*` are excluded via `.gitignore`.
- **Fail-closed Office Connect relay:** `cloud/worker.mjs` returns `503` without exact HTTPS `PUBLIC_ORIGIN`, distinct SHA-256 key hashes, and D1 binding; comparisons use Web Crypto `timingSafeEqual`.
- **Immutable audit & evidence ledgers:** Database triggers block `UPDATE`/`DELETE` on `activity`, `lead_evidence`, `qualification_review`, `task_event`, `email_event`, `deal_event`, and `ai_feedback`.
