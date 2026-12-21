# Office Connect — Phase 9 deployment runbook

**Purpose:** a private remote CEO snapshot and persistent synthetic research request queue. The existing local office remains the authoritative app. Office Connect does not expose the existing SQLite server or Ollama and is not a replacement for the workforce portal. There is no voice, delivery, mail, contact-data or live research endpoint in the relay.

## 0. Prepare on the office PC

- Use the latest repository **main** branch (`momoittechnologies-spec/lead-pro-max`). Preserve your existing private `.data` directory; never upload it to GitHub. Stop all local workers before updating.
- Python 3.11+ and Git already exist on the office PC. Ensure Node.js/npm (a supported release for Wrangler 4) are installed if you plan to deploy from this PC. Use your company's existing Cloudflare account, on the Workers Free plan. Do not upgrade to paid services or reuse the older validation Worker/D1.
- Start `Start.cmd` once, sign in locally, and confirm the office is operational. Run `Start-Backup.cmd` to create a pre-deployment backup.
- The relay is optional. The current local office still operates without Cloudflare or an internet connection (except its existing approved public-source discovery), and no cloud account is required for local simulation.

## 1. Create a dedicated D1 database and Worker configuration

Run these commands from PowerShell in the repository root, after updating it. Check the signed-in Cloudflare account before creating anything.

```powershell
cd cloud
npx wrangler@4 login
npx wrangler@4 whoami
npx wrangler@4 d1 create leadpromax-office
Copy-Item wrangler.jsonc.example wrangler.jsonc
notepad wrangler.jsonc
```

If a dedicated **leadpromax-office** database already exists, use its ID; do not create a duplicate. Edit `database_id` to the actual new D1 UUID. Edit `PUBLIC_ORIGIN` to the exact Workers subdomain URL assigned to your account, in the format `https://leadpromax-office.<account-subdomain>.workers.dev` (or your custom HTTPS domain). Keep `preview_urls: false` and `observability.enabled` / `logs.enabled` / `traces.enabled` set to `true`. The Worker deliberately fails closed without both independently generated key hashes and the required D1 binding. (`wrangler.toml.example` remains supported as a legacy alternative.)

```powershell
npx wrangler@4 d1 migrations apply leadpromax-office --remote
npx wrangler@4 deploy
```

Check the deployment output for the actual Worker URL. At this stage it should return a 503 "Office relay not configured" response, not a public dashboard. If the actual origin differs, correct `PUBLIC_ORIGIN` and deploy again. Do not change any existing Worker or D1 resource. The configuration file is private and ignored by Git.

## 2. Pair the office PC without sharing raw keys

From the repository root:

```powershell
cd ..
python bridge.py configure
```

Enter the actual Worker origin. Choose `demo` for the first synthetic test. Keep organisation aggregate sharing off. The script generates two independent, random 256-bit keys:

- **CEO access key:** the raw 64-character access key is displayed once. Save it privately in your password manager; use it only to sign into your Office Connect URL. Never send it in chat, commit it, email it, or put it in the Worker configuration.
- **Office bridge key:** saved exclusively in the private local `.data/bridge.json` file. Restrict that file/directory to the Windows user running the office. Never upload the raw machine key.
- The two printed **SHA-256 fingerprints** are the values for the Cloudflare secrets. They are different from the actual access keys.

In the cloud folder, set the two secret values. Paste the printed fingerprint only when Wrangler prompts for each value; do not place it in command-line arguments or scripts.

```powershell
cd cloud
npx wrangler@4 secret put CEO_KEY_SHA256
npx wrangler@4 secret put BRIDGE_KEY_SHA256
cd ..
```

Now open the exact deployed Worker URL. Confirm that unsigned access to `/api/office` returns 401, and that the login page is shown at `/`. Sign in using the CEO **raw access key**, not its fingerprint. All remote API traffic uses HTTPS and the independent worker authorization mechanism; no port forwarding.

## 3. Complete synthetic acceptance

1. Stop every existing `Start-Research*.cmd`/worker process. Keep the local portal running.
2. Open Office Connect remotely. With the PC bridge stopped, queue one synthetic hospital discovery request with a maximum of two records. It should remain Queued; no model runs in the cloud.
3. During 09:00–17:00 IST, run `Start-Connected-Office.cmd`. The bridge uses the same local worker code and the existing authoritative database. Check the remote request becomes Imported. This means saved locally, not fully researched.
4. Open AI Research in the **local** portal. Confirm one remote synthetic campaign and inspect its discovery/research job states. Refresh the remote dashboard after about two minutes. Check its as-of timestamp and the synthetic figures. Ensure the local CEO Command Centre shows bridge status, remote imports, and daily backup verification.
5. Stop the connected worker with Ctrl+C, then refresh Office Connect. If the final publication succeeds, it reports Stopped; otherwise the snapshot becomes stale after six minutes. Restart the connected worker. No duplicate local campaign should be created for the same request ID.
6. After demo acceptance, switch mode in `.data/bridge.json` to `local-ai` and restart, if the installed `qwen3:4b` model is available and you want actual locally generated analysis on fictional sources. `live` processes the existing locally approved Wikidata workflow, but intentionally does not claim cloud synthetic requests. Keep actual-organisation aggregate sharing off until separately approved by the CEO. If you later explicitly opt in, `share_organisation: true` shares only aggregate numbers, including commercial totals; restart to apply it.

Do not start both the legacy worker and connected worker. They share an OS lock. Synthetic work and backups use no paid AI service. The relay limits the active remote queue to five, holds a single latest snapshot, displays the last 50 requests with active ones first, and stops accepting requests at 5,000 total stored IDs. Never delete request IDs merely to retry; they are deduplication history. Use the **Prune old cancelled** button (`POST /api/archive-requests`) to safely remove unclaimed `CANCELLED` rows older than 30 days while preserving all `IMPORTED` deduplication IDs.

## 4. Windows office-hours automation

After the manual acceptance, run this in an ordinary PowerShell window as the same Windows user who owns the repository:

```powershell
.\Install-Office-Schedule.ps1
Start-ScheduledTask -TaskName "LEAD PRO MAX Office Connect"
```

If PowerShell blocks script execution, inspect the script and use the organization's authorized execution policy; do not disable security globally. The task runs at user logon or 9 AM Windows local time, ignores extra instances, and has no admin requirement by design. The Python bridge enforces IST 09:00–17:00 regardless of Windows time zone. It pauses outside these hours, does not wake an off computer, and cannot run before the user logs in. An already-started operation may finish after 17:00. This task launches the connected worker, not the local employee web server; the latter uses `Start.cmd`.

To pause automation:

```powershell
Stop-ScheduledTask -TaskName "LEAD PRO MAX Office Connect"
Disable-ScheduledTask -TaskName "LEAD PRO MAX Office Connect"
```

Re-enable only after confirming the office is ready. Check Worker status and backup results in the local CEO Command Centre.

## 5. Backups, restore and reconciliation

The bridge creates one verified local snapshot each active IST day, keeps its last seven generated SQLite backups in `.data/backups` and reports failures; it retries after 15 minutes. These copies are consistent even while the local database is open. The separate manual command is `python backup.py create`. Use an existing private encrypted/NTFS backup drive for a second copy (explicitly specify a directory and retention):

```powershell
python backup.py create --directory "E:\MOMO-LPM-Backups" --keep 14
```

Replace the example path with your actual encrypted backup location. Backups are **not encrypted by this application** and include private office data and hashed credentials. Protect the folder/drive using OS permissions and encryption; keep an offline/off-device copy. The app's verification checks SQLite integrity and foreign-key constraints on the copy, not business accuracy or geographic disaster recovery. The no-overwrite publication requires filesystem hard-link support (e.g. NTFS). It fails closed if unavailable.

For recovery, stop and disable the scheduled bridge, stop the office server and all workers. Never overwrite the current database automatically. Stage a verified copy under a new filename:

```powershell
python backup.py stage-restore ".data\backups\ACTUAL-BACKUP.sqlite" ".data\restored.sqlite"
```

Restore staging revokes old local browser sessions and marks old worker telemetry stopped. Verify the staged copy with the CEO, retain the original DB and any SQLite journal files privately, then switch databases only while every process is stopped. Before re-enabling Office Connect, compare the cloud request history against local `bridge_import` receipts/campaigns; a backup predating an acknowledged import may lack that campaign. Similarly, older backups may not include newer opt-outs, permissions, or commercial decisions. Reconcile from verified records; never send outreach based on restored data. This version does not automate destructive replacement or cross-database reconciliation.

## 6. Security, scope and cost

- The remote endpoint has a separate high-entropy key for one CEO session at a time, an eight-hour expiration, Secure/HttpOnly/SameSite cookie, CSRF check, strict origin matching, distinct machine bearer key, payload allowlists and non-cacheable responses. Key possession grants access; it does **not** prove personal identity or provide MFA. This is a single-office, internal pilot, not hardened public SaaS authentication.
- **Phase 10 observability & rate limiting:** use `cloud/wrangler.jsonc.example` (or updated `wrangler.toml.example`) with `observability.enabled`, `logs.enabled`, and `traces.enabled` set to `true` and structured JSON error logs (no keys/tokens logged). Configure a free-tier Cloudflare WAF rate-limiting rule on `/api/login` and `/api/bridge/*` (e.g., 10–30 req/min/IP) to protect D1 quotas from flooding. Optional custom HTTPS domains (e.g., `https://office.momoittechnologies.com`) are now accepted by both `worker.mjs` and `bridge.py`.
- Rotate compromised keys by disabling the bridge, moving its previous config to a private location, running configure again and updating both secrets with the new fingerprints. This revokes the previous CEO session and machine key. Clear cached aggregate snapshots using the CEO portal once the bridge is off, and delete obsolete local key copies securely. Clearing the latest D1 row does not erase provider backup/history copies immediately.
- Never expose `office.py` (including via an unrestricted tunnel) or Ollama to the internet. Full remote employee access, multi-tenant data isolation, production server/authentication, MFA, audit retention and an always-on authoritative datastore still need separate design and review. The remote CEO control portal can remain online while the PC is off, but its figures are explicitly snapshots, not live office data. No actual lead/contact/evidence/email-body records leave the PC via the relay.
- Cloudflare is optional proprietary hosted infrastructure, not an open-source service. The local app uses only the Python standard library. Worker/D1 plan limits and service terms are those of the account; check usage to stay within Free. No paid subscriptions are needed by this design, but local energy/storage and any infrastructure changes may cost money. Do not upgrade automatically.

Official deployment documentation: [Worker limits](https://developers.cloudflare.com/workers/platform/limits/), [D1 pricing and quotas](https://developers.cloudflare.com/d1/platform/pricing/), [D1 migrations](https://developers.cloudflare.com/d1/reference/migrations/), [Worker secrets](https://developers.cloudflare.com/workers/configuration/secrets/), [Wrangler configuration](https://developers.cloudflare.com/workers/wrangler/configuration/).

## 7. Engineering checks

From the repository root:

```powershell
.\Verify-All.ps1
# Or individually (use Node 22.13+ / 24 LTS for cloud/test_worker.mjs):
python -m unittest discover -v
node --test cloud/test_relay_compat.mjs
node --test cloud/test_worker.mjs
node --check cloud/worker.mjs
node --check cloud/ui.mjs
node --check app.js
node --check ui/format.js
node --check ui/charts.js
```

The Node test uses the built-in SQLite module (Node 22.13+ recommended; Node 24 was used during development) to execute the actual D1 SQL and Worker request handler in a local test environment. Python tests verify atomic import, repeat lease acknowledgement, office hours, workspace/source filtering, aggregate-only export, local fallback, backup integrity, restore staging and process locking. No production Worker, actual D1 deployment, Windows Task Scheduler operation or live Ollama inference is verified by these offline tests. Use the acceptance checks above before enabling real records.
