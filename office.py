"""Local development only. No cloud or outreach credentials required."""
import json, sqlite3, time, uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript((ROOT / "schema.sql").read_text())
    return db

def seed(db):
    with db:
        db.execute("INSERT OR IGNORE INTO workspace VALUES ('demo','MOMO sandbox')")
        for i, name in enumerate(['Lakeview Clinic','Orchid Retail','Maple Logistics']):
            db.execute("INSERT OR IGNORE INTO lead(workspace,id,name,source) VALUES ('demo',?,?,'Synthetic')",(str(i),name))
            db.execute("INSERT OR IGNORE INTO job(workspace,lead,kind) VALUES ('demo',?,'research')",(str(i),))

def claim(db, workspace, now):
    with db:
        return db.execute("""UPDATE job SET token=?,expires=?,state='RUNNING'
            WHERE rowid=(SELECT rowid FROM job WHERE workspace=? AND
            (state='QUEUED' OR (state='RUNNING' AND expires<=?)) ORDER BY rowid LIMIT 1)
            RETURNING *""",(uuid.uuid4().hex,now+300,workspace,now)).fetchone()

def complete(db, workspace, token, result, now):
    with db:
        return db.execute("""UPDATE job SET state='DONE',token=NULL,expires=NULL,result=?
          WHERE workspace=? AND state='RUNNING' AND token=? AND expires>?""",
          (result,workspace,token,now)).rowcount == 1

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('Host') not in ('127.0.0.1:8765','localhost:8765'):
            return self.send_error(403)
        if self.path == '/status':
            rows = self.server.db.execute("""SELECT l.name,l.permission,l.stage,j.state
              FROM lead l JOIN job j ON j.workspace=l.workspace AND j.lead=l.id
              WHERE l.workspace='demo' AND j.kind='research' ORDER BY l.id""")
            body = json.dumps([dict(r) for r in rows]).encode()
            mime = 'application/json'
        elif self.path in ('/','/logo.png'):
            name,mime = ('index.html','text/html; charset=utf-8') if self.path=='/' else ('logo.png','image/png')
            body = (ROOT/name).read_bytes()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)

if __name__ == '__main__':
    (ROOT/'.data').mkdir(exist_ok=True)
    with HTTPServer(('127.0.0.1',8765),Handler) as server:
        server.db = connect(ROOT/'.data'/'demo.sqlite')
        seed(server.db)
        print('Open http://127.0.0.1:8765  |  Ctrl+C to stop',flush=True)
        server.serve_forever()
