"""Local sandbox identity and role policy. No network-facing deployment."""
import hashlib, hmac, secrets, time, re, uuid
from datetime import date, datetime, timedelta, timezone

ROLES = {'CEO','HR','HEAD','SUPERVISOR','EXECUTIVE','SALES'}
MANAGERS = {'CEO','HEAD','SUPERVISOR'}
def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600_000).hex()

def add_member(db, workspace, username, name, role, password):
    username = username.strip().lower()
    name = name.strip()
    if not re.fullmatch(r'[a-z0-9._-]{3,40}', username) or not name or len(name)>90 or role not in ROLES or not 12 <= len(password) <= 128:
        raise ValueError('Use a valid username, name, role and password of 12–128 characters.')
    salt = secrets.token_hex(16)
    ident = uuid.uuid4().hex
    db.execute('INSERT INTO member(workspace,id,username,name,role,salt,password_hash) VALUES(?,?,?,?,?,?,?)',
               (workspace,ident,username,name,role,salt,password_hash(password,salt)))
    return ident

def login(db, username, password):
    if not isinstance(username,str) or not isinstance(password,str) or len(password)>128:
        return None
    row = db.execute('SELECT * FROM member WHERE username=? AND active=1',(username.strip().lower(),)).fetchone()
    computed = password_hash(password,row['salt'] if row else '00'*16)
    if not row or not hmac.compare_digest(computed,row['password_hash']): return None
    token=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(24)
    with db:
        db.execute('DELETE FROM session WHERE expires<=?',(int(time.time()),))
        db.execute('INSERT INTO session VALUES(?,?,?,?,?)',(digest(token),row['workspace'],row['id'],csrf,int(time.time())+28800))
    return token

def digest(token): return hashlib.sha256(token.encode()).hexdigest()

def authenticate(db, token):
    if not token or len(token)>100: return None
    return db.execute('''SELECT m.workspace,m.id,m.name,m.role,m.username,s.csrf
        FROM session s JOIN member m ON m.workspace=s.workspace AND m.id=s.member_id
        WHERE s.token_hash=? AND s.expires>? AND m.active=1''',(digest(token),int(time.time()))).fetchone()

def audit(db,user,event,detail,lead=None):
    db.execute('INSERT INTO activity(workspace,lead_id,actor,event,detail,created) VALUES(?,?,?,?,?,?)',
        (user['workspace'],lead,user['id'],event,detail,int(time.time())))

def board(db,user):
    if user['role']=='HR': return []
    query='''SELECT l.*,a.member_id,a.due,a.reason,m.name AS assigned_to,j.state AS job_state
      FROM lead l LEFT JOIN assignment a ON a.workspace=l.workspace AND a.lead_id=l.id
      LEFT JOIN member m ON m.workspace=a.workspace AND m.id=a.member_id
      LEFT JOIN job j ON j.workspace=l.workspace AND j.lead=l.id AND j.kind='research'
      WHERE l.workspace=?'''
    args=[user['workspace']]
    if user['role']=='EXECUTIVE': query+=' AND a.member_id=?'; args.append(user['id'])
    if user['role']=='SALES':
        query+=" AND l.stage='HANDOVER' AND l.permission!='BLOCKED' AND EXISTS(SELECT 1 FROM sales_handover h WHERE h.workspace=l.workspace AND h.lead_id=l.id AND h.sales_id=? AND h.status IN ('PENDING','ACCEPTED'))"
        args.append(user['id'])
    return [dict(r) for r in db.execute(query+' ORDER BY l.name',args)]

def team(db,user):
    if user['role'] not in MANAGERS|{'HR'}: return []
    return [dict(r) for r in db.execute('SELECT id,username,name,role,active FROM member WHERE workspace=? ORDER BY name',(user['workspace'],))]

def assign(db,user,lead,member,due,reason):
    if user['role'] not in MANAGERS: raise PermissionError()
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=500: raise ValueError('Enter an assignment reason.')
    if not isinstance(due,str) or date.fromisoformat(due).isoformat()!=due or date.fromisoformat(due)<datetime.now(timezone(timedelta(hours=5,minutes=30))).date(): raise ValueError('Choose today or a future date.')
    with db:
        target=db.execute("SELECT id,name FROM member WHERE workspace=? AND id=? AND active=1 AND role='EXECUTIVE'",(user['workspace'],member)).fetchone()
        prospect=db.execute('SELECT permission,stage FROM lead WHERE workspace=? AND id=?',(user['workspace'],lead)).fetchone()
        if not target or not prospect or (prospect['permission']=='BLOCKED' or prospect['stage']=='HANDOVER'): raise ValueError('Assignment unavailable.')
        db.execute('INSERT INTO assignment VALUES(?,?,?,?,?) ON CONFLICT(workspace,lead_id) DO UPDATE SET member_id=excluded.member_id,due=excluded.due,reason=excluded.reason',(user['workspace'],lead,member,due,reason.strip()))
        audit(db,user,'ASSIGNED',target['name']+' · '+reason.strip(),lead)

def review(db,user,lead,note,stage):
    if user['role'] not in MANAGERS|{'EXECUTIVE'}: raise PermissionError()
    if not isinstance(note,str) or not 1<=len(note.strip())<=1000: raise ValueError('Enter a research note.')
    if stage not in ('RESEARCH','REVIEW'): raise ValueError('Only research and review are currently enabled.')
    with db:
        visible=next((r for r in board(db,user) if r['id']==lead),None)
        if not visible or (visible['permission']=='BLOCKED' or visible['stage']=='HANDOVER'): raise PermissionError()
        db.execute('UPDATE lead SET stage=? WHERE workspace=? AND id=?',(stage,user['workspace'],lead))
        audit(db,user,'RESEARCH_NOTE',note.strip(),lead)

def set_active(db,user,member,active):
    if user['role'] not in {'CEO','HR'}: raise PermissionError()
    with db:
        target=db.execute('SELECT role FROM member WHERE workspace=? AND id=?',(user['workspace'],member)).fetchone()
        if not target or target['role']=='CEO': raise PermissionError()
        db.execute('UPDATE member SET active=? WHERE workspace=? AND id=?',(int(active),user['workspace'],member))
        if not active:
            db.execute('DELETE FROM session WHERE workspace=? AND member_id=?',(user['workspace'],member))
            db.execute('DELETE FROM assignment WHERE workspace=? AND member_id=?',(user['workspace'],member))
            pending=db.execute("SELECT h.id,h.lead_id FROM sales_handover h WHERE h.workspace=? AND h.sales_id=? AND h.status IN ('PENDING','ACCEPTED') AND NOT EXISTS(SELECT 1 FROM sales_deal d WHERE d.workspace=h.workspace AND d.id=h.id AND d.stage IN ('WON','LOST'))",(user['workspace'],member)).fetchall()
            for h in pending:
                db.execute("UPDATE sales_handover SET status='RETURNED',updated_at=?,resolution='Sales closer deactivated' WHERE workspace=? AND id=?",(int(time.time()),user['workspace'],h['id']))
                db.execute("UPDATE lead SET stage='REVIEW',permission=CASE WHEN permission='BLOCKED' THEN 'BLOCKED' ELSE 'UNKNOWN' END WHERE workspace=? AND id=?",(user['workspace'],h['lead_id']))
                audit(db,user,'HANDOVER_RETURNED','Sales closer deactivated',h['lead_id'])
        audit(db,user,'MEMBER_ENABLED' if active else 'MEMBER_DISABLED',member)
