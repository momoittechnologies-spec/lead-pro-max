"""Local sandbox identity and role policy. No network-facing deployment."""
import hashlib, hmac, os, secrets, subprocess, threading, time, re, uuid
from datetime import date, datetime, timedelta, timezone

ROLES = {'CEO','HR','HEAD','SUPERVISOR','EXECUTIVE','SALES'}
MANAGERS = {'CEO','HEAD','SUPERVISOR'}
DEFAULT_IDLE_TIMEOUT = 7200

class LoginLimiter:
    """Thread-safe bounded per-username exponential backoff (in-memory)."""
    def __init__(self, max_entries=512, max_delay=60):
        self._lock=threading.Lock(); self._state={}; self._max=max_entries; self._max_delay=max_delay
    def _key(self, username):
        return (username.strip().lower()[:64] if isinstance(username,str) else '')
    def wait_seconds(self, username, now=None):
        now=time.monotonic() if now is None else now
        k=self._key(username)
        with self._lock:
            item=self._state.get(k)
            if not item: return 0.0
            return max(0.0, item[1]-now)
    def fail(self, username, now=None):
        now=time.monotonic() if now is None else now
        k=self._key(username)
        with self._lock:
            if k not in self._state and len(self._state)>=self._max:
                oldest=min(self._state,key=lambda x:self._state[x][1])
                self._state.pop(oldest,None)
            fails=self._state.get(k,(0,0.0))[0]+1
            delay=min(self._max_delay, 2**(min(fails,6)-1))
            self._state[k]=(fails, now+delay)
            return delay
    def succeed(self, username):
        k=self._key(username)
        with self._lock: self._state.pop(k,None)

def restrict_private_path(path, is_dir=False):
    """Best-effort OS ACL restriction (NTFS icacls on Windows, chmod on POSIX)."""
    try:
        p=str(path)
        if os.name=='nt':
            user=os.environ.get('USERNAME','')
            domain=os.environ.get('USERDOMAIN','')
            principal=f'{domain}\\{user}' if domain and user else user
            if not principal: return False
            grant=f'{principal}:(OI)(CI)F' if is_dir else f'{principal}:F'
            sys_grant='SYSTEM:(OI)(CI)F' if is_dir else 'SYSTEM:F'
            res=subprocess.run(['icacls',p,'/inheritance:r','/grant:r',grant,sys_grant],
                capture_output=True,text=True,timeout=10,shell=False)
            return res.returncode==0
        os.chmod(p, 0o700 if is_dir else 0o600)
        return True
    except (OSError, subprocess.SubprocessError):
        return False

def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600_000).hex()

def _has_col(db, table, col):
    return any(r[1]==col for r in db.execute(f'PRAGMA table_info({table})'))

def workspace_policy(db, workspace):
    row=db.execute('SELECT require_two_person,idle_timeout,updated FROM workspace_policy WHERE workspace=?',(workspace,)).fetchone()
    if not row:
        return {'require_two_person':False,'idle_timeout':DEFAULT_IDLE_TIMEOUT,'updated':None}
    return {'require_two_person':bool(row['require_two_person']),'idle_timeout':row['idle_timeout'],'updated':row['updated']}

def save_workspace_policy(db, user, require_two_person, idle_timeout=DEFAULT_IDLE_TIMEOUT):
    if user['role']!='CEO': raise PermissionError()
    if type(require_two_person) is not bool or type(idle_timeout) is not int or not 300<=idle_timeout<=28800:
        raise ValueError('Use a valid two-person toggle and idle timeout (300–28800 seconds).')
    now=int(time.time())
    with db:
        db.execute('INSERT INTO workspace_policy VALUES(?,?,?,?) ON CONFLICT(workspace) DO UPDATE SET require_two_person=excluded.require_two_person,idle_timeout=excluded.idle_timeout,updated=excluded.updated',
            (user['workspace'],int(require_two_person),idle_timeout,now))
        audit(db,user,'POLICY_UPDATED',f'Two-person review={"ON" if require_two_person else "OFF"} · idle {idle_timeout}s')

def add_member(db, workspace, username, name, role, password, must_change=False):
    username = username.strip().lower()
    name = name.strip()
    if not re.fullmatch(r'[a-z0-9._-]{3,40}', username) or not name or len(name)>90 or role not in ROLES or not 12 <= len(password) <= 128:
        raise ValueError('Use a valid username, name, role and password of 12–128 characters.')
    salt = secrets.token_hex(16)
    ident = uuid.uuid4().hex
    if _has_col(db,'member','must_change_password'):
        db.execute('INSERT INTO member(workspace,id,username,name,role,salt,password_hash,must_change_password) VALUES(?,?,?,?,?,?,?,?)',
                   (workspace,ident,username,name,role,salt,password_hash(password,salt),int(bool(must_change))))
    else:
        db.execute('INSERT INTO member(workspace,id,username,name,role,salt,password_hash) VALUES(?,?,?,?,?,?,?)',
                   (workspace,ident,username,name,role,salt,password_hash(password,salt)))
    return ident

def login(db, username, password):
    if not isinstance(username,str) or not isinstance(password,str) or len(password)>128:
        return None
    row = db.execute('SELECT * FROM member WHERE username=? AND active=1',(username.strip().lower(),)).fetchone()
    computed = password_hash(password,row['salt'] if row else '00'*16)
    if not row or not hmac.compare_digest(computed,row['password_hash']):
        if row:
            with db:
                db.execute('INSERT INTO activity(workspace,lead_id,actor,event,detail,created) VALUES(?,NULL,?,?,?,?)',
                    (row['workspace'],row['id'],'LOGIN_FAILED','Incorrect password attempt',int(time.time())))
        return None
    now=int(time.time())
    token=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(24)
    with db:
        db.execute('DELETE FROM session WHERE expires<=?',(now,))
        if _has_col(db,'session','last_seen'):
            db.execute('INSERT INTO session(token_hash,workspace,member_id,csrf,expires,last_seen) VALUES(?,?,?,?,?,?)',
                (digest(token),row['workspace'],row['id'],csrf,now+28800,now))
        else:
            db.execute('INSERT INTO session VALUES(?,?,?,?,?)',(digest(token),row['workspace'],row['id'],csrf,now+28800))
        db.execute('INSERT INTO activity(workspace,lead_id,actor,event,detail,created) VALUES(?,NULL,?,?,?,?)',
            (row['workspace'],row['id'],'LOGIN_SUCCESS',row['name']+' signed in',now))
    return token

def digest(token): return hashlib.sha256(token.encode()).hexdigest()

def authenticate(db, token, touch=True):
    if not token or len(token)>100: return None
    now=int(time.time())
    th=digest(token)
    has_seen=_has_col(db,'session','last_seen')
    has_mcp=_has_col(db,'member','must_change_password')
    extra_s=',s.last_seen' if has_seen else ',NULL AS last_seen'
    extra_m=',m.must_change_password' if has_mcp else ',0 AS must_change_password'
    row=db.execute(f'''SELECT m.workspace,m.id,m.name,m.role,m.username,s.csrf{extra_s}{extra_m}
        FROM session s JOIN member m ON m.workspace=s.workspace AND m.id=s.member_id
        WHERE s.token_hash=? AND s.expires>? AND m.active=1''',(th,now)).fetchone()
    if not row: return None
    if has_seen and row['last_seen'] is not None:
        idle=workspace_policy(db,row['workspace'])['idle_timeout']
        if now-row['last_seen']>idle:
            with db: db.execute('DELETE FROM session WHERE token_hash=?',(th,))
            return None
        if touch and now-row['last_seen']>=60:
            with db: db.execute('UPDATE session SET last_seen=? WHERE token_hash=?',(now,th))
    return row

def change_password(db, user, current_token, old_password, new_password):
    if not isinstance(old_password,str) or not isinstance(new_password,str) or not 12<=len(new_password)<=128:
        raise ValueError('New password must be 12–128 characters.')
    if old_password==new_password:
        raise ValueError('Choose a different new password.')
    row=db.execute('SELECT salt,password_hash FROM member WHERE workspace=? AND id=? AND active=1',(user['workspace'],user['id'])).fetchone()
    if not row or not hmac.compare_digest(password_hash(old_password,row['salt']),row['password_hash']):
        raise PermissionError()
    salt=secrets.token_hex(16)
    with db:
        if _has_col(db,'member','must_change_password'):
            db.execute('UPDATE member SET salt=?,password_hash=?,must_change_password=0 WHERE workspace=? AND id=?',
                (salt,password_hash(new_password,salt),user['workspace'],user['id']))
        else:
            db.execute('UPDATE member SET salt=?,password_hash=? WHERE workspace=? AND id=?',
                (salt,password_hash(new_password,salt),user['workspace'],user['id']))
        db.execute('DELETE FROM session WHERE workspace=? AND member_id=? AND token_hash!=?',
            (user['workspace'],user['id'],digest(current_token)))
        audit(db,user,'PASSWORD_CHANGED','Member updated password and revoked other sessions')

def reset_password(db, user, member_id, new_password):
    if user['role']!='CEO': raise PermissionError()
    if not isinstance(new_password,str) or not 12<=len(new_password)<=128:
        raise ValueError('Password must be 12–128 characters.')
    target=db.execute('SELECT id,name,role FROM member WHERE workspace=? AND id=?',(user['workspace'],member_id)).fetchone()
    if not target or target['role']=='CEO': raise PermissionError()
    salt=secrets.token_hex(16)
    with db:
        if _has_col(db,'member','must_change_password'):
            db.execute('UPDATE member SET salt=?,password_hash=?,must_change_password=1 WHERE workspace=? AND id=?',
                (salt,password_hash(new_password,salt),user['workspace'],member_id))
        else:
            db.execute('UPDATE member SET salt=?,password_hash=? WHERE workspace=? AND id=?',
                (salt,password_hash(new_password,salt),user['workspace'],member_id))
        db.execute('DELETE FROM session WHERE workspace=? AND member_id=?',(user['workspace'],member_id))
        audit(db,user,'PASSWORD_RESET',f"{target['name']} ({target['role']}) · sessions revoked")

def revoke_sessions(db, user, current_token, member_id=None):
    with db:
        if member_id and member_id!=user['id']:
            if user['role']!='CEO': raise PermissionError()
            target=db.execute('SELECT name,role FROM member WHERE workspace=? AND id=?',(user['workspace'],member_id)).fetchone()
            if not target: raise ValueError('Member not found.')
            n=db.execute('DELETE FROM session WHERE workspace=? AND member_id=?',(user['workspace'],member_id)).rowcount
            audit(db,user,'SESSIONS_REVOKED',f"{target['name']} ({target['role']}) · {n} ended")
            return n
        n=db.execute('DELETE FROM session WHERE workspace=? AND member_id=? AND token_hash!=?',
            (user['workspace'],user['id'],digest(current_token))).rowcount
        audit(db,user,'SESSIONS_REVOKED',f'Ended {n} other session(s)')
        return n

def audit(db,user,event,detail,lead=None):
    db.execute('INSERT INTO activity(workspace,lead_id,actor,event,detail,created) VALUES(?,?,?,?,?,?)',
        (user['workspace'],lead,user['id'],event,detail,int(time.time())))

_LEGAL_SUFFIX_RE = re.compile(
    r'\b(?:private\s+limited|pvt\s+ltd|private|pvt|limited|ltd|llp|inc|incorporated|corp|corporation|co|company|and)\b',
    re.I,
)

def normalize_org_name(name):
    if not isinstance(name,str): return ''
    cleaned=re.sub(r'[^a-z0-9\s]+',' ',name.casefold())
    cleaned=_LEGAL_SUFFIX_RE.sub(' ',cleaned)
    return re.sub(r'\s+','',cleaned)

def blocked_matches(db, workspace, name):
    """Advisory normalized-name check against DO_NOT_CONTACT leads (no auto-blocking)."""
    key=normalize_org_name(name)
    if len(key)<4: return []
    return [r['name'] for r in db.execute("SELECT name FROM lead WHERE workspace=? AND permission='BLOCKED'",(workspace,))
            if normalize_org_name(r['name'])==key]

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
    has_mcp=_has_col(db,'member','must_change_password')
    extra=',must_change_password' if has_mcp else ',0 AS must_change_password'
    now=int(time.time())
    rows=[dict(r) for r in db.execute(f'SELECT id,username,name,role,active{extra} FROM member WHERE workspace=? ORDER BY name',(user['workspace'],))]
    counts=dict(db.execute('SELECT member_id,count(*) FROM session WHERE workspace=? AND expires>? GROUP BY member_id',(user['workspace'],now)).fetchall())
    for r in rows: r['active_sessions']=counts.get(r['id'],0)
    return rows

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
        target=db.execute('SELECT name,role FROM member WHERE workspace=? AND id=?',(user['workspace'],member)).fetchone()
        if not target or target['role']=='CEO' or (user['role']=='HR' and target['role']=='HR'): raise PermissionError()
        db.execute('UPDATE member SET active=? WHERE workspace=? AND id=?',(int(active),user['workspace'],member))
        if not active:
            db.execute('DELETE FROM session WHERE workspace=? AND member_id=?',(user['workspace'],member))
            db.execute('DELETE FROM assignment WHERE workspace=? AND member_id=?',(user['workspace'],member))
            pending=db.execute("SELECT h.id,h.lead_id FROM sales_handover h WHERE h.workspace=? AND h.sales_id=? AND h.status IN ('PENDING','ACCEPTED') AND NOT EXISTS(SELECT 1 FROM sales_deal d WHERE d.workspace=h.workspace AND d.id=h.id AND d.stage IN ('WON','LOST'))",(user['workspace'],member)).fetchall()
            for h in pending:
                db.execute("UPDATE sales_handover SET status='RETURNED',updated_at=?,resolution='Sales closer deactivated' WHERE workspace=? AND id=?",(int(time.time()),user['workspace'],h['id']))
                db.execute("UPDATE lead SET stage='REVIEW',permission=CASE WHEN permission='BLOCKED' THEN 'BLOCKED' ELSE 'UNKNOWN' END WHERE workspace=? AND id=?",(user['workspace'],h['lead_id']))
                audit(db,user,'HANDOVER_RETURNED','Sales closer deactivated',h['lead_id'])
        audit(db,user,'MEMBER_ENABLED' if active else 'MEMBER_DISABLED',f"{target['name']} ({target['role']})")
