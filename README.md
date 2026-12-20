# LEAD PRO MAX · MOMO IT TECHNOLOGIES

Phase 2 local development sandbox. Fictional records only. No paid service or package installation needed.

## Start on Windows

Extract the entire archive. With Python 3.11+ on PATH, run Start.cmd or `python office.py`. On first launch, create the CEO password in the terminal (minimum 12 characters), then visit http://127.0.0.1:8765 and sign in as `ceo`. Ctrl+C stops the server. The local SQLite database persists in .data/demo.sqlite (excluded from Git). Existing Phase 1 demo files are upgraded by adding tables.

## Explore

- CEO: overview, card pipeline, workforce, activity history.
- Create an executive from Workforce, then assign a research card with due date and reason.
- Sign in as the executive to view only assigned leads and record research notes.
- HR manages workforce without lead access. Marketing heads and supervisors assign leads. Sales role sees handover cards only.
- Deactivation revokes sessions and unassigns cards.
- Research and human review are available; sales handover remains locked pending evidence and qualification implementation.

Run `python -m unittest -v` from this folder.

## Boundaries

Localhost development only. Do not expose this server to the public Internet or add real personal/customer data. Authentication and role checks are a development implementation, not production assurance. No live research worker, contact permission approval, email sending, voice, or Cloudflare integration is enabled. The synthetic sample data are not real leads.
