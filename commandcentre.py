"""CEO-only, read-only operational analytics. No external services or scoring."""
from collections import Counter
from datetime import datetime, timedelta, time as midnight
import json
import time
import qualification as q
import workstation as w
import research
import salesdesk

WINDOWS = (7, 30, 90)
SOURCES = ('ORG', 'SYNTHETIC')
HEARTBEAT_MAX_AGE = 180

def view(db, user, source='ORG', days=30, now=None):
    if user['role'] != 'CEO':
        raise PermissionError()
    if source not in SOURCES or type(days) is not int or days not in WINDOWS:
        raise ValueError('Choose a valid source and reporting period.')
    own = not db.in_transaction
    if own:
        db.execute('BEGIN')
    try:
        return snapshot(db, user['workspace'], source, days, int(time.time()) if now is None else now)
    finally:
        if own:
            db.rollback()  # End read snapshot; never persist changes.

def snapshot(db, ws, source, days, now):
    def rows(table, columns, suffix=''):
        # All identifiers are internal constants, never request data.
        return [dict(r) for r in db.execute(f'SELECT {columns} FROM {table} WHERE workspace=? '+suffix, (ws,))]
    def by_id(records):
        return {r['id']: r for r in records}
    def scoped(table, columns, key='lead_id', ids=None, suffix=''):
        return [r for r in rows(table, columns, suffix) if r[key] in (leads if ids is None else ids)]
    today = datetime.fromtimestamp(now, w.IST).date()
    first_day = today - timedelta(days=days-1)
    start = int(datetime.combine(first_day, midnight.min, w.IST).timestamp())
    prev_start = int(datetime.combine(first_day - timedelta(days=days), midnight.min, w.IST).timestamp())
    def in_period(t):
        return t is not None and start <= t <= now
    def in_prev_period(t):
        return t is not None and prev_start <= t < start
    def eligible(lid):
        return leads[lid]['permission'] != 'BLOCKED' and leads[lid]['stage'] != 'HANDOVER'
    def count(records, condition):
        return sum(1 for r in records if condition(r))
    leads = by_id([r for r in rows('lead','id,source,stage,permission') if q.is_synthetic(r) == (source=='SYNTHETIC')])
    members = by_id(rows('member','id,name,role,active','ORDER BY active DESC,name,id'))
    reviews = scoped('qualification_review','lead_id,created,policy_version,references_json,score',suffix='ORDER BY rowid')
    latest = {r['lead_id']: r for r in reviews}
    evidence = {r['lead_id'] for r in scoped('lead_evidence','lead_id')}
    handovers = by_id(scoped('sales_handover','id,lead_id,sales_id,status,approved_at,superseded_by_cycle'))
    active = {h['lead_id']:h for h in handovers.values() if h['status'] in ('PENDING','ACCEPTED') and not h['superseded_by_cycle']}
    policy = q.policy(db,ws)
    qualifications = Counter(q.effective(l,latest.get(lid),policy,active.get(lid)) for lid,l in leads.items())
    assignments = [a for a in scoped('assignment','lead_id,member_id,due') if eligible(a['lead_id']) and members[a['member_id']]['active']]
    tasks = by_id(scoped('work_task','id,lead_id,assignee,state,due_at'))
    actionable_tasks = [t for t in tasks.values() if t['state'] in ('OPEN','RETURNED') and eligible(t['lead_id']) and members[t['assignee']]['active']]
    overdue_tasks = [t for t in actionable_tasks if t['due_at']<now]
    submitted_tasks = [t for t in tasks.values() if t['state']=='SUBMITTED']
    approved_task_ids = {e['task_id'] for e in scoped('task_event','task_id,event,created_at','task_id',tasks) if e['event']=='APPROVED' and in_period(e['created_at'])}
    interactions = [i for i in scoped('interaction','actor,lead_id,direction,happened_at') if in_period(i['happened_at'])]
    drafts = by_id(scoped('email_draft','id,lead_id,assignee,mode,state,expires'))
    qwen_drafted = {e['draft_id'] for e in scoped('email_event','draft_id,event,actor,created','draft_id',drafts) if drafts[e['draft_id']]['mode']=='QWEN' and e['event']=='DRAFT' and e['actor'] is None and in_period(e['created'])}
    draft_states = Counter(d['state'] for d in drafts.values())
    deals = by_id(scoped('sales_deal','id,stage,created,closed_amount_minor,closed_at','id',handovers))
    proposals = {p['deal_id']:p for p in scoped('sales_proposal','deal_id,amount_minor,valid_until,state','deal_id',deals) if p['state'] in ('DRAFT','SUBMITTED','APPROVED','RETURNED','ACCEPTED')}
    pending_close = {r['deal_id']:r for r in scoped('sales_close_request','deal_id,outcome,state','deal_id',deals) if r['state']=='PENDING'}
    meetings= scoped('sales_meeting','deal_id,state,due_at','deal_id',deals)
    pending = [h for h in handovers.values() if h['status']=='PENDING' and leads[h['lead_id']]['permission']=='APPROVED' and leads[h['lead_id']]['stage']=='HANDOVER' and members[h['sales_id']]['active']]
    opened = {did for did,d in deals.items() if d['stage'] in salesdesk.OPEN and handovers[did]['status']=='ACCEPTED' and leads[handovers[did]['lead_id']]['permission']=='APPROVED' and members[handovers[did]['sales_id']]['active']}
    quotes = {did:p for did,p in proposals.items() if did in opened and p['state']=='APPROVED' and pending_close.get(did,{}).get('outcome')!='LOST'}
    forecast = {did:p['amount_minor'] for did,p in quotes.items() if p['valid_until']>=today.isoformat()}
    won = [d for d in deals.values() if d['stage']=='WON']
    lost = [d for d in deals.values() if d['stage']=='LOST']
    period_won = [d for d in won if in_period(d['closed_at'])]
    period_lost = [d for d in lost if in_period(d['closed_at'])]
    prev_won = [d for d in won if in_prev_period(d['closed_at'])]
    prev_lost = [d for d in lost if in_prev_period(d['closed_at'])]
    inputs = {r['lead_id']:r for r in scoped('research_input','lead_id,collected,attempts')}
    jobs = scoped('job','lead,kind,state,expires,result','lead')
    research_counts = Counter()
    for j in jobs:
        lid=j['lead']
        if j['kind']!='research':
            continue
        if lid not in inputs:
            research_counts['without_input']+=1
            continue
        if j['state']=='DONE':
            try:
                result=json.loads(j['result'] or '{}')
                if not isinstance(result,dict): result={}
            except (ValueError,TypeError):
                result={}
            if result.get('status')=='HUMAN_REVIEW_REQUIRED':
                research_counts['simulated' if result.get('model')=='SIMULATED' else 'qwen' if result.get('model')==research.MODEL else 'unverified']+=1
            elif result.get('status')=='ERROR': research_counts['error']+=1
            elif result.get('status')=='BLOCKED': research_counts['blocked']+=1
            else: research_counts['unverified']+=1
        elif leads[lid]['permission']!='BLOCKED':
            if j['state']=='RUNNING' and j['expires']<=now: research_counts['expired']+=1
            elif j['state']=='RUNNING': research_counts['running']+=1
            elif inputs[lid]['attempts']<research.MAX_ATTEMPTS: research_counts['queued']+=1
            else: research_counts['exhausted']+=1
    campaigns = [c for c in rows('campaign','source,state,expires') if (c['source']=='DEMO' if source=='SYNTHETIC' else c['source'] in research.PUBLIC_SOURCES)]
    campaign_states=Counter('EXPIRED' if c['state']=='RUNNING' and c['expires']<=now else c['state'] for c in campaigns)
    draft_expired = count(drafts.values(),lambda d:d['state']=='RUNNING' and d['expires']<=now)
    heartbeat = next(iter(rows('worker_heartbeat','mode,state,updated')),None)
    local_hour=datetime.fromtimestamp(now,w.IST).hour
    worker = {'office_hours':9<=local_hour<17,'status':'NO_HEARTBEAT','mode':None,'state':None,'updated':None,'age_seconds':None,'source_compatible':False,'qwen_compatible':False}
    if heartbeat:
        age=now-heartbeat['updated']
        status='CLOCK_SKEW' if age<0 else 'STOPPED' if heartbeat['state']=='STOPPED' else 'STALE' if age>HEARTBEAT_MAX_AGE else 'PAUSED' if heartbeat['state']=='PAUSED_OUTSIDE_HOURS' else 'RECENT_HEARTBEAT'
        compatible=heartbeat['mode'] in (('demo','local-ai') if source=='SYNTHETIC' else ('live',))
        worker.update(heartbeat,age_seconds=age,status=status,source_compatible=compatible,qwen_compatible=compatible and heartbeat['mode']!='demo')
    def first_times(records,key,stamp):
        result={}
        for r in records:
            k=r[key];t=r[stamp]
            if k not in result or t<result[k]: result[k]=t
        return list(result.values())
    # First milestones avoid counting repeat reviews or repeat handovers as new leads.
    milestones={'discovered':[i['collected'] for i in inputs.values()],
                'reviewed':first_times(reviews,'lead_id','created'),
                'accepted':first_times([dict(d,lead_id=handovers[d['id']]['lead_id']) for d in deals.values()],'lead_id','created'),
                'won':[d['closed_at'] for d in won], 'lost':[d['closed_at'] for d in lost]}
    buckets=[]
    step=1 if days==7 else 7
    for offset in range(0,days,step):
        a=first_day+timedelta(days=offset);b=min(today,a+timedelta(days=step-1))
        lo=int(datetime.combine(a,midnight.min,w.IST).timestamp())
        hi=int(datetime.combine(b+timedelta(days=1),midnight.min,w.IST).timestamp())
        buckets.append({'from':a.isoformat(),'to':b.isoformat()}|{k:sum(in_period(t) and lo<=t<hi for t in stamps) for k,stamps in milestones.items()})
    team=[]
    for mid,m in members.items():
        if m['role'] not in ('EXECUTIVE','SALES'): continue
        owned={did for did in deals if handovers[did]['sales_id']==mid}
        team.append(dict(m,assigned=count(assignments,lambda a:a['member_id']==mid),
            open_tasks=count(actionable_tasks,lambda t:t['assignee']==mid),
            overdue_tasks=count(overdue_tasks,lambda t:t['assignee']==mid),
            submitted_tasks=count(submitted_tasks,lambda t:t['assignee']==mid),
            tasks_approved=sum(tasks[tid]['assignee']==mid for tid in approved_task_ids),
            interactions=count(interactions,lambda i:i['actor']==mid),
            pending_handover=count(pending,lambda h:h['sales_id']==mid),open_deals=len(opened&owned),
            forecast_minor=sum(forecast.get(did,0) for did in owned),
            won=count(period_won,lambda d:d['id'] in owned),lost=count(period_lost,lambda d:d['id'] in owned),
            won_minor=sum(d['closed_amount_minor'] for d in period_won if d['id'] in owned)))
    overdue_assignments=count(assignments,lambda a:a['due']<today.isoformat())
    unreviewed_evidence=sum(lid not in latest and eligible(lid) for lid in evidence)
    stale_reviews=qualifications['REVIEW_REQUIRED']
    expired_quotes=count(quotes.values(),lambda p:p['valid_until']<today.isoformat())
    quote_reviews=count(proposals.values(),lambda p:p['state']=='SUBMITTED')
    late_meetings=count(meetings,lambda m:m['deal_id'] in opened and m['state']=='PLANNED' and m['due_at']<now)
    alerts=[]
    def alert(n,title,department,detail,filter=None):
        if n: alerts.append(dict(count=n,title=title,department=department,detail=detail,filter=filter))
    alert(overdue_assignments,'Overdue lead assignments','workstation','Due before today in IST.')
    alert(len(overdue_tasks),'Overdue tasks','workstation','Open or returned tasks past their due time.','OVERDUE')
    alert(late_meetings,'Overdue sales meetings','sales','Planned meetings on actionable deals.')
    alert(expired_quotes,'Expired approved quotations','sales','Excluded from open quotation value.')
    alert(research_counts['expired']+campaign_states['EXPIRED']+draft_expired,'Expired worker leases','research','Research, discovery or email work awaiting lease recovery.')
    alert(research_counts['error']+research_counts['exhausted']+research_counts['unverified']+campaign_states['ERROR'],'Research exceptions','research','Failed campaigns, analyses or unverified results; review before retry.')
    alert(draft_states['ERROR'],'Email generation errors','email','Draft preparation failed.','ERROR')
    alert(len(submitted_tasks),'Task approvals','workstation','Awaiting supervisor review.','SUBMITTED')
    alert(draft_states['SUBMITTED'],'Email content approvals','email','No email is sent by approval.','SUBMITTED')
    alert(quote_reviews,'Quotation approvals','sales','Submitted quotations require human review.')
    alert(len(pending_close),'Closing decisions','sales','Won/lost requests awaiting human review.')
    alert(len(pending),'Pending sales handovers','sales','Awaiting acceptance by assigned closer.')
    alert(qualifications['READY_FOR_HANDOVER'],'Ready for handover','qualification','Evidence-based eligibility, not automatic assignment.','READY_FOR_HANDOVER')
    alert(unreviewed_evidence+stale_reviews,'Evidence reviews','qualification','Unreviewed evidence or stale review policy.','REVIEW')
    worker_pending=research_counts['queued']+research_counts['expired']+campaign_states['QUEUED']+campaign_states['EXPIRED']+draft_states['QUEUED']+draft_expired
    if worker_pending and (worker['status']!='RECENT_HEARTBEAT' or not worker['source_compatible'] or (draft_states['QUEUED'] and not worker['qwen_compatible'])):
        alert(worker_pending,'Worker queue needs attention','research','Worker paused, stale, stopped or not in matching mode; check office hours and status.')
    infra=next(iter(rows('bridge_runtime','state,updated,last_sync,last_backup,backup_status,error')),None)
    imports=db.execute('SELECT count(*) FROM bridge_import WHERE workspace=?',(ws,)).fetchone()[0]
    fb_counts=dict(Counter(r['rating'] for r in rows('ai_feedback','rating')))
    # Workspace-wide infrastructure telemetry; independent of selected lead source/period.
    return {
        'infrastructure':{'bridge':infra,'imported_requests':imports},
        'ai_quality':fb_counts,
        'source':source,'days':days,'as_of':now,'from':first_day.isoformat(),'to':today.isoformat(),
        'funnel':{'discovered':len(leads),'reviewed':len(latest),'handed_over':len({h['lead_id'] for h in handovers.values()}),
                  'accepted':len({handovers[d]['lead_id'] for d in deals}),'won':len({handovers[d['id']]['lead_id'] for d in won})},
        'period':{k:sum(in_period(t) for t in stamps) for k,stamps in milestones.items()}|{'won_minor':sum(d['closed_amount_minor'] for d in period_won),'win_rate':len(period_won)/(len(period_won)+len(period_lost)) if period_won or period_lost else None,'interactions':len(interactions),'tasks_approved':len(approved_task_ids),'qwen_drafted':len(qwen_drafted)},
        'previous_period':{k:sum(in_prev_period(t) for t in stamps) for k,stamps in milestones.items()}|{'won_minor':sum(d['closed_amount_minor'] for d in prev_won),'lost':len(prev_lost),'won':len(prev_won)},
        'sales':{'open':len(opened),'forecast_minor':sum(forecast.values()),'valid_quotes':len(forecast),'won_minor':sum(d['closed_amount_minor'] for d in won),'won':len(won),'lost':len(lost),'cancelled':count(deals.values(),lambda d:d['stage']=='CANCELLED'),'pending':len(pending),'pending_close':len(pending_close),'quote_reviews':quote_reviews,'expired_quotes':expired_quotes,'stages':dict(Counter(d['stage'] for d in deals.values()))},
        'research':dict(research_counts),'campaigns':dict(campaign_states),'worker':worker,
        'qualification':dict(qualifications),'work':{'assigned':len(assignments),'overdue_assignments':overdue_assignments,'open_tasks':len(actionable_tasks),'overdue_tasks':len(overdue_tasks),'submitted':len(submitted_tasks)},
        'email':dict(draft_states),'outreach_enabled':False,
        'headcount':{'total':len(members),'active':count(members.values(),lambda m:m['active']),'active_roles':dict(Counter(m['role'] for m in members.values() if m['active']))},
        'team':team,'trend':buckets,'alerts':alerts
    }
