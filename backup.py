"""Verified local SQLite backup and non-destructive restore staging."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import time

ROOT=Path(__file__).resolve().parent
DATABASE=ROOT/'.data'/'demo.sqlite'
DEFAULT_DIR=ROOT/'.data'/'backups'
NAME_RE=re.compile(r'lpm-\d{8}T\d{12}Z\.sqlite\Z')

def readonly(path):
    p=Path(path).resolve(strict=True)
    if not p.is_file():
        raise ValueError('Missing database file')
    return sqlite3.connect(p.as_uri()+'?mode=ro',uri=True,timeout=15)

def verify(db):
    if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)] or db.execute('PRAGMA foreign_key_check').fetchone():
        raise ValueError('SQLite integrity or foreign-key check failed')
    required={'workspace','lead','member','job','session','sales_deal'}
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not required<=tables or not db.execute("SELECT 1 FROM workspace WHERE id='demo'").fetchone():
        raise ValueError('Not a LEAD PRO MAX office database')

def copy_db(source,destination,*,restore=False):
    source=Path(source).resolve(strict=True)
    destination=Path(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    if destination.exists() or destination.resolve()==source:
        raise FileExistsError('Refusing to overwrite an existing database')
    fd,temp=tempfile.mkstemp(prefix='.lpm-copy-',suffix='.sqlite',dir=destination.parent)
    os.close(fd)
    try:
        with closing(readonly(source)) as src, closing(sqlite3.connect(temp)) as out:
            deadline=time.monotonic()+120
            def progress(status,remaining,total):
                if time.monotonic()>deadline:
                    raise TimeoutError('Backup deadline exceeded')
            src.backup(out,pages=128,sleep=0.1,progress=progress)
            verify(out)
            if restore:
                # Revoke all old browser sessions. Keep historical records and leases
                # intact; no automatic cloud processing until CEO reconciles receipts.
                out.execute('DELETE FROM session')
                out.execute("UPDATE worker_heartbeat SET state='STOPPED'")
                if out.execute("SELECT 1 FROM sqlite_master WHERE name='bridge_runtime'").fetchone():
                    out.execute("UPDATE bridge_runtime SET state='STOPPED',last_sync=NULL,error=''")
                out.commit()
                verify(out)
        # Open read-write so os.fsync() works on Windows (MSVC _commit rejects 'rb').
        with open(temp,'r+b') as f:
            os.fsync(f.fileno())
        # Exclusive hard link publishes the completed file without replacing an existing one.
        # If the filesystem does not support hard links, fail rather than write a partial copy.
        os.link(temp,destination)
        return destination
    except OSError as exc:
        raise OSError(f'Backup copy failed ({exc.errno}): {exc.strerror or type(exc).__name__}') from exc
    finally:
        Path(temp).unlink(missing_ok=True)

def create(source=DATABASE,directory=DEFAULT_DIR,keep=7):
    if type(keep) is not int or not 1<=keep<=90:
        raise ValueError('Invalid local retention')
    directory=Path(directory)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    verified=copy_db(source,directory/('lpm-'+stamp+'.sqlite'))
    previous=sorted((p for p in directory.iterdir() if NAME_RE.fullmatch(p.name) and p.is_file() and not p.is_symlink()),reverse=True)
    for p in previous[keep:]:
        p.unlink()
    return verified

def stage_restore(source,destination):
    if Path(destination).resolve()==DATABASE.resolve():
        raise ValueError('Restore to a new staging file, never directly to the running office database')
    return copy_db(source,destination,restore=True)

def verify_file(path):
    """Read-only integrity, foreign-key and schema verification of a backup file."""
    with closing(readonly(path)) as db:
        verify(db)
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        return {'ok':True,'tables':len(tables),'leads':db.execute('SELECT count(*) FROM lead').fetchone()[0]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    create_cmd=sub.add_parser('create');create_cmd.add_argument('--directory',type=Path,default=DEFAULT_DIR);create_cmd.add_argument('--keep',type=int,default=7)
    restore_cmd=sub.add_parser('stage-restore');restore_cmd.add_argument('backup',type=Path);restore_cmd.add_argument('destination',type=Path)
    verify_cmd=sub.add_parser('verify');verify_cmd.add_argument('backup',type=Path)
    args=parser.parse_args()
    if args.action=='create':
        print('Verified backup:',create(directory=args.directory,keep=args.keep))
    elif args.action=='verify':
        info=verify_file(args.backup)
        print(f"Verified OK: {info['tables']} tables, {info['leads']} lead records")
    else:
        print('Verified restore staging file:',stage_restore(args.backup,args.destination))
        print('Original database untouched. Stop every office process and reconcile cloud requests before manually switching databases.')
if __name__=='__main__':main()
