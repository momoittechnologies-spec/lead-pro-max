"""Human-reviewed qualification and internal handover. No outbound delivery.

Evidence is an operator's redacted assertion, not independently verified.
Scores measure rubric completeness, never probability of purchase.
"""
import difflib, json, time, uuid
from urllib.parse import urlsplit
import identity

REVIEWERS={'CEO','HEAD','SUPERVISOR'}
CRITERIA={'FIT':'Service and customer fit','NEED':'Confirmed requirement','ENGAGEMENT':'Requested a next sales step',
          'AUTHORITY':'Decision role confirmed','BUDGET':'Budget confirmed','TIMELINE':'Timeline confirmed'}
EXTRA={'OBSERVED_GAP':'Observed business gap','PERMISSION':'Permission to contact','OPT_OUT':'Do not contact'}
SIGNALS=CRITERIA|EXTRA
DEFAULT_WEIGHTS={'FIT':20,'NEED':30,'ENGAGEMENT':25,'AUTHORITY':10,'BUDGET':10,'TIMELINE':5}
REQUIRED={'FIT','NEED','ENGAGEMENT','PERMISSION'}
DIRECT={'NEED','ENGAGEMENT','AUTHORITY','BUDGET','TIMELINE','PERMISSION'}
ORIGINS={'PUBLIC_WEBSITE','PUBLIC_DIRECTORY','PROSPECT_COMMUNICATION','RESEARCH_NOTE','SYNTHETIC'}
def clean(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value.strip())>limit: raise ValueError('Invalid text')
    return value.strip()

def policy(db,workspace):
    row=db.execute('SELECT * FROM qualification_policy WHERE workspace=?',(workspace,)).fetchone()
    return {'version':row['version'],'weights':json.loads(row['weights']),'threshold':row['threshold']} if row else {'version':1,'weights':DEFAULT_WEIGHTS.copy(),'threshold':75}

def save_policy(db,user,weights,threshold):
    if user['role'] not in {'CEO','HEAD'}: raise PermissionError()
    if not isinstance(weights,dict) or set(weights)!=set(CRITERIA) or any(type(v) is not int or not 0<=v<=100 for v in weights.values()) or sum(weights.values())!=100:
        raise ValueError('Weights must be whole numbers totalling 100')
    if type(threshold) is not int or not 50<=threshold<=100: raise ValueError('Threshold must be from 50 to 100')
    db.execute('BEGIN IMMEDIATE')
    try:
        previous=policy(db,user['workspace'])
        db.execute('INSERT INTO qualification_policy VALUES(?,?,?,?) ON CONFLICT(workspace) DO UPDATE SET version=excluded.version,weights=excluded.weights,threshold=excluded.threshold',
                   (user['workspace'],previous['version']+1,json.dumps(weights),threshold))
        identity.audit(db,user,'QUALIFICATION_POLICY_UPDATED','Rubric version '+str(previous['version']+1))
        db.commit()
    except BaseException: db.rollback();raise

def visible(db,user,lead):
    result=db.execute('SELECT * FROM lead WHERE workspace=? AND id=?',(user['workspace'],lead)).fetchone()
    if not result: raise PermissionError()
    if user['role'] in REVIEWERS: return result
    if user['role']=='EXECUTIVE' and db.execute('SELECT 1 FROM assignment WHERE workspace=? AND lead_id=? AND member_id=?',(user['workspace'],lead,user['id'])).fetchone(): return result
    if user['role']=='SALES' and result['permission']!='BLOCKED' and result['stage']=='HANDOVER' and db.execute("SELECT 1 FROM sales_handover WHERE workspace=? AND lead_id=? AND sales_id=? AND status IN ('PENDING','ACCEPTED')",(user['workspace'],lead,user['id'])).fetchone(): return result
    raise PermissionError()

def is_synthetic(lead): return lead['source'] in ('Synthetic','Synthetic campaign')

def active_handover(db,workspace,lead):
    return db.execute("SELECT * FROM sales_handover WHERE workspace=? AND lead_id=? AND status IN ('PENDING','ACCEPTED') AND superseded_by_cycle=0",(workspace,lead)).fetchone()

def open_cycle(db,workspace,lead):
    return db.execute('SELECT * FROM opportunity_cycle WHERE workspace=? AND lead_id=? AND consumed_handover_id IS NULL',(workspace,lead)).fetchone()

def reopen_for_opportunity(db,user,lead,reason):
    """Explicit CEO/HEAD action to open a fresh renewal/repeat opportunity cycle after WON/LOST."""
    if user['role'] not in {'CEO','HEAD'}: raise PermissionError()
    reason=clean(reason,700)
    db.execute('BEGIN IMMEDIATE')
    try:
        row=visible(db,user,lead); ws=user['workspace']
        if row['permission']=='BLOCKED': raise ValueError('Do-not-contact lead cannot be reopened')
        h=active_handover(db,ws,lead)
        if not h: raise ValueError('No closed handover to reopen')
        deal=db.execute("SELECT id,stage FROM sales_deal WHERE workspace=? AND id=? AND stage IN ('WON','LOST')",(ws,h['id'])).fetchone()
        if not deal: raise ValueError('Only a closed Won or Lost deal can start a new opportunity cycle')
        now=int(time.time()); cid=uuid.uuid4().hex
        db.execute('UPDATE sales_handover SET superseded_by_cycle=1 WHERE workspace=? AND id=?',(ws,h['id']))
        db.execute("UPDATE lead SET stage='REVIEW',permission='UNKNOWN' WHERE workspace=? AND id=?",(ws,lead))
        db.execute('INSERT INTO opportunity_cycle(workspace,id,lead_id,prior_deal_id,reason,opened_by,opened_at) VALUES(?,?,?,?,?,?,?)',
                   (ws,cid,lead,deal['id'],reason,user['id'],now))
        identity.audit(db,user,'OPPORTUNITY_CYCLE_OPENED',reason,lead)
        db.commit(); return cid
    except BaseException: db.rollback(); raise

def apply_restriction(db,user,lead,now):
    """Internal transaction helper; caller must validate scope and record source evidence."""
    db.execute("UPDATE lead SET permission='BLOCKED',stage='REVIEW' WHERE workspace=? AND id=?",(user['workspace'],lead))
    db.execute('DELETE FROM assignment WHERE workspace=? AND lead_id=?',(user['workspace'],lead))
    db.execute("UPDATE sales_handover SET status='CANCELLED',updated_at=?,resolution='Contact restriction recorded' WHERE workspace=? AND lead_id=? AND status IN ('PENDING','ACCEPTED')",(now,user['workspace'],lead))
    identity.audit(db,user,'DO_NOT_CONTACT','Contact restriction recorded; internal handover cancelled',lead)

def add_evidence(db,user,lead,signal,origin,source_ref,excerpt,attested):
    if user['role'] not in REVIEWERS|{'EXECUTIVE','SALES'}: raise PermissionError()
    if attested is not True or signal not in SIGNALS or origin not in ORIGINS: raise ValueError('Evidence declaration required')
    source_ref=clean(source_ref,250); excerpt=clean(excerpt,1200)
    if origin in {'PUBLIC_WEBSITE','PUBLIC_DIRECTORY'}:
        parsed=urlsplit(source_ref)
        if parsed.scheme not in {'https','http'} or not parsed.hostname or parsed.username is not None or parsed.password is not None or any(c.isspace() for c in source_ref):
            raise ValueError('Provide the public source URL')
    db.execute('BEGIN IMMEDIATE')
    try:
        row=visible(db,user,lead)
        synthetic=is_synthetic(row)
        if synthetic != (origin=='SYNTHETIC'):
            raise ValueError('Use synthetic evidence for fictional leads only')
        if signal in DIRECT and origin not in {'PROSPECT_COMMUNICATION','SYNTHETIC'}:
            raise ValueError('This signal requires direct prospect communication')
        if row['permission']=='BLOCKED': raise ValueError('Lead is blocked')
        if row['stage']=='HANDOVER' and signal!='OPT_OUT': raise ValueError('Return handover before changing evidence')
        if user['role']=='SALES' and signal!='OPT_OUT': raise PermissionError()
        ident=uuid.uuid4().hex; now=int(time.time())
        db.execute('INSERT INTO lead_evidence VALUES(?,?,?,?,?,?,?,?,?)',
                  (user['workspace'],ident,lead,signal,origin,source_ref,excerpt,user['id'],now))
        if signal=='OPT_OUT':
            apply_restriction(db,user,lead,now)
        else:
            # New evidence triggers a fresh review rather than inheriting prior approval.
            db.execute("UPDATE lead SET permission='UNKNOWN' WHERE workspace=? AND id=?",(user['workspace'],lead))
            identity.audit(db,user,'EVIDENCE_SUBMITTED',SIGNALS[signal],lead)
        db.commit()
        return ident
    except BaseException: db.rollback();raise

def latest_review(db,workspace,lead):
    return db.execute('SELECT * FROM qualification_review WHERE workspace=? AND lead_id=? ORDER BY rowid DESC LIMIT 1',(workspace,lead)).fetchone()

def review_data(review):
    if not review: return None
    return {'id':review['id'],'policy_version':review['policy_version'],'weights':json.loads(review['weights']),
            'threshold':review['threshold'],'references':json.loads(review['references_json']),'score':review['score'],
            'note':review['note'],'created':review['created']}

def effective(row,review,current_policy,active=None):
    if row['permission']=='BLOCKED': return 'DO_NOT_CONTACT'
    if active: return 'HANDOVER_'+active['status']
    if not review: return 'NOT_REVIEWED'
    if review['policy_version']!=current_policy['version']: return 'REVIEW_REQUIRED'
    refs=json.loads(review['references_json'])
    if 'PERMISSION' in refs and row['permission']!='APPROVED': return 'REVIEW_REQUIRED'
    if REQUIRED<=set(refs) and row['permission']=='APPROVED' and review['score']>=current_policy['threshold']:
        return 'READY_FOR_HANDOVER'
    if 'NEED' in refs: return 'CONFIRMED_REQUIREMENT'
    if 'OBSERVED_GAP' in refs: return 'OBSERVED_GAP'
    if 'FIT' in refs:return 'FIT_ONLY'
    return 'RESEARCH_REQUIRED'

def review_lead(db,user,lead,references,note):
    if user['role'] not in REVIEWERS: raise PermissionError()
    if not isinstance(references,dict) or not set(references)<=set(SIGNALS)-{'OPT_OUT'}: raise ValueError('Unknown criterion')
    references={k:v for k,v in references.items() if v}
    note=clean(note,1000)
    db.execute('BEGIN IMMEDIATE')
    try:
        row=visible(db,user,lead)
        if row['permission']=='BLOCKED' or row['stage']=='HANDOVER': raise ValueError('Review unavailable')
        for sig,eid in references.items():
            item=db.execute('SELECT signal FROM lead_evidence WHERE workspace=? AND lead_id=? AND id=?',(user['workspace'],lead,eid)).fetchone()
            if not item or item['signal']!=sig: raise ValueError('Evidence does not match criterion')
        p=policy(db,user['workspace'])
        score=sum(p['weights'].get(sig,0) for sig in references)
        rid=uuid.uuid4().hex
        db.execute('INSERT INTO qualification_review VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                  (user['workspace'],rid,lead,user['id'],int(time.time()),p['version'],json.dumps(p['weights']),p['threshold'],json.dumps(references),score,note))
        db.execute("UPDATE lead SET stage='REVIEW',permission=? WHERE workspace=? AND id=?",
                   ('APPROVED' if 'PERMISSION' in references else 'UNKNOWN',user['workspace'],lead))
        identity.audit(db,user,'QUALIFICATION_REVIEWED',f'Rubric score {score}/100 · version {p["version"]}',lead)
        db.commit();return score
    except BaseException: db.rollback();raise

def handover(db,user,lead,sales_id,note):
    if user['role'] not in REVIEWERS: raise PermissionError()
    note=clean(note,1000)
    db.execute('BEGIN IMMEDIATE')
    try:
        row=visible(db,user,lead); ws=user['workspace']
        cycle=open_cycle(db,ws,lead)
        if not cycle and db.execute("SELECT 1 FROM sales_deal d JOIN sales_handover h ON h.workspace=d.workspace AND h.id=d.id WHERE h.workspace=? AND h.lead_id=? AND d.stage IN ('WON','LOST')",(ws,lead)).fetchone():
            raise ValueError('Closed opportunity cannot be reopened in this pilot')
        r=latest_review(db,ws,lead); current=policy(db,ws)
        if cycle and (not r or r['created']<cycle['opened_at']):
            raise ValueError('Complete a fresh qualification review for the new opportunity cycle')
        if effective(row,r,current,active_handover(db,ws,lead))!='READY_FOR_HANDOVER': raise ValueError('Lead does not meet the current handover gates')
        if not is_synthetic(row) and identity.workspace_policy(db,ws)['require_two_person']:
            refs=json.loads(r['references_json'])
            critical=[refs[k] for k in ('NEED','PERMISSION') if k in refs]
            if critical:
                placeholders=','.join('?'*len(critical))
                actors={x[0] for x in db.execute(f'SELECT actor FROM lead_evidence WHERE workspace=? AND lead_id=? AND id IN ({placeholders})',[ws,lead,*critical])}
                if actors and actors=={user['id']}:
                    raise PermissionError('Two-person review requires independent evidence approval')
        if not db.execute("SELECT 1 FROM member WHERE workspace=? AND id=? AND active=1 AND role='SALES'",(ws,sales_id)).fetchone(): raise ValueError('Select an active sales closer')
        ident=uuid.uuid4().hex; now=int(time.time())
        db.execute('INSERT INTO sales_handover(workspace,id,lead_id,review_id,sales_id,approved_by,approved_at,note,status,updated_at,resolution,superseded_by_cycle) VALUES(?,?,?,?,?,?,?,?,?,?,?,0)',
                   (ws,ident,lead,r['id'],sales_id,user['id'],now,note,'PENDING',now,''))
        if cycle:
            db.execute('UPDATE opportunity_cycle SET consumed_handover_id=? WHERE workspace=? AND id=?',(ident,ws,cycle['id']))
        db.execute("UPDATE lead SET stage='HANDOVER' WHERE workspace=? AND id=?",(ws,lead))
        # Detach research ownership when it becomes a sales opportunity.
        db.execute('DELETE FROM assignment WHERE workspace=? AND lead_id=?',(ws,lead))
        identity.audit(db,user,'HANDOVER_APPROVED','Internal handover assigned to sales',lead)
        db.commit();return ident
    except BaseException: db.rollback();raise

def resolve_handover(db,user,lead,action,note):
    if user['role'] not in REVIEWERS|{'SALES'}: raise PermissionError()
    if action not in ('ACCEPT','RETURN'): raise ValueError('Invalid handover action')
    note=clean(note,1000)
    db.execute('BEGIN IMMEDIATE')
    try:
        row=visible(db,user,lead); ws=user['workspace']; h=active_handover(db,ws,lead)
        if not h or row['permission']=='BLOCKED': raise ValueError('No active handover')
        if action=='RETURN' and db.execute("SELECT 1 FROM sales_deal WHERE workspace=? AND id=? AND stage IN ('WON','LOST')",(ws,h['id'])).fetchone(): raise ValueError('Closed opportunity cannot be returned')
        if action=='ACCEPT' and (user['role']!='SALES' or h['sales_id']!=user['id'] or h['status']!='PENDING'): raise PermissionError()
        if user['role']=='SALES' and h['sales_id']!=user['id']: raise PermissionError()
        status='ACCEPTED' if action=='ACCEPT' else 'RETURNED'
        db.execute('UPDATE sales_handover SET status=?,updated_at=?,resolution=? WHERE workspace=? AND id=?',
                   (status,int(time.time()),note,ws,h['id']))
        if status=='RETURNED':
            db.execute("UPDATE lead SET stage='REVIEW' WHERE workspace=? AND id=?",(ws,lead))
            # Require new human review of the returned opportunity, even if evidence stays valid.
            db.execute("UPDATE lead SET permission='UNKNOWN' WHERE workspace=? AND id=?",(ws,lead))
        identity.audit(db,user,'HANDOVER_'+status,note,lead);db.commit()
    except BaseException: db.rollback();raise

def view(db,user,leads):
    if user['role']=='HR': return {'items':{},'policy':None,'criteria':CRITERIA,'signals':SIGNALS}
    ws=user['workspace']; p=policy(db,ws); items={}
    if not leads:
        return {'items':{},'policy':p,'criteria':CRITERIA,'signals':SIGNALS}
    lead_ids={l['id'] for l in leads}
    # Batch queries avoid N+1 SQL round-trips across large workspaces.
    latest_by_lead={}
    for r in db.execute('SELECT * FROM qualification_review WHERE workspace=? ORDER BY rowid',(ws,)):
        if r['lead_id'] in lead_ids:
            latest_by_lead[r['lead_id']]=r
    handover_by_lead={}
    for h in db.execute("""SELECT h.*,m.name sales_name FROM sales_handover h
        JOIN member m ON m.workspace=h.workspace AND m.id=h.sales_id
        WHERE h.workspace=? AND h.status IN ('PENDING','ACCEPTED') AND h.superseded_by_cycle=0""",(ws,)):
        if h['lead_id'] in lead_ids:
            handover_by_lead[h['lead_id']]=h
    evidence_by_lead={}
    for e in db.execute("""SELECT e.id,e.lead_id,e.signal,e.origin,e.source_ref,e.excerpt,e.created,m.name actor
        FROM lead_evidence e JOIN member m ON m.workspace=e.workspace AND m.id=e.actor
        WHERE e.workspace=? ORDER BY e.rowid DESC""",(ws,)):
        if e['lead_id'] in lead_ids:
            item=dict(e); lid=item.pop('lead_id')
            evidence_by_lead.setdefault(lid,[]).append(item)
    blocked_names=[identity.normalize_org_name(r['name']) for r in db.execute("SELECT name FROM lead WHERE workspace=? AND permission='BLOCKED'",(ws,)) if len(identity.normalize_org_name(r['name']))>=4]
    def is_dnc_match(name):
        key=identity.normalize_org_name(name)
        if len(key)<4: return False
        return any(key==b or difflib.SequenceMatcher(None,key,b).ratio()>=0.86 for b in blocked_names)
    for lead in leads:
        ident=lead['id']; r=latest_by_lead.get(ident); h=handover_by_lead.get(ident)
        handover_data=None
        if h:
            handover_data={'id':h['id'],'status':h['status'],'sales_id':h['sales_id'],'sales_name':h['sales_name'],
                 'note':h['note'],'approved_at':h['approved_at'],'resolution':h['resolution']}
        status=effective(lead,r,p,h)
        refs=json.loads(r['references_json']) if r else {}
        dnc_warn=(lead['permission']!='BLOCKED' and is_dnc_match(lead['name']))
        items[ident]={'status':status,'review':review_data(r),'evidence':evidence_by_lead.get(ident,[]),'handover':handover_data,
                      'synthetic':is_synthetic(lead),'dnc_name_match':dnc_warn,
                      'gates':{'fit':'FIT' in refs,'need':'NEED' in refs,'engagement':'ENGAGEMENT' in refs,
                         'permission':lead['permission']=='APPROVED' and 'PERMISSION' in refs,
                         'score':bool(r and r['score']>=p['threshold'] and r['policy_version']==p['version'])}}
    return {'items':items,'policy':p,'criteria':CRITERIA,'signals':SIGNALS,'direct_signals':sorted(DIRECT)}
