"""Safely remove all sample/demo/synthetic records from a LEAD PRO MAX SQLite database.

Default mode is --dry-run (read-only preview). Pass --apply to create a verified backup
inside <db_dir>/backups/ and delete only fictional/synthetic rows while preserving all
member accounts, policies, company profile, and real organisation records.
"""
import argparse
import datetime as dt
import pathlib
import re
import sqlite3
import sys

SYNTHETIC_SOURCES = ('Synthetic', 'Synthetic campaign')
ROOT = pathlib.Path(__file__).resolve().parent


def _extract_delete_triggers(schema_sql):
    """Return list of (name, CREATE TRIGGER statement) for *_immutable_d triggers."""
    out = []
    for m in re.finditer(
        r"(CREATE TRIGGER IF NOT EXISTS\s+(\w+_immutable_d)\b.*?END;)",
        schema_sql,
        re.S | re.I,
    ):
        out.append((m.group(2), m.group(1)))
    return out


def _in_clause(col, values):
    return f"{col} IN ({','.join('?' for _ in values)})"


def collect_counts(db):
    """Count all sample/demo rows that would be deleted and real rows that stay."""
    leads = db.execute(
        f"SELECT workspace, id, name, source FROM lead WHERE {_in_clause('source', SYNTHETIC_SOURCES)} ORDER BY workspace, name",
        SYNTHETIC_SOURCES,
    ).fetchall()
    campaigns = db.execute(
        "SELECT workspace, id, title FROM campaign WHERE source='DEMO' ORDER BY workspace, title"
    ).fetchall()
    real_leads = db.execute(
        f"SELECT COUNT(*) FROM lead WHERE NOT {_in_clause('source', SYNTHETIC_SOURCES)}",
        SYNTHETIC_SOURCES,
    ).fetchone()[0]
    real_campaigns = db.execute("SELECT COUNT(*) FROM campaign WHERE source!='DEMO'").fetchone()[0]
    members = db.execute("SELECT COUNT(*) FROM member").fetchone()[0]
    demo_hb = db.execute(
        "SELECT COUNT(*) FROM worker_heartbeat WHERE mode IN ('demo','local-ai')"
    ).fetchone()[0]
    return {
        'synthetic_leads': [dict(r) for r in leads],
        'demo_campaigns': [dict(r) for r in campaigns],
        'demo_heartbeats': demo_hb,
        'preserved_real_leads': real_leads,
        'preserved_real_campaigns': real_campaigns,
        'preserved_members': members,
    }


def backup_db(db_path):
    """Create and integrity-check a point-in-time SQLite backup."""
    bdir = db_path.parent / 'backups'
    bdir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime('%Y%m%d-%H%M%S')
    dest = bdir / f'pre-clean-demo-{stamp}.sqlite'
    src = sqlite3.connect(str(db_path), timeout=10.0)
    dst = sqlite3.connect(str(dest))
    try:
        src.backup(dst)
        chk = dst.execute('PRAGMA integrity_check').fetchone()[0]
        if chk != 'ok':
            raise RuntimeError(f'Backup integrity check failed: {chk}')
    finally:
        dst.close()
        src.close()
    return dest


def purge_demo_data(db_path, schema_path=None):
    """Atomically purge all synthetic/DEMO records and restore all immutability triggers."""
    schema_sql = (schema_path or (ROOT / 'schema.sql')).read_text(encoding='utf-8')
    del_triggers = _extract_delete_triggers(schema_sql)
    if len(del_triggers) < 7:
        raise RuntimeError(f'Expected at least 7 immutable delete triggers in schema.sql, found {len(del_triggers)}')

    backup_file = backup_db(db_path)
    db = sqlite3.connect(str(db_path), timeout=15.0)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA busy_timeout=15000')
        before = collect_counts(db)

        lead_keys = [(r['workspace'], r['id']) for r in before['synthetic_leads']]
        camp_keys = [(r['workspace'], r['id']) for r in before['demo_campaigns']]

        db.execute('BEGIN IMMEDIATE')
        try:
            # Temporarily drop immutable DELETE triggers so synthetic ledger rows can be purged.
            for trig_name, _ in del_triggers:
                db.execute(f'DROP TRIGGER IF EXISTS {trig_name}')

            deleted = {}

            def bump(table, n):
                if n:
                    deleted[table] = deleted.get(table, 0) + n

            for ws, lid in lead_keys:
                # Deepest children first (sales, email, tasks, qualification, research, activity).
                deal_ids = [
                    r[0]
                    for r in db.execute(
                        'SELECT id FROM sales_handover WHERE workspace=? AND lead_id=?',
                        (ws, lid),
                    ).fetchall()
                ]
                for did in deal_ids:
                    bump('sales_close_request', db.execute('DELETE FROM sales_close_request WHERE workspace=? AND deal_id=?', (ws, did)).rowcount)
                    bump('sales_proposal', db.execute('DELETE FROM sales_proposal WHERE workspace=? AND deal_id=?', (ws, did)).rowcount)
                    bump('sales_meeting', db.execute('DELETE FROM sales_meeting WHERE workspace=? AND deal_id=?', (ws, did)).rowcount)
                    bump('sales_requirement', db.execute('DELETE FROM sales_requirement WHERE workspace=? AND deal_id=?', (ws, did)).rowcount)
                    bump('deal_event', db.execute('DELETE FROM deal_event WHERE workspace=? AND deal_id=?', (ws, did)).rowcount)
                    bump('opportunity_cycle', db.execute('DELETE FROM opportunity_cycle WHERE workspace=? AND prior_deal_id=?', (ws, did)).rowcount)
                    bump('sales_deal', db.execute('DELETE FROM sales_deal WHERE workspace=? AND id=?', (ws, did)).rowcount)

                draft_ids = [
                    r[0]
                    for r in db.execute(
                        'SELECT id FROM email_draft WHERE workspace=? AND lead_id=?',
                        (ws, lid),
                    ).fetchall()
                ]
                for eid in draft_ids:
                    bump('email_reply', db.execute('DELETE FROM email_reply WHERE workspace=? AND draft_id=?', (ws, eid)).rowcount)
                    bump('email_event', db.execute('DELETE FROM email_event WHERE workspace=? AND draft_id=?', (ws, eid)).rowcount)
                    bump('ai_feedback', db.execute("DELETE FROM ai_feedback WHERE workspace=? AND target_kind='EMAIL_DRAFT' AND target_id=?", (ws, eid)).rowcount)
                bump('email_draft', db.execute('DELETE FROM email_draft WHERE workspace=? AND lead_id=?', (ws, lid)).rowcount)

                int_ids = [
                    r[0]
                    for r in db.execute(
                        'SELECT id FROM interaction WHERE workspace=? AND lead_id=?',
                        (ws, lid),
                    ).fetchall()
                ]
                for iid in int_ids:
                    bump('email_reply', db.execute('DELETE FROM email_reply WHERE workspace=? AND interaction_id=?', (ws, iid)).rowcount)
                bump('interaction', db.execute('DELETE FROM interaction WHERE workspace=? AND lead_id=?', (ws, lid)).rowcount)

                task_ids = [
                    r[0]
                    for r in db.execute(
                        'SELECT id FROM work_task WHERE workspace=? AND lead_id=?',
                        (ws, lid),
                    ).fetchall()
                ]
                for tid in task_ids:
                    bump('task_event', db.execute('DELETE FROM task_event WHERE workspace=? AND task_id=?', (ws, tid)).rowcount)
                bump('work_task', db.execute('DELETE FROM work_task WHERE workspace=? AND lead_id=?', (ws, lid)).rowcount)

                bump('opportunity_cycle', db.execute('DELETE FROM opportunity_cycle WHERE workspace=? AND lead_id=?', (ws, lid)).rowcount)
                bump('sales_handover', db.execute('DELETE FROM sales_handover WHERE workspace=? AND lead_id=?', (ws, lid)).rowcount)
                bump('qualification_review', db.execute('DELETE FROM qualification_review WHERE workspace=? AND lead_id=?', (ws, lid)).rowcount)
                bump('lead_evidence', db.execute('DELETE FROM lead_evidence WHERE workspace=? AND lead_id=?', (ws, lid)).rowcount)
                bump('ai_feedback', db.execute("DELETE FROM ai_feedback WHERE workspace=? AND target_kind='RESEARCH' AND target_id=?", (ws, lid)).rowcount)
                bump('research_input', db.execute('DELETE FROM research_input WHERE workspace=? AND lead_id=?', (ws, lid)).rowcount)
                bump('assignment', db.execute('DELETE FROM assignment WHERE workspace=? AND lead_id=?', (ws, lid)).rowcount)
                bump('job', db.execute('DELETE FROM job WHERE workspace=? AND lead=?', (ws, lid)).rowcount)
                bump('activity', db.execute('DELETE FROM activity WHERE workspace=? AND lead_id=?', (ws, lid)).rowcount)
                bump('lead', db.execute('DELETE FROM lead WHERE workspace=? AND id=?', (ws, lid)).rowcount)

            for ws, cid in camp_keys:
                bump('research_input', db.execute('DELETE FROM research_input WHERE workspace=? AND campaign_id=?', (ws, cid)).rowcount)
                bump('bridge_import', db.execute('DELETE FROM bridge_import WHERE workspace=? AND campaign_id=?', (ws, cid)).rowcount)
                bump('campaign', db.execute('DELETE FROM campaign WHERE workspace=? AND id=?', (ws, cid)).rowcount)

            bump('worker_heartbeat', db.execute("DELETE FROM worker_heartbeat WHERE mode IN ('demo','local-ai')").rowcount)

            # Restore every immutable DELETE trigger before commit.
            for _, trig_sql in del_triggers:
                db.execute(trig_sql)

            # Verify FK integrity and trigger presence under the transaction.
            fk_issues = db.execute('PRAGMA foreign_key_check').fetchall()
            if fk_issues:
                raise RuntimeError(f'Foreign key check failed after purge: {fk_issues[:5]}')

            restored = {
                r[0]
                for r in db.execute(
                    "SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE '%_immutable_d'"
                ).fetchall()
            }
            expected = {name for name, _ in del_triggers}
            if not expected.issubset(restored):
                raise RuntimeError(f'Missing restored triggers: {expected - restored}')

            db.commit()
        except BaseException:
            if db.in_transaction:
                db.rollback()
            raise

        db.execute('VACUUM')
        integrity = db.execute('PRAGMA integrity_check').fetchone()[0]
        if integrity != 'ok':
            raise RuntimeError(f'Integrity check failed after VACUUM: {integrity}')

        after = collect_counts(db)
        return {
            'backup': str(backup_file),
            'deleted': deleted,
            'before': before,
            'after': after,
            'triggers_restored': len(expected),
            'integrity': integrity,
        }
    finally:
        db.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description='Remove sample/demo data from LEAD PRO MAX SQLite DB.')
    ap.add_argument('--db', default=str(ROOT / '.data' / 'demo.sqlite'), help='Path to SQLite database')
    ap.add_argument('--apply', action='store_true', help='Actually purge (creates verified backup first)')
    args = ap.parse_args(argv)

    db_path = pathlib.Path(args.db)
    if not db_path.exists():
        print(f'Database not found: {db_path}', file=sys.stderr)
        return 1

    if not args.apply:
        db = sqlite3.connect(str(db_path), timeout=10.0)
        db.row_factory = sqlite3.Row
        try:
            c = collect_counts(db)
        finally:
            db.close()
        print('=== DRY RUN (no changes made) ===')
        print(f"Sample/synthetic leads to remove: {len(c['synthetic_leads'])}")
        for r in c['synthetic_leads']:
            print(f"  - [{r['source']}] {r['name']} ({r['id']})")
        print(f"Demo campaigns to remove:         {len(c['demo_campaigns'])}")
        for r in c['demo_campaigns']:
            print(f"  - {r['title']} ({r['id']})")
        print(f"Demo worker heartbeats to remove: {c['demo_heartbeats']}")
        print(f"Preserved real leads:             {c['preserved_real_leads']}")
        print(f"Preserved real campaigns:         {c['preserved_real_campaigns']}")
        print(f"Preserved team members:           {c['preserved_members']}")
        print('\nRe-run with --apply (after stopping Portal/Worker) to create a backup and purge.')
        return 0

    res = purge_demo_data(db_path)
    print('=== PURGE COMPLETE ===')
    print(f"Verified backup:   {res['backup']}")
    print(f"Triggers restored: {res['triggers_restored']}")
    print(f"Integrity check:   {res['integrity']}")
    print('Deleted rows:')
    if not res['deleted']:
        print('  (none — database was already clean)')
    else:
        for t, n in sorted(res['deleted'].items()):
            print(f'  {t:22s}: {n}')
    print(f"Remaining sample leads:   {len(res['after']['synthetic_leads'])}")
    print(f"Remaining demo campaigns: {len(res['after']['demo_campaigns'])}")
    print(f"Preserved real leads:     {res['after']['preserved_real_leads']}")
    print(f"Preserved team members:   {res['after']['preserved_members']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
