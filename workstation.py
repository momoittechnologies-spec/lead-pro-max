"""Role-scoped marketing tasks, IST planning, supervisor review and manual history.
No messages or calls are sent by this module.
"""
import time, uuid
from datetime import datetime, timedelta, timezone
import identity, qualification

IST=timezone(timedelta(hours=5,minutes=30))
MANAGERS=identity.MANAGERS
TASK_KINDS={'RESEARCH':'Research','INTERNAL_REVIEW':'Internal review','FOLLOW_UP':'Follow-up planning'}
CHANNELS={'RESEARCH','PHONE','EMAIL','MEETING','OTHER'}
OUTCOMES={'RESEARCH_UPDATE','CONNECTED','NO_RESPONSE','NEXT_STEP_REQUESTED','NOT_INTERESTED','OPT_OUT'}
ACTIONABLE={'OPEN','RETURNED'}
NONTERMINAL=ACTIONABLE|{'SUBMITTED'}

def day(timestamp): return datetime.fromtimestamp(timestamp,IST).date().isoformat()
def local_stamp(timestamp): return datetime.fromtimestamp(timestamp,IST).strftime('%Y-%m-%dT%H:%M')
def parse_local(value):
    if not isinstance(value,str) or len(value)!=16: raise ValueError('Use IST date and time.')
    d=datetime.strptime(value,'%Y-%m-%dT%H:%M')
    if d.strftime('%Y-%m-%dT%H:%M')!=value: raise ValueError('Invalid date and time.')
    return int(d.replace(tzinfo=IST).timestamp())
def future_time(value,now):
    ts=parse_local(value)
    if ts<int(now//60*60): raise ValueError('Choose the current minute or a future time.')
    if ts>now+366*86400: raise ValueError('Choose a time within the next year.')
    return ts

def active_assignment(db,user,lead):
    if user['role'] not in MANAGERS|{'EXECUTIVE'}: raise PermissionError()
    row=db.execute("""SELECT l.*,a.member_id,a.due,a.reason FROM lead l
      JOIN assignment a ON a.workspace=l.workspace AND a.lead_id=l.id
      JOIN member m ON m.workspace=a.workspace AND m.id=a.member_id AND m.active=1 AND m.role='EXECUTIVE'
      WHERE l.workspace=? AND l.id=?""",(user['workspace'],lead)).fetchone()
    if not row or row['permission']=='BLOCKED' or row['stage']=='HANDOVER': raise PermissionError()
    if user['role']=='EXECUTIVE' and row['member_id']!=user['id']: raise PermissionError()
    return row

def check_kind(row,kind):
    if kind not in TASK_KINDS: raise ValueError('Invalid task type.')
    if kind=='FOLLOW_UP' and row['permission']!='APPROVED': raise PermissionError()

def create_task(db,user,lead,kind,title,details,due,now=None):
    now=int(time.time()) if now is None else now
    title=qualification.clean(title,100); details=qualification.clean(details,700); due_at=future_time(due,now)
    db.execute('BEGIN IMMEDIATE')
    try:
        row=active_assignment(db,user,lead);check_kind(row,kind)
        ident=uuid.uuid4().hex
        db.execute('INSERT INTO work_task VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (user['workspace'],ident,lead,row['member_id'],user['id'],kind,title,details,due_at,now,now,'OPEN',user['id'],'Task created'))
        identity.audit(db,user,'TASK_CREATED',title,lead)
        db.commit();return ident
    except BaseException: db.rollback();raise

def scoped_task(db,user,task):
    if user['role'] not in MANAGERS|{'EXECUTIVE'}: raise PermissionError()
    row=db.execute('SELECT * FROM work_task WHERE workspace=? AND id=?',(user['workspace'],task)).fetchone()
    if not row: raise PermissionError()
    assignment=active_assignment(db,user,row['lead_id'])
    if row['assignee']!=assignment['member_id'] or (user['role']=='EXECUTIVE' and row['assignee']!=user['id']): raise PermissionError()
    return row,assignment

def reschedule(db,user,task,due,note,now=None):
    now=int(time.time()) if now is None else now
    due_at=future_time(due,now); note=qualification.clean(note,500)
    db.execute('BEGIN IMMEDIATE')
    try:
        row,lead=scoped_task(db,user,task)
        if row['state'] not in ACTIONABLE: raise ValueError('Only actionable tasks can be rescheduled.')
        check_kind(lead,row['kind'])
        if row['due_at']==due_at: raise ValueError('Choose a different time.')
        db.execute('UPDATE work_task SET due_at=?,updated_at=?,last_actor=?,last_note=? WHERE workspace=? AND id=?',
                   (due_at,now,user['id'],note,user['workspace'],task))
        identity.audit(db,user,'TASK_RESCHEDULED',row['title'],row['lead_id']); db.commit()
    except BaseException: db.rollback();raise

def transition(db,user,task,action,note,now=None):
    now=int(time.time()) if now is None else now; note=qualification.clean(note,1000)
    db.execute('BEGIN IMMEDIATE')
    try:
        row,lead=scoped_task(db,user,task)
        if action=='SUBMIT':
            if user['role']!='EXECUTIVE' or row['state'] not in ACTIONABLE: raise PermissionError()
            check_kind(lead,row['kind']);state='SUBMITTED'
        elif action in ('APPROVE','RETURN'):
            if user['role'] not in MANAGERS or row['state']!='SUBMITTED': raise PermissionError()
            state='APPROVED' if action=='APPROVE' else 'RETURNED'
        elif action=='CANCEL':
            if user['role'] not in MANAGERS or row['state'] not in NONTERMINAL: raise PermissionError()
            state='CANCELLED'
        else: raise ValueError('Invalid task action.')
        db.execute('UPDATE work_task SET state=?,updated_at=?,last_actor=?,last_note=? WHERE workspace=? AND id=?',
                   (state,now,user['id'],note,user['workspace'],task))
        identity.audit(db,user,'TASK_'+state,row['title'],row['lead_id']);db.commit()
    except BaseException: db.rollback();raise

def record_interaction(db,user,lead,channel,direction,outcome,happened,note,attested,now=None):
    now=int(time.time()) if now is None else now; happened_at=parse_local(happened)
    note=qualification.clean(note,1000)
    if attested is not True or channel not in CHANNELS or outcome not in OUTCOMES or direction not in {'INTERNAL','INBOUND','OUTBOUND'}:
        raise ValueError('Invalid interaction declaration.')
    if happened_at>now or happened_at<now-90*86400: raise ValueError('Record an interaction in the past 90 days.')
    if direction=='INTERNAL' and outcome!='RESEARCH_UPDATE': raise ValueError('Internal research cannot claim a prospect interaction.')
    if channel=='RESEARCH' and (direction!='INTERNAL' or outcome!='RESEARCH_UPDATE'): raise ValueError('Research is internal only.')
    if direction!='INTERNAL' and outcome=='RESEARCH_UPDATE': raise ValueError('Use a prospect interaction outcome.')
    db.execute('BEGIN IMMEDIATE')
    try:
        row=active_assignment(db,user,lead)
        ident=uuid.uuid4().hex
        db.execute('INSERT INTO interaction VALUES(?,?,?,?,?,?,?,?,?,?)',
                   (user['workspace'],ident,lead,user['id'],channel,direction,outcome,happened_at,now,note))
        identity.audit(db,user,'INTERACTION_RECORDED',channel+' · '+outcome,lead)
        if outcome=='OPT_OUT':
            # One transaction: log the interaction, record evidence and cancel all work.
            origin='SYNTHETIC' if qualification.is_synthetic(row) else 'PROSPECT_COMMUNICATION'
            db.execute('INSERT INTO lead_evidence VALUES(?,?,?,?,?,?,?,?,?)',
                       (user['workspace'],uuid.uuid4().hex,lead,'OPT_OUT',origin,'Interaction '+ident,note,user['id'],now))
            qualification.apply_restriction(db,user,lead,now)
        # All other outcomes are notes only. No permission or qualification changes.
        db.commit();return ident
    except BaseException: db.rollback();raise

def view(db,user,now=None):
    if user['role'] not in MANAGERS|{'EXECUTIVE'}: return None
    now=int(time.time()) if now is None else now
    ws=user['workspace']; manager=user['role'] in MANAGERS
    # Executives only see records for currently assigned leads; managers keep historical records.
    args=[ws]
    assignment_filter=''
    if not manager:
        assignment_filter=' AND a.member_id=?'
        args.append(user['id'])
    assignments=[dict(r) for r in db.execute("""SELECT a.lead_id,a.member_id,a.due,a.reason,l.name,l.source,l.permission,m.name assignee
        FROM assignment a JOIN lead l ON a.workspace=l.workspace AND a.lead_id=l.id
        JOIN member m ON m.workspace=a.workspace AND m.id=a.member_id
        WHERE a.workspace=? AND l.permission!='BLOCKED' AND l.stage!='HANDOVER' AND m.active=1"""+assignment_filter+' ORDER BY a.due,l.name',args)]
    task_filter='';interaction_filter='';event_filter='';params=[ws]
    if not manager:
        params.append(user['id'])
        task_filter=""" AND t.assignee=? AND EXISTS(SELECT 1 FROM assignment a JOIN lead l ON l.workspace=a.workspace AND l.id=a.lead_id
          WHERE a.workspace=t.workspace AND a.lead_id=t.lead_id AND a.member_id=t.assignee AND l.permission!='BLOCKED' AND l.stage!='HANDOVER')"""
        interaction_filter=""" AND i.actor=? AND EXISTS(SELECT 1 FROM assignment a JOIN lead l ON l.workspace=a.workspace AND l.id=a.lead_id
          WHERE a.workspace=i.workspace AND a.lead_id=i.lead_id AND a.member_id=i.actor AND l.permission!='BLOCKED' AND l.stage!='HANDOVER')"""
        event_filter=task_filter
    tasks=[dict(r) for r in db.execute("""SELECT t.*,l.name lead_name,l.source,l.permission,m.name assignee_name
       FROM work_task t JOIN lead l ON l.workspace=t.workspace AND l.id=t.lead_id
       JOIN member m ON m.workspace=t.workspace AND m.id=t.assignee WHERE t.workspace=?"""+task_filter+' ORDER BY t.due_at,t.id',params)]
    visible_task_ids={t['id'] for t in tasks}
    histories={}
    for e in db.execute("""SELECT e.task_id,e.event,e.note,e.due_at,e.created_at,COALESCE(m.name,'System') actor
      FROM task_event e JOIN work_task t ON t.workspace=e.workspace AND t.id=e.task_id
      LEFT JOIN member m ON m.workspace=e.workspace AND m.id=e.actor WHERE e.workspace=?"""+event_filter+' ORDER BY e.id DESC',params):
        if e['task_id'] in visible_task_ids:
            histories.setdefault(e['task_id'],[]).append(dict(e))
    for t in tasks:
        t['due_day']=day(t['due_at']);t['due_local']=local_stamp(t['due_at'])
        t['overdue']=t['state'] in ACTIONABLE and t['due_at']<now
        t['history']=histories.get(t['id'],[])
    interactions=[dict(r) for r in db.execute("""SELECT i.id,i.lead_id,i.actor,i.channel,i.direction,i.outcome,i.happened_at,i.created_at,i.note,l.name lead_name,l.source,m.name actor_name
      FROM interaction i JOIN lead l ON l.workspace=i.workspace AND l.id=i.lead_id
      JOIN member m ON m.workspace=i.workspace AND m.id=i.actor WHERE i.workspace=?"""+interaction_filter+' ORDER BY i.happened_at DESC,i.id LIMIT 200',params)]
    # A calendar summary in fixed IST, not the browser/host timezone.
    today=datetime.fromtimestamp(now,IST).date()
    calendar=[]
    for offset in range(7):
        d=(today+timedelta(days=offset)).isoformat()
        calendar.append({'date':d,'tasks':sum(t['due_day']==d and t['state'] in ACTIONABLE for t in tasks),
                         'assignments':sum(a['due']==d for a in assignments)})
    stats=[]
    if manager:
        week_start=int(datetime.combine(today-timedelta(days=6),datetime.min.time(),IST).timestamp())
        interaction_counts=dict(db.execute('SELECT actor,count(*) FROM interaction WHERE workspace=? AND happened_at>=? GROUP BY actor',(ws,week_start)).fetchall())
        tasks_by_assignee={}
        for t in tasks:
            tasks_by_assignee.setdefault(t['assignee'],[]).append(t)
        assigned_counts={}
        for a in assignments:
            assigned_counts[a['member_id']]=assigned_counts.get(a['member_id'],0)+1
        for member in db.execute("SELECT id,name,active FROM member WHERE workspace=? AND role='EXECUTIVE' ORDER BY active DESC,name",(ws,)):
            owned=tasks_by_assignee.get(member['id'],[])
            stats.append(dict(member)|{'assigned':assigned_counts.get(member['id'],0),'open':sum(t['state'] in ACTIONABLE for t in owned),
                  'overdue':sum(t['overdue'] for t in owned),'submitted':sum(t['state']=='SUBMITTED' for t in owned),
                  'approved_7d':sum(t['state']=='APPROVED' and t['updated_at']>=week_start for t in owned),'interactions_7d':interaction_counts.get(member['id'],0)})
    return {'today':today.isoformat(),'now_local':local_stamp(now),'calendar':calendar,'assignments':assignments,'tasks':tasks,'interactions':interactions,'team_stats':stats,'kinds':TASK_KINDS}
