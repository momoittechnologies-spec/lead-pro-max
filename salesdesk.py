"""Human-supervised closing workspace; no invoicing, payment or calendar integration."""
import re, time, uuid
from datetime import date, timedelta
from contextlib import contextmanager
import identity, qualification as q, workstation as w

MANAGERS=identity.MANAGERS
ROLES=MANAGERS|{'SALES'}
OPEN={'DISCOVERY','PROPOSAL','NEGOTIATION'}
MEETINGS={'DISCOVERY':'Discovery discussion','DEMO':'Product demonstration','PROPOSAL_REVIEW':'Proposal review','NEGOTIATION':'Negotiation'}
LOSS={'NO_FIT':'Not a service fit','NO_BUDGET':'Budget not available','NO_DECISION':'No decision / deferred','COMPETITOR':'Alternative supplier selected','NOT_INTERESTED':'Not interested','OTHER':'Other documented reason'}

@contextmanager
def transaction(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback();raise

def now_time(now): return int(time.time()) if now is None else now
def identifier(): return uuid.uuid4().hex

def scoped(db,user,deal,allow_pending=False):
    if user['role'] not in ROLES: raise PermissionError()
    row=db.execute("""SELECT d.*,h.lead_id,h.sales_id,h.status handover_status,l.permission,l.stage lead_stage
      FROM sales_deal d JOIN sales_handover h ON h.workspace=d.workspace AND h.id=d.id
      JOIN lead l ON l.workspace=h.workspace AND l.id=h.lead_id
      JOIN member m ON m.workspace=h.workspace AND m.id=h.sales_id AND m.active=1 AND m.role='SALES'
      WHERE d.workspace=? AND d.id=?""",(user['workspace'],deal)).fetchone()
    if not row or row['stage'] not in OPEN or row['handover_status']!='ACCEPTED' or row['permission']!='APPROVED' or row['lead_stage']!='HANDOVER': raise PermissionError()
    if user['role']=='SALES' and row['sales_id']!=user['id']: raise PermissionError()
    if not allow_pending and pending_close(db,user['workspace'],deal): raise ValueError('Close review is pending')
    return row

def pending_close(db,ws,deal):
    return db.execute("SELECT * FROM sales_close_request WHERE workspace=? AND deal_id=? AND state='PENDING'",(ws,deal)).fetchone()

def current_proposal(db,ws,deal):
    return db.execute("SELECT * FROM sales_proposal WHERE workspace=? AND deal_id=? AND state IN ('DRAFT','SUBMITTED','APPROVED','RETURNED','ACCEPTED')",(ws,deal)).fetchone()

def event(db,user,row,name,note,now,source=''):
    db.execute('INSERT INTO deal_event(workspace,deal_id,event,actor,note,source_ref,created) VALUES(?,?,?,?,?,?,?)',
               (user['workspace'],row['id'],name,user['id'],note,source,now))
    db.execute('UPDATE sales_deal SET updated=? WHERE workspace=? AND id=?',(now,user['workspace'],row['id']))
    lead_row=db.execute('SELECT name FROM lead WHERE workspace=? AND id=?',(user['workspace'],row['lead_id'])).fetchone()
    label=lead_row['name'] if lead_row else 'deal'
    identity.audit(db,user,name,f'{name.replace("SALES_","").replace("_"," ").capitalize()} · {label}',row['lead_id'])

def set_stage(db,user,deal,stage,now):
    db.execute('UPDATE sales_deal SET stage=?,updated=? WHERE workspace=? AND id=?',(stage,now,user['workspace'],deal))

def invalidate_proposal(db,user,row,now):
    # A change to scope invalidates even an already reviewed proposal, before closing.
    db.execute("""UPDATE sales_proposal SET state='SUPERSEDED',updated=?,review_note='Requirements changed; prepare a new revision'
      WHERE workspace=? AND deal_id=? AND state IN ('DRAFT','SUBMITTED','APPROVED','RETURNED')""",(now,user['workspace'],row['id']))
    set_stage(db,user,row['id'],'DISCOVERY',now)

def add_requirement(db,user,deal,kind,detail,source,attested,now=None):
    now=now_time(now);detail=q.clean(detail,1000);source=q.clean(source,250)
    if kind not in {'CONFIRMED','QUESTION'} or attested is not True: raise ValueError('Attest redacted evidence')
    with transaction(db):
        row=scoped(db,user,deal);ident=identifier()
        db.execute('INSERT INTO sales_requirement VALUES(?,?,?,?,?,?,?,?,1)',(user['workspace'],ident,deal,kind,detail,source,user['id'],now))
        invalidate_proposal(db,user,row,now)
        event(db,user,row,'SALES_REQUIREMENT_ADDED',kind+' · '+detail,now,source)
        return ident

def archive_requirement(db,user,deal,requirement,note,now=None):
    now=now_time(now);note=q.clean(note,500)
    with transaction(db):
        row=scoped(db,user,deal)
        changed=db.execute("UPDATE sales_requirement SET active=0 WHERE workspace=? AND deal_id=? AND id=? AND active=1",(user['workspace'],deal,requirement)).rowcount
        if changed!=1: raise ValueError('Requirement unavailable')
        invalidate_proposal(db,user,row,now)
        event(db,user,row,'SALES_REQUIREMENT_ARCHIVED',note,now,requirement)

def check_meeting_overlap(db,ws,sales_id,start,duration,exclude=''):
    conflict=db.execute("""SELECT 1 FROM sales_meeting m JOIN sales_handover h ON h.workspace=m.workspace AND h.id=m.deal_id
      JOIN sales_deal d ON d.workspace=m.workspace AND d.id=m.deal_id
      WHERE m.workspace=? AND h.sales_id=? AND m.state='PLANNED' AND d.stage IN ('DISCOVERY','PROPOSAL','NEGOTIATION')
      AND m.id!=? AND m.due_at<? AND m.due_at+m.duration*60>? LIMIT 1""",(ws,sales_id,exclude,start+duration*60,start)).fetchone()
    if conflict: raise ValueError('Sales closer already has an overlapping meeting plan')

def meeting_create(db,user,deal,kind,due,duration,agenda,now=None):
    now=now_time(now);agenda=q.clean(agenda,700);due_at=w.future_time(due,now)
    if kind not in MEETINGS or type(duration) is not int or not 10<=duration<=180: raise ValueError('Invalid internal meeting plan')
    with transaction(db):
        row=scoped(db,user,deal);ident=identifier()
        check_meeting_overlap(db,user['workspace'],row['sales_id'],due_at,duration)
        db.execute('INSERT INTO sales_meeting VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                   (user['workspace'],ident,deal,kind,due_at,duration,agenda,'PLANNED',user['id'],now,now,''))
        event(db,user,row,'SALES_MEETING_PLANNED',MEETINGS[kind]+' · '+w.local_stamp(due_at)+' IST',now,ident)
        return ident

def meeting_change(db,user,deal,meeting,action,note,due=None,attested=False,now=None):
    now=now_time(now);note=q.clean(note,700)
    with transaction(db):
        row=scoped(db,user,deal)
        m=db.execute("SELECT * FROM sales_meeting WHERE workspace=? AND deal_id=? AND id=? AND state='PLANNED'",(user['workspace'],deal,meeting)).fetchone()
        if not m: raise ValueError('Meeting plan unavailable')
        if action=='RESCHEDULE':
            due_at=w.future_time(due,now)
            if due_at==m['due_at']: raise ValueError('Select a different time')
            check_meeting_overlap(db,user['workspace'],row['sales_id'],due_at,m['duration'],meeting)
            db.execute('UPDATE sales_meeting SET due_at=?,updated=?,resolution=? WHERE workspace=? AND id=?',(due_at,now,note,user['workspace'],meeting))
            note=f'{w.local_stamp(m["due_at"])} → {w.local_stamp(due_at)} IST · {note}'
        elif action in {'COMPLETE','CANCEL'}:
            if action=='COMPLETE' and (attested is not True or m['due_at']>now): raise ValueError('Only attest a completed past meeting')
            db.execute('UPDATE sales_meeting SET state=?,updated=?,resolution=? WHERE workspace=? AND id=?',
                       ('COMPLETED' if action=='COMPLETE' else 'CANCELLED',now,note,user['workspace'],meeting))
        else: raise ValueError('Unknown meeting action')
        event(db,user,row,'SALES_MEETING_'+action,note,now,meeting)

def parse_amount(value):
    # Exact INR paise. No float rounding, no taxes or currency conversion.
    if not isinstance(value,str): raise ValueError('INR amount with at most two decimal places required')
    value=value.strip()
    if not re.fullmatch(r'[0-9]{1,11}(?:\.[0-9]{1,2})?',value): raise ValueError('INR amount with at most two decimal places required')
    rupees,_,paise=value.partition('.')
    minor=int(rupees)*100+int(paise.ljust(2,'0') or '0')
    if not 1<=minor<=1000000000000: raise ValueError('Amount out of range')
    return minor

def valid_date(value,now):
    d=date.fromisoformat(value)
    today=date.fromisoformat(w.day(now))
    if d.isoformat()!=value or not today<=d<=today+timedelta(days=365): raise ValueError('Quote validity must be within the next year')
    return value

def proposal_create(db,user,deal,expected,title,scope,terms,amount,valid_until,now=None):
    now=now_time(now);title=q.clean(title,120);scope=q.clean(scope,2000);terms=q.clean(terms,1200)
    minor=parse_amount(amount);until=valid_date(valid_until,now)
    with transaction(db):
        row=scoped(db,user,deal);ws=user['workspace']
        if not db.execute("SELECT 1 FROM sales_requirement WHERE workspace=? AND deal_id=? AND active=1 AND kind='CONFIRMED'",(ws,deal)).fetchone():
            raise ValueError('Document a confirmed requirement first')
        old=current_proposal(db,ws,deal)
        if (old['id'] if old else '')!=expected: raise ValueError('Refresh the quote')
        if old:
            if old['state']=='SUBMITTED': raise ValueError('Return the submitted proposal before revising')
            db.execute("UPDATE sales_proposal SET state='SUPERSEDED',updated=?,review_note='New proposal revision prepared' WHERE workspace=? AND id=?",(now,ws,old['id']))
        version=db.execute('SELECT COALESCE(MAX(version),0)+1 FROM sales_proposal WHERE workspace=? AND deal_id=?',(ws,deal)).fetchone()[0]
        ident=identifier()
        db.execute('INSERT INTO sales_proposal VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (ws,ident,deal,version,minor,until,title,scope,terms,'DRAFT',user['id'],now,now,''))
        set_stage(db,user,deal,'PROPOSAL',now)
        event(db,user,row,'SALES_PROPOSAL_CREATED','Proposal revision '+str(version)+' · '+title,now,ident)
        return ident

def usable_proposal(db,ws,deal,now):
    p=current_proposal(db,ws,deal)
    if not p or p['state']!='APPROVED' or p['valid_until']<w.day(now): raise ValueError('Current unexpired approved proposal required')
    return p

def proposal_transition(db,user,deal,proposal,action,note,attested=False,now=None):
    now=now_time(now);note=q.clean(note,700)
    with transaction(db):
        row=scoped(db,user,deal);ws=user['workspace'];p=current_proposal(db,ws,deal)
        if not p or p['id']!=proposal: raise ValueError('Refresh the proposal')
        if action=='SUBMIT' and p['state']=='DRAFT' and user['role']=='SALES' and attested is True and p['valid_until']>=w.day(now): state='SUBMITTED'
        elif action=='APPROVE' and p['state']=='SUBMITTED' and user['role'] in MANAGERS and attested is True and p['valid_until']>=w.day(now): state='APPROVED'
        elif action=='RETURN' and p['state']=='SUBMITTED' and user['role'] in MANAGERS: state='RETURNED'
        else: raise PermissionError()
        db.execute('UPDATE sales_proposal SET state=?,updated=?,review_note=? WHERE workspace=? AND id=?',(state,now,note,ws,proposal))
        event(db,user,row,'SALES_PROPOSAL_'+state,note,now,proposal)

def negotiation(db,user,deal,proposal,note,source,attested,now=None):
    now=now_time(now);note=q.clean(note,900);source=q.clean(source,250)
    if attested is not True: raise ValueError('Confirm the redacted negotiation record')
    with transaction(db):
        row=scoped(db,user,deal);p=usable_proposal(db,user['workspace'],deal,now)
        if p['id']!=proposal or row['stage'] not in {'PROPOSAL','NEGOTIATION'}: raise ValueError('Refresh the active proposal')
        set_stage(db,user,deal,'NEGOTIATION',now)
        event(db,user,row,'SALES_NEGOTIATION_NOTE',note,now,source)

def request_close(db,user,deal,outcome,proposal,reason,source,note,attested,now=None):
    now=now_time(now);source=q.clean(source,250);note=q.clean(note,1000)
    if user['role']!='SALES' or attested is not True: raise PermissionError()
    with transaction(db):
        row=scoped(db,user,deal);ws=user['workspace']
        if outcome=='WON':
            p=usable_proposal(db,ws,deal,now)
            if row['stage']!='NEGOTIATION' or p['id']!=proposal or reason!='ACCEPTED_AGREEMENT': raise ValueError('Document signed acceptance of the current proposal')
            amount=p['amount_minor'];pid=p['id']
        elif outcome=='LOST' and reason in LOSS:
            amount=0;pid=None
        else: raise ValueError('Invalid outcome')
        ident=identifier()
        db.execute('INSERT INTO sales_close_request VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (ws,ident,deal,outcome,pid,amount,reason,source,note,user['id'],now,'PENDING',None,now,''))
        event(db,user,row,'SALES_CLOSE_REQUESTED',outcome+' · '+note,now,source)
        return ident

def review_close(db,user,deal,request,action,note,attested=False,now=None):
    now=now_time(now);note=q.clean(note,700)
    if user['role'] not in MANAGERS: raise PermissionError()
    with transaction(db):
        row=scoped(db,user,deal,allow_pending=True);ws=user['workspace'];r=pending_close(db,ws,deal)
        if not r or r['id']!=request: raise ValueError('Close request unavailable')
        if action=='RETURN':
            db.execute("UPDATE sales_close_request SET state='RETURNED',reviewed_by=?,updated=?,review_note=? WHERE workspace=? AND id=?",(user['id'],now,note,ws,request))
            event(db,user,row,'SALES_CLOSE_RETURNED',note,now,request)
            return
        if action!='APPROVE' or attested is not True: raise PermissionError()
        if r['outcome']=='WON':
            p=usable_proposal(db,ws,deal,now)
            if row['stage']!='NEGOTIATION' or p['id']!=r['proposal_id'] or p['amount_minor']!=r['amount_minor']: raise ValueError('Approved proposal changed')
            db.execute("UPDATE sales_proposal SET state='ACCEPTED',updated=?,review_note=? WHERE workspace=? AND id=?",(now,'Recorded acceptance; '+note,ws,p['id']))
        db.execute("UPDATE sales_close_request SET state='APPROVED',reviewed_by=?,updated=?,review_note=? WHERE workspace=? AND id=?",(user['id'],now,note,ws,request))
        event(db,user,row,'SALES_CLOSE_APPROVED',note,now,request)
        db.execute('UPDATE sales_deal SET stage=?,closed_amount_minor=?,closed_at=?,close_note=?,updated=? WHERE workspace=? AND id=?',
                   (r['outcome'],r['amount_minor'],now,r['note'],now,ws,deal))

def view(db,user,now=None):
    if user['role'] not in ROLES: return None
    now=now_time(now);ws=user['workspace'];manager=user['role'] in MANAGERS
    scope='' if manager else " AND h.sales_id=? AND h.status='ACCEPTED' AND l.permission!='BLOCKED' AND l.stage='HANDOVER'"
    args=[ws] if manager else [ws,user['id']]
    deals=[dict(r) for r in db.execute("""SELECT d.*,h.lead_id,h.sales_id,h.status handover_status,h.note handover_note,h.review_id,
      l.name lead_name,l.source,l.permission,m.name sales_name,m.active sales_active
      FROM sales_deal d JOIN sales_handover h ON h.workspace=d.workspace AND h.id=d.id
      JOIN lead l ON l.workspace=h.workspace AND l.id=h.lead_id JOIN member m ON m.workspace=h.workspace AND m.id=h.sales_id
      WHERE d.workspace=?"""+scope+' ORDER BY d.updated DESC,d.id',args)]
    pending_scope='' if manager else ' AND h.sales_id=?'
    incoming=[dict(r) for r in db.execute("""SELECT h.id,h.lead_id,h.note,h.approved_at,l.name lead_name,l.source,m.name sales_name
        FROM sales_handover h JOIN lead l ON l.workspace=h.workspace AND l.id=h.lead_id JOIN member m ON m.workspace=h.workspace AND m.id=h.sales_id
        WHERE h.workspace=? AND h.status='PENDING' AND l.permission='APPROVED' AND l.stage='HANDOVER' AND m.active=1"""+pending_scope+' ORDER BY h.approved_at DESC',args)]
    deal_ids={d['id'] for d in deals}
    reqs={}; meets={}; props={}; closes={}; evs={}
    if deal_ids:
        for r in db.execute("""SELECT r.deal_id,r.id,r.kind,r.detail,r.source_ref,r.created,r.active,m.name actor_name
            FROM sales_requirement r JOIN member m ON m.workspace=r.workspace AND m.id=r.actor
            WHERE r.workspace=? ORDER BY r.created DESC,r.id""",(ws,)):
            if r['deal_id'] in deal_ids:
                item=dict(r); did=item.pop('deal_id'); reqs.setdefault(did,[]).append(item)
        for m in db.execute("""SELECT deal_id,id,kind,due_at,duration,agenda,state,resolution
            FROM sales_meeting WHERE workspace=? ORDER BY due_at,id""",(ws,)):
            if m['deal_id'] in deal_ids:
                item=dict(m); did=item.pop('deal_id')
                item['due_local']=w.local_stamp(item['due_at'])
                item['overdue']=item['state']=='PLANNED' and item['due_at']<now
                meets.setdefault(did,[]).append(item)
        for p in db.execute("""SELECT p.deal_id,p.id,p.version,p.amount_minor,p.valid_until,p.title,p.scope,p.terms,p.state,p.review_note,p.created,m.name actor_name
            FROM sales_proposal p JOIN member m ON m.workspace=p.workspace AND m.id=p.actor
            WHERE p.workspace=? ORDER BY p.version DESC""",(ws,)):
            if p['deal_id'] in deal_ids:
                item=dict(p); did=item.pop('deal_id'); props.setdefault(did,[]).append(item)
        for r in db.execute("""SELECT r.deal_id,r.id,r.outcome,r.proposal_id,r.amount_minor,r.reason,r.source_ref,r.note,r.state,r.created,r.review_note,m.name actor_name,COALESCE(v.name,'') reviewer_name
            FROM sales_close_request r JOIN member m ON m.workspace=r.workspace AND m.id=r.actor
            LEFT JOIN member v ON v.workspace=r.workspace AND v.id=r.reviewed_by
            WHERE r.workspace=? ORDER BY r.created DESC,r.id""",(ws,)):
            if r['deal_id'] in deal_ids:
                item=dict(r); did=item.pop('deal_id'); closes.setdefault(did,[]).append(item)
        for e in db.execute("""SELECT e.deal_id,e.event,e.note,e.source_ref,e.created,COALESCE(m.name,'System') actor_name
            FROM deal_event e LEFT JOIN member m ON m.workspace=e.workspace AND m.id=e.actor
            WHERE e.workspace=? ORDER BY e.id DESC""",(ws,)):
            if e['deal_id'] in deal_ids:
                item=dict(e); did=item.pop('deal_id'); evs.setdefault(did,[]).append(item)
    today_iso=w.day(now)
    for d in deals:
        did=d['id']
        d['actionable']=d['stage'] in OPEN and d['handover_status']=='ACCEPTED' and d['permission']=='APPROVED' and bool(d['sales_active'])
        d['requirements']=reqs.get(did,[])
        d['meetings']=meets.get(did,[])
        d['proposals']=props.get(did,[])
        d['current_proposal']=next((p for p in d['proposals'] if p['state'] in {'DRAFT','SUBMITTED','APPROVED','RETURNED','ACCEPTED'}),None)
        p=d['current_proposal']
        d['forecast_minor']=p['amount_minor'] if d['actionable'] and p and p['state']=='APPROVED' and p['valid_until']>=today_iso else 0
        d['close_requests']=closes.get(did,[])
        d['pending_close']=next((r for r in d['close_requests'] if r['state']=='PENDING'),None)
        if d['pending_close'] and d['pending_close']['outcome']=='LOST': d['forecast_minor']=0
        d['events']=evs.get(did,[])
    def summary(ds):
        won=sum(d['stage']=='WON' for d in ds);lost=sum(d['stage']=='LOST' for d in ds)
        reasons={k:0 for k in LOSS}
        for d in ds:
            if d['stage']=='LOST':
                final=next((r for r in d['close_requests'] if r['state']=='APPROVED' and r['outcome']=='LOST'),None)
                if final and final['reason'] in reasons: reasons[final['reason']]+=1
        return {'open':sum(d['actionable'] for d in ds),'forecast_minor':sum(d['forecast_minor'] for d in ds),
                'won':won,'lost':lost,'won_minor':sum(d['closed_amount_minor'] for d in ds if d['stage']=='WON'),
                'pending_close':sum(bool(d['pending_close']) for d in ds),'cancelled':sum(d['stage']=='CANCELLED' for d in ds),'loss_reasons':reasons}
    synthetic=[d for d in deals if q.is_synthetic(d)]
    other=[d for d in deals if not q.is_synthetic(d)]
    team=[]
    if manager:
        for m in db.execute("SELECT id,name,active FROM member WHERE workspace=? AND role='SALES' ORDER BY active DESC,name",(ws,)):
            owned=[d for d in deals if d['sales_id']==m['id']]
            team.append(dict(m)|{'synthetic':summary([d for d in owned if q.is_synthetic(d)]),'organisations':summary([d for d in owned if not q.is_synthetic(d)])})
    return {'incoming':incoming,'deals':deals,'synthetic':summary(synthetic),'organisations':summary(other),'team':team,'meeting_kinds':MEETINGS,'loss_reasons':LOSS,'today':w.day(now),'now_local':w.local_stamp(now)}
