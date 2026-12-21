CREATE TABLE IF NOT EXISTS workspace (
 id TEXT PRIMARY KEY, name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lead (
 workspace TEXT NOT NULL REFERENCES workspace(id),
 id TEXT NOT NULL, name TEXT NOT NULL, source TEXT NOT NULL,
 stage TEXT NOT NULL DEFAULT 'RESEARCH' CHECK(stage IN ('RESEARCH','REVIEW','HANDOVER')),
 owner TEXT, permission TEXT NOT NULL DEFAULT 'UNKNOWN'
 CHECK(permission IN ('UNKNOWN','BLOCKED','APPROVED')),
 PRIMARY KEY(workspace,id)
);
CREATE TABLE IF NOT EXISTS job (
 workspace TEXT NOT NULL, lead TEXT NOT NULL, kind TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'QUEUED' CHECK(state IN ('QUEUED','RUNNING','DONE')),
 token TEXT, expires INTEGER, result TEXT,
 PRIMARY KEY(workspace,lead,kind),
 FOREIGN KEY(workspace,lead) REFERENCES lead(workspace,id),
 CHECK((state='RUNNING')=(token IS NOT NULL AND expires IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS member (
 workspace TEXT NOT NULL REFERENCES workspace(id),
 id TEXT NOT NULL, username TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('CEO','HR','HEAD','SUPERVISOR','EXECUTIVE','SALES')),
 salt TEXT NOT NULL, password_hash TEXT NOT NULL,
 active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
 PRIMARY KEY(workspace,id)
);
CREATE TABLE IF NOT EXISTS session (
 token_hash TEXT PRIMARY KEY, workspace TEXT NOT NULL, member_id TEXT NOT NULL,
 csrf TEXT NOT NULL, expires INTEGER NOT NULL,
 FOREIGN KEY(workspace,member_id) REFERENCES member(workspace,id)
);
CREATE TABLE IF NOT EXISTS assignment (
 workspace TEXT NOT NULL, lead_id TEXT NOT NULL, member_id TEXT NOT NULL,
 due TEXT NOT NULL, reason TEXT NOT NULL,
 PRIMARY KEY(workspace,lead_id),
 FOREIGN KEY(workspace,lead_id) REFERENCES lead(workspace,id),
 FOREIGN KEY(workspace,member_id) REFERENCES member(workspace,id)
);
CREATE TABLE IF NOT EXISTS activity (
 id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, lead_id TEXT,
 actor TEXT NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL, created INTEGER NOT NULL,
 FOREIGN KEY(workspace,actor) REFERENCES member(workspace,id),
 FOREIGN KEY(workspace,lead_id) REFERENCES lead(workspace,id)
);

-- Phase 3: campaign snapshots, evidence and worker telemetry.
CREATE TABLE IF NOT EXISTS company_profile (
 workspace TEXT PRIMARY KEY REFERENCES workspace(id),
 company TEXT NOT NULL, services TEXT NOT NULL, ideal_client TEXT NOT NULL,
 updated INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS campaign (
 workspace TEXT NOT NULL REFERENCES workspace(id), id TEXT NOT NULL,
 title TEXT NOT NULL, sector TEXT NOT NULL, region TEXT NOT NULL,
 city TEXT NOT NULL DEFAULT '',
 source TEXT NOT NULL CHECK(source IN ('DEMO','WIKIDATA','OVERPASS')),
 limit_count INTEGER NOT NULL CHECK(limit_count BETWEEN 1 AND 20),
 profile TEXT NOT NULL, created INTEGER NOT NULL,
 state TEXT NOT NULL DEFAULT 'QUEUED' CHECK(state IN ('QUEUED','RUNNING','DONE','ERROR')),
 token TEXT, expires INTEGER, attempts INTEGER NOT NULL DEFAULT 0,
 found INTEGER NOT NULL DEFAULT 0, added INTEGER NOT NULL DEFAULT 0, message TEXT NOT NULL DEFAULT '',
 PRIMARY KEY(workspace,id),
 CHECK((state='RUNNING')=(token IS NOT NULL AND expires IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS research_input (
 workspace TEXT NOT NULL, lead_id TEXT NOT NULL, campaign_id TEXT NOT NULL,
 source_url TEXT NOT NULL, evidence TEXT NOT NULL, collected INTEGER NOT NULL,
 profile TEXT NOT NULL, source TEXT NOT NULL CHECK(source IN ('DEMO','WIKIDATA','OVERPASS')),
 attempts INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(workspace,lead_id),
 FOREIGN KEY(workspace,lead_id) REFERENCES lead(workspace,id),
 FOREIGN KEY(workspace,campaign_id) REFERENCES campaign(workspace,id)
);
CREATE TABLE IF NOT EXISTS worker_heartbeat (
 workspace TEXT PRIMARY KEY REFERENCES workspace(id), mode TEXT NOT NULL,
 state TEXT NOT NULL, updated INTEGER NOT NULL
);

-- Phase 4: immutable evidence submissions, reviewed qualification and handover history.
CREATE TABLE IF NOT EXISTS qualification_policy (
 workspace TEXT PRIMARY KEY REFERENCES workspace(id),
 version INTEGER NOT NULL CHECK(version>=1), weights TEXT NOT NULL,
 threshold INTEGER NOT NULL CHECK(threshold BETWEEN 50 AND 100)
);
CREATE TABLE IF NOT EXISTS lead_evidence (
 workspace TEXT NOT NULL, id TEXT NOT NULL, lead_id TEXT NOT NULL,
 signal TEXT NOT NULL CHECK(signal IN ('FIT','OBSERVED_GAP','NEED','ENGAGEMENT','AUTHORITY','BUDGET','TIMELINE','PERMISSION','OPT_OUT')),
 origin TEXT NOT NULL CHECK(origin IN ('PUBLIC_WEBSITE','PUBLIC_DIRECTORY','PROSPECT_COMMUNICATION','RESEARCH_NOTE','SYNTHETIC')),
 source_ref TEXT NOT NULL, excerpt TEXT NOT NULL,
 actor TEXT NOT NULL, created INTEGER NOT NULL,
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,lead_id) REFERENCES lead(workspace,id),
 FOREIGN KEY(workspace,actor) REFERENCES member(workspace,id)
);
CREATE TABLE IF NOT EXISTS qualification_review (
 workspace TEXT NOT NULL, id TEXT NOT NULL, lead_id TEXT NOT NULL,
 reviewer TEXT NOT NULL, created INTEGER NOT NULL, policy_version INTEGER NOT NULL,
 weights TEXT NOT NULL, threshold INTEGER NOT NULL, references_json TEXT NOT NULL,
 score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100), note TEXT NOT NULL,
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,lead_id) REFERENCES lead(workspace,id),
 FOREIGN KEY(workspace,reviewer) REFERENCES member(workspace,id)
);
CREATE TABLE IF NOT EXISTS sales_handover (
 workspace TEXT NOT NULL, id TEXT NOT NULL, lead_id TEXT NOT NULL,
 review_id TEXT NOT NULL, sales_id TEXT NOT NULL, approved_by TEXT NOT NULL,
 approved_at INTEGER NOT NULL, note TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('PENDING','ACCEPTED','RETURNED','CANCELLED')),
 updated_at INTEGER NOT NULL, resolution TEXT NOT NULL DEFAULT '',
 superseded_by_cycle INTEGER NOT NULL DEFAULT 0 CHECK(superseded_by_cycle IN (0,1)),
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,lead_id) REFERENCES lead(workspace,id),
 FOREIGN KEY(workspace,review_id) REFERENCES qualification_review(workspace,id),
 FOREIGN KEY(workspace,sales_id) REFERENCES member(workspace,id),
 FOREIGN KEY(workspace,approved_by) REFERENCES member(workspace,id)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_handover ON sales_handover(workspace,lead_id)
 WHERE status IN ('PENDING','ACCEPTED') AND superseded_by_cycle=0;
CREATE INDEX IF NOT EXISTS evidence_by_lead ON lead_evidence(workspace,lead_id);
CREATE INDEX IF NOT EXISTS review_by_lead ON qualification_review(workspace,lead_id);

-- Phase 5: task calendar, supervisor review and redacted interaction ledger.
CREATE TABLE IF NOT EXISTS work_task (
 workspace TEXT NOT NULL, id TEXT NOT NULL, lead_id TEXT NOT NULL,
 assignee TEXT NOT NULL, created_by TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('RESEARCH','INTERNAL_REVIEW','FOLLOW_UP')),
 title TEXT NOT NULL, details TEXT NOT NULL,
 due_at INTEGER NOT NULL, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('OPEN','SUBMITTED','RETURNED','APPROVED','CANCELLED')),
 last_actor TEXT, last_note TEXT NOT NULL,
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,lead_id) REFERENCES lead(workspace,id),
 FOREIGN KEY(workspace,assignee) REFERENCES member(workspace,id),
 FOREIGN KEY(workspace,created_by) REFERENCES member(workspace,id),
 FOREIGN KEY(workspace,last_actor) REFERENCES member(workspace,id)
);
CREATE TABLE IF NOT EXISTS task_event (
 id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, task_id TEXT NOT NULL,
 event TEXT NOT NULL, actor TEXT, note TEXT NOT NULL, due_at INTEGER NOT NULL,
 created_at INTEGER NOT NULL,
 FOREIGN KEY(workspace,task_id) REFERENCES work_task(workspace,id),
 FOREIGN KEY(workspace,actor) REFERENCES member(workspace,id)
);
CREATE TABLE IF NOT EXISTS interaction (
 workspace TEXT NOT NULL, id TEXT NOT NULL, lead_id TEXT NOT NULL, actor TEXT NOT NULL,
 channel TEXT NOT NULL CHECK(channel IN ('RESEARCH','PHONE','EMAIL','MEETING','OTHER')),
 direction TEXT NOT NULL CHECK(direction IN ('INTERNAL','INBOUND','OUTBOUND')),
 outcome TEXT NOT NULL CHECK(outcome IN ('RESEARCH_UPDATE','CONNECTED','NO_RESPONSE','NEXT_STEP_REQUESTED','NOT_INTERESTED','OPT_OUT')),
 happened_at INTEGER NOT NULL, created_at INTEGER NOT NULL, note TEXT NOT NULL,
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,lead_id) REFERENCES lead(workspace,id),
 FOREIGN KEY(workspace,actor) REFERENCES member(workspace,id)
);
CREATE INDEX IF NOT EXISTS task_assignee_due ON work_task(workspace,assignee,state,due_at);
CREATE INDEX IF NOT EXISTS interaction_lead ON interaction(workspace,lead_id,happened_at);
CREATE TRIGGER IF NOT EXISTS task_created_event AFTER INSERT ON work_task
BEGIN
 INSERT INTO task_event(workspace,task_id,event,actor,note,due_at,created_at)
 VALUES(NEW.workspace,NEW.id,'CREATED',NEW.last_actor,NEW.last_note,NEW.due_at,NEW.updated_at);
END;
CREATE TRIGGER IF NOT EXISTS task_state_event AFTER UPDATE OF state ON work_task
WHEN NEW.state<>OLD.state
BEGIN
 INSERT INTO task_event(workspace,task_id,event,actor,note,due_at,created_at)
 VALUES(NEW.workspace,NEW.id,NEW.state,NEW.last_actor,NEW.last_note,NEW.due_at,NEW.updated_at);
END;
CREATE TRIGGER IF NOT EXISTS task_reschedule_event AFTER UPDATE OF due_at ON work_task
WHEN NEW.due_at<>OLD.due_at
BEGIN
 INSERT INTO task_event(workspace,task_id,event,actor,note,due_at,created_at)
 VALUES(NEW.workspace,NEW.id,'RESCHEDULED',NEW.last_actor,NEW.last_note,NEW.due_at,NEW.updated_at);
END;
-- Central lifecycle guards apply to every existing mutation path, including Phase 4.
CREATE TRIGGER IF NOT EXISTS task_assignment_deleted AFTER DELETE ON assignment
BEGIN
 UPDATE work_task SET state='CANCELLED',last_actor=NULL,last_note='Research assignment ended',updated_at=unixepoch()
 WHERE workspace=OLD.workspace AND lead_id=OLD.lead_id AND assignee=OLD.member_id AND state IN ('OPEN','RETURNED','SUBMITTED');
END;
CREATE TRIGGER IF NOT EXISTS task_assignment_changed AFTER UPDATE OF member_id ON assignment
WHEN NEW.member_id<>OLD.member_id
BEGIN
 UPDATE work_task SET state='CANCELLED',last_actor=NULL,last_note='Lead reassigned',updated_at=unixepoch()
 WHERE workspace=OLD.workspace AND lead_id=OLD.lead_id AND assignee=OLD.member_id AND state IN ('OPEN','RETURNED','SUBMITTED');
END;
CREATE TRIGGER IF NOT EXISTS task_lead_restricted AFTER UPDATE OF permission,stage ON lead
WHEN NEW.permission='BLOCKED' OR NEW.stage='HANDOVER'
BEGIN
 UPDATE work_task SET state='CANCELLED',last_actor=NULL,
 last_note=CASE WHEN NEW.permission='BLOCKED' THEN 'Do not contact' ELSE 'Lead handed to sales' END,updated_at=unixepoch()
 WHERE workspace=NEW.workspace AND lead_id=NEW.id AND state IN ('OPEN','RETURNED','SUBMITTED');
END;
CREATE TRIGGER IF NOT EXISTS task_permission_withdrawn AFTER UPDATE OF permission ON lead
WHEN OLD.permission='APPROVED' AND NEW.permission='UNKNOWN'
BEGIN
 UPDATE work_task SET state='CANCELLED',last_actor=NULL,last_note='Contact permission requires fresh review',updated_at=unixepoch()
 WHERE workspace=NEW.workspace AND lead_id=NEW.id AND kind='FOLLOW_UP' AND state IN ('OPEN','RETURNED','SUBMITTED');
END;

-- Phase 6: email preparation only. No recipient addresses, delivery queue or credentials.
CREATE TABLE IF NOT EXISTS email_campaign (
 workspace TEXT NOT NULL REFERENCES workspace(id), id TEXT NOT NULL,
 title TEXT NOT NULL, company TEXT NOT NULL, service TEXT NOT NULL, template TEXT NOT NULL
 CHECK(template IN ('INTRO','FOLLOW_UP','DISCUSSION')),
 created_by TEXT NOT NULL, created INTEGER NOT NULL,
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,created_by) REFERENCES member(workspace,id),
 UNIQUE(workspace,title)
);
CREATE TABLE IF NOT EXISTS email_draft (
 workspace TEXT NOT NULL, id TEXT NOT NULL, campaign_id TEXT NOT NULL, lead_id TEXT NOT NULL,
 assignee TEXT NOT NULL, created_by TEXT NOT NULL, source TEXT NOT NULL, context TEXT NOT NULL,
 mode TEXT NOT NULL CHECK(mode IN ('TEMPLATE','QWEN')), state TEXT NOT NULL
 CHECK(state IN ('QUEUED','RUNNING','DRAFT','SUBMITTED','RETURNED','APPROVED','ERROR','CANCELLED')),
 subject TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '',
 revision INTEGER NOT NULL DEFAULT 0, token TEXT, expires INTEGER, attempts INTEGER NOT NULL DEFAULT 0,
 created INTEGER NOT NULL, updated INTEGER NOT NULL, last_actor TEXT, last_note TEXT NOT NULL,
 followup_task TEXT,
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,campaign_id) REFERENCES email_campaign(workspace,id),
 FOREIGN KEY(workspace,lead_id) REFERENCES lead(workspace,id),
 FOREIGN KEY(workspace,assignee) REFERENCES member(workspace,id),
 FOREIGN KEY(workspace,created_by) REFERENCES member(workspace,id),
 FOREIGN KEY(workspace,last_actor) REFERENCES member(workspace,id),
 FOREIGN KEY(workspace,followup_task) REFERENCES work_task(workspace,id),
 CHECK((state='RUNNING')=(token IS NOT NULL AND expires IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS email_one_active ON email_draft(workspace,campaign_id,lead_id)
 WHERE state!='CANCELLED';
CREATE INDEX IF NOT EXISTS email_queue ON email_draft(workspace,state,source,created);
CREATE TABLE IF NOT EXISTS email_event (
 id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, draft_id TEXT NOT NULL,
 event TEXT NOT NULL, actor TEXT, note TEXT NOT NULL, revision INTEGER NOT NULL,
 subject TEXT NOT NULL, body TEXT NOT NULL, created INTEGER NOT NULL,
 FOREIGN KEY(workspace,draft_id) REFERENCES email_draft(workspace,id),
 FOREIGN KEY(workspace,actor) REFERENCES member(workspace,id)
);
CREATE TABLE IF NOT EXISTS email_reply (
 workspace TEXT NOT NULL, id TEXT NOT NULL, draft_id TEXT NOT NULL, interaction_id TEXT NOT NULL,
 classification TEXT NOT NULL CHECK(classification IN ('INTERESTED','QUESTION','NOT_INTERESTED','OTHER','OPT_OUT','UNCERTAIN')),
 PRIMARY KEY(workspace,id), UNIQUE(workspace,interaction_id),
 FOREIGN KEY(workspace,draft_id) REFERENCES email_draft(workspace,id),
 FOREIGN KEY(workspace,interaction_id) REFERENCES interaction(workspace,id)
);
CREATE TRIGGER IF NOT EXISTS email_created_event AFTER INSERT ON email_draft
BEGIN
 INSERT INTO email_event(workspace,draft_id,event,actor,note,revision,subject,body,created)
 VALUES(NEW.workspace,NEW.id,'CREATED',NEW.last_actor,NEW.last_note,NEW.revision,NEW.subject,NEW.body,NEW.updated);
END;
CREATE TRIGGER IF NOT EXISTS email_change_event AFTER UPDATE ON email_draft
WHEN OLD.state<>NEW.state OR OLD.revision<>NEW.revision OR OLD.followup_task IS NOT NEW.followup_task
BEGIN
 INSERT INTO email_event(workspace,draft_id,event,actor,note,revision,subject,body,created)
 VALUES(NEW.workspace,NEW.id,CASE WHEN OLD.state<>NEW.state THEN NEW.state WHEN OLD.revision<>NEW.revision THEN 'EDITED' ELSE 'FOLLOW_UP_PLANNED' END,
 NEW.last_actor,NEW.last_note,NEW.revision,NEW.subject,NEW.body,NEW.updated);
END;
CREATE TRIGGER IF NOT EXISTS email_assignment_deleted AFTER DELETE ON assignment
BEGIN
 UPDATE email_draft SET state='CANCELLED',token=NULL,expires=NULL,last_actor=NULL,last_note='Assignment ended',updated=unixepoch()
 WHERE workspace=OLD.workspace AND lead_id=OLD.lead_id AND assignee=OLD.member_id AND state!='CANCELLED';
END;
CREATE TRIGGER IF NOT EXISTS email_assignment_changed AFTER UPDATE OF member_id ON assignment
WHEN NEW.member_id<>OLD.member_id
BEGIN
 UPDATE email_draft SET state='CANCELLED',token=NULL,expires=NULL,last_actor=NULL,last_note='Assignment changed',updated=unixepoch()
 WHERE workspace=OLD.workspace AND lead_id=OLD.lead_id AND assignee=OLD.member_id AND state!='CANCELLED';
END;
CREATE TRIGGER IF NOT EXISTS email_lead_restricted AFTER UPDATE OF permission,stage ON lead
WHEN NEW.permission='BLOCKED' OR NEW.stage='HANDOVER' OR (OLD.permission='APPROVED' AND NEW.permission='UNKNOWN')
BEGIN
 UPDATE email_draft SET state='CANCELLED',token=NULL,expires=NULL,last_actor=NULL,last_note='Lead restriction or permission review changed',updated=unixepoch()
 WHERE workspace=NEW.workspace AND lead_id=NEW.id AND state!='CANCELLED';
END;
CREATE TRIGGER IF NOT EXISTS email_cancel_followup AFTER UPDATE OF state ON email_draft
WHEN NEW.state='CANCELLED' AND OLD.state!='CANCELLED' AND NEW.followup_task IS NOT NULL
BEGIN
 UPDATE work_task SET state='CANCELLED',last_actor=NULL,last_note='Email plan cancelled',updated_at=unixepoch()
 WHERE workspace=NEW.workspace AND id=NEW.followup_task AND state IN ('OPEN','RETURNED','SUBMITTED');
END;
-- New qualification rubric versions invalidate previously approved email plans.
CREATE TRIGGER IF NOT EXISTS email_policy_inserted AFTER INSERT ON qualification_policy
BEGIN
 UPDATE email_draft SET state='CANCELLED',token=NULL,expires=NULL,last_actor=NULL,last_note='Qualification policy changed',updated=unixepoch()
 WHERE workspace=NEW.workspace AND state='APPROVED';
END;
CREATE TRIGGER IF NOT EXISTS email_policy_changed AFTER UPDATE OF version ON qualification_policy
WHEN NEW.version<>OLD.version
BEGIN
 UPDATE email_draft SET state='CANCELLED',token=NULL,expires=NULL,last_actor=NULL,last_note='Qualification policy changed',updated=unixepoch()
 WHERE workspace=NEW.workspace AND state='APPROVED';
END;

-- Phase 7: accepted handover -> one deal, redacted requirements, plans and commercial records.
CREATE TABLE IF NOT EXISTS sales_deal (
 workspace TEXT NOT NULL, id TEXT NOT NULL,
 stage TEXT NOT NULL CHECK(stage IN ('DISCOVERY','PROPOSAL','NEGOTIATION','WON','LOST','CANCELLED')),
 created INTEGER NOT NULL, updated INTEGER NOT NULL,
 closed_amount_minor INTEGER NOT NULL DEFAULT 0 CHECK(closed_amount_minor>=0),
 closed_at INTEGER, close_note TEXT NOT NULL DEFAULT '',
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,id) REFERENCES sales_handover(workspace,id)
);
CREATE TABLE IF NOT EXISTS deal_event (
 id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, deal_id TEXT NOT NULL, event TEXT NOT NULL,
 actor TEXT, note TEXT NOT NULL, source_ref TEXT NOT NULL DEFAULT '', created INTEGER NOT NULL,
 FOREIGN KEY(workspace,deal_id) REFERENCES sales_deal(workspace,id),
 FOREIGN KEY(workspace,actor) REFERENCES member(workspace,id)
);
CREATE TABLE IF NOT EXISTS sales_requirement (
 workspace TEXT NOT NULL, id TEXT NOT NULL, deal_id TEXT NOT NULL, kind TEXT NOT NULL
 CHECK(kind IN ('CONFIRMED','QUESTION')), detail TEXT NOT NULL, source_ref TEXT NOT NULL,
 actor TEXT NOT NULL, created INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,deal_id) REFERENCES sales_deal(workspace,id),
 FOREIGN KEY(workspace,actor) REFERENCES member(workspace,id)
);
CREATE TABLE IF NOT EXISTS sales_meeting (
 workspace TEXT NOT NULL, id TEXT NOT NULL, deal_id TEXT NOT NULL, kind TEXT NOT NULL
 CHECK(kind IN ('DISCOVERY','DEMO','PROPOSAL_REVIEW','NEGOTIATION')),
 due_at INTEGER NOT NULL, duration INTEGER NOT NULL CHECK(duration BETWEEN 10 AND 180),
 agenda TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('PLANNED','COMPLETED','CANCELLED')),
 actor TEXT NOT NULL, created INTEGER NOT NULL, updated INTEGER NOT NULL, resolution TEXT NOT NULL DEFAULT '',
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,deal_id) REFERENCES sales_deal(workspace,id),
 FOREIGN KEY(workspace,actor) REFERENCES member(workspace,id)
);
CREATE TABLE IF NOT EXISTS sales_proposal (
 workspace TEXT NOT NULL, id TEXT NOT NULL, deal_id TEXT NOT NULL,
 version INTEGER NOT NULL CHECK(version>=1), amount_minor INTEGER NOT NULL CHECK(amount_minor BETWEEN 1 AND 1000000000000),
 valid_until TEXT NOT NULL, title TEXT NOT NULL, scope TEXT NOT NULL, terms TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('DRAFT','SUBMITTED','APPROVED','RETURNED','SUPERSEDED','CANCELLED','ACCEPTED')),
 actor TEXT NOT NULL, created INTEGER NOT NULL, updated INTEGER NOT NULL, review_note TEXT NOT NULL DEFAULT '',
 PRIMARY KEY(workspace,id), UNIQUE(workspace,deal_id,version),
 FOREIGN KEY(workspace,deal_id) REFERENCES sales_deal(workspace,id),
 FOREIGN KEY(workspace,actor) REFERENCES member(workspace,id)
);
CREATE UNIQUE INDEX IF NOT EXISTS sales_current_proposal ON sales_proposal(workspace,deal_id)
 WHERE state IN ('DRAFT','SUBMITTED','APPROVED','RETURNED','ACCEPTED');
CREATE TABLE IF NOT EXISTS sales_close_request (
 workspace TEXT NOT NULL, id TEXT NOT NULL, deal_id TEXT NOT NULL, outcome TEXT NOT NULL CHECK(outcome IN ('WON','LOST')),
 proposal_id TEXT, amount_minor INTEGER NOT NULL CHECK(amount_minor>=0),
 reason TEXT NOT NULL, source_ref TEXT NOT NULL, note TEXT NOT NULL,
 actor TEXT NOT NULL, created INTEGER NOT NULL, state TEXT NOT NULL CHECK(state IN ('PENDING','APPROVED','RETURNED','CANCELLED')),
 reviewed_by TEXT, updated INTEGER NOT NULL, review_note TEXT NOT NULL DEFAULT '',
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,deal_id) REFERENCES sales_deal(workspace,id),
 FOREIGN KEY(workspace,proposal_id) REFERENCES sales_proposal(workspace,id),
 FOREIGN KEY(workspace,actor) REFERENCES member(workspace,id),
 FOREIGN KEY(workspace,reviewed_by) REFERENCES member(workspace,id)
);
CREATE UNIQUE INDEX IF NOT EXISTS sales_one_pending_close ON sales_close_request(workspace,deal_id)
 WHERE state='PENDING';
CREATE INDEX IF NOT EXISTS sales_event_deal ON deal_event(workspace,deal_id,id);
CREATE INDEX IF NOT EXISTS sales_requirement_deal ON sales_requirement(workspace,deal_id,active);
CREATE INDEX IF NOT EXISTS sales_meeting_due ON sales_meeting(workspace,deal_id,state,due_at);
CREATE TRIGGER IF NOT EXISTS sales_deal_created AFTER INSERT ON sales_deal
BEGIN
 INSERT INTO deal_event(workspace,deal_id,event,actor,note,created)
 VALUES(NEW.workspace,NEW.id,'DEAL_CREATED',NULL,'Accepted handover opened as sales deal',NEW.created);
END;
CREATE TRIGGER IF NOT EXISTS sales_accepted_deal AFTER UPDATE OF status ON sales_handover
WHEN NEW.status='ACCEPTED' AND OLD.status='PENDING'
BEGIN
 INSERT OR IGNORE INTO sales_deal(workspace,id,stage,created,updated)
 VALUES(NEW.workspace,NEW.id,'DISCOVERY',NEW.updated_at,NEW.updated_at);
END;
-- Upgrade accepted handovers from earlier phases, without duplicating existing deals.
INSERT OR IGNORE INTO sales_deal(workspace,id,stage,created,updated)
 SELECT h.workspace,h.id,'DISCOVERY',h.updated_at,h.updated_at FROM sales_handover h
 JOIN lead l ON l.workspace=h.workspace AND l.id=h.lead_id
 WHERE h.status='ACCEPTED' AND l.stage='HANDOVER' AND l.permission='APPROVED';
CREATE TRIGGER IF NOT EXISTS sales_handover_ended AFTER UPDATE OF status ON sales_handover
WHEN NEW.status IN ('RETURNED','CANCELLED') AND OLD.status IN ('PENDING','ACCEPTED')
BEGIN
 UPDATE sales_deal SET stage='CANCELLED',updated=NEW.updated_at,close_note=NEW.resolution
 WHERE workspace=NEW.workspace AND id=NEW.id AND stage IN ('DISCOVERY','PROPOSAL','NEGOTIATION');
END;
CREATE TRIGGER IF NOT EXISTS sales_deal_ended AFTER UPDATE OF stage ON sales_deal
WHEN NEW.stage IN ('WON','LOST','CANCELLED') AND OLD.stage IN ('DISCOVERY','PROPOSAL','NEGOTIATION')
BEGIN
 UPDATE sales_meeting SET state='CANCELLED',updated=NEW.updated,resolution='Deal no longer active'
 WHERE workspace=NEW.workspace AND deal_id=NEW.id AND state='PLANNED';
 UPDATE sales_proposal SET state='CANCELLED',updated=NEW.updated,review_note='Deal no longer active'
 WHERE workspace=NEW.workspace AND deal_id=NEW.id AND state IN ('DRAFT','SUBMITTED','APPROVED','RETURNED');
 UPDATE sales_close_request SET state='CANCELLED',updated=NEW.updated,review_note='Deal no longer active'
 WHERE workspace=NEW.workspace AND deal_id=NEW.id AND state='PENDING';
 INSERT INTO deal_event(workspace,deal_id,event,actor,note,created)
 VALUES(NEW.workspace,NEW.id,'DEAL_'||NEW.stage,NULL,NEW.close_note,NEW.updated);
END;

-- Phase 9: local idempotent receipt of cloud requests and non-secret infrastructure status.
CREATE TABLE IF NOT EXISTS bridge_import (
 workspace TEXT NOT NULL REFERENCES workspace(id), request_id TEXT NOT NULL,
 campaign_id TEXT NOT NULL, sector TEXT NOT NULL, limit_count INTEGER NOT NULL,
 imported_at INTEGER NOT NULL,
 PRIMARY KEY(workspace,request_id),
 UNIQUE(workspace,campaign_id),
 FOREIGN KEY(workspace,campaign_id) REFERENCES campaign(workspace,id)
);
CREATE TABLE IF NOT EXISTS bridge_runtime (
 workspace TEXT PRIMARY KEY REFERENCES workspace(id),
 state TEXT NOT NULL CHECK(state IN ('READY','PAUSED','OFFLINE','STOPPED')),
 updated INTEGER NOT NULL,
 last_sync INTEGER,
 last_backup INTEGER,
 backup_status TEXT NOT NULL DEFAULT 'NOT_RUN' CHECK(backup_status IN ('NOT_RUN','OK','ERROR')),
 error TEXT NOT NULL DEFAULT '' CHECK(error IN ('','UNAVAILABLE','AUTH','INVALID','CONFLICT'))
);

-- Phase 10B: workspace governance policy and database-level ledger immutability.
CREATE TABLE IF NOT EXISTS workspace_policy (
 workspace TEXT PRIMARY KEY REFERENCES workspace(id),
 require_two_person INTEGER NOT NULL DEFAULT 0 CHECK(require_two_person IN (0,1)),
 idle_timeout INTEGER NOT NULL DEFAULT 7200 CHECK(idle_timeout BETWEEN 300 AND 28800),
 updated INTEGER NOT NULL
);
CREATE TRIGGER IF NOT EXISTS activity_immutable_u BEFORE UPDATE ON activity
BEGIN SELECT RAISE(ABORT,'Immutable audit ledger'); END;
CREATE TRIGGER IF NOT EXISTS activity_immutable_d BEFORE DELETE ON activity
BEGIN SELECT RAISE(ABORT,'Immutable audit ledger'); END;
CREATE TRIGGER IF NOT EXISTS evidence_immutable_u BEFORE UPDATE ON lead_evidence
BEGIN SELECT RAISE(ABORT,'Immutable evidence ledger'); END;
CREATE TRIGGER IF NOT EXISTS evidence_immutable_d BEFORE DELETE ON lead_evidence
BEGIN SELECT RAISE(ABORT,'Immutable evidence ledger'); END;
CREATE TRIGGER IF NOT EXISTS review_immutable_u BEFORE UPDATE ON qualification_review
BEGIN SELECT RAISE(ABORT,'Immutable review ledger'); END;
CREATE TRIGGER IF NOT EXISTS review_immutable_d BEFORE DELETE ON qualification_review
BEGIN SELECT RAISE(ABORT,'Immutable review ledger'); END;
CREATE TRIGGER IF NOT EXISTS task_event_immutable_u BEFORE UPDATE ON task_event
BEGIN SELECT RAISE(ABORT,'Immutable task event ledger'); END;
CREATE TRIGGER IF NOT EXISTS task_event_immutable_d BEFORE DELETE ON task_event
BEGIN SELECT RAISE(ABORT,'Immutable task event ledger'); END;
CREATE TRIGGER IF NOT EXISTS email_event_immutable_u BEFORE UPDATE ON email_event
BEGIN SELECT RAISE(ABORT,'Immutable email event ledger'); END;
CREATE TRIGGER IF NOT EXISTS email_event_immutable_d BEFORE DELETE ON email_event
BEGIN SELECT RAISE(ABORT,'Immutable email event ledger'); END;
CREATE TRIGGER IF NOT EXISTS deal_event_immutable_u BEFORE UPDATE ON deal_event
BEGIN SELECT RAISE(ABORT,'Immutable deal event ledger'); END;
CREATE TRIGGER IF NOT EXISTS deal_event_immutable_d BEFORE DELETE ON deal_event
BEGIN SELECT RAISE(ABORT,'Immutable deal event ledger'); END;

-- Phase 10C: performance indexes for joins, scoping and queue polling.
CREATE INDEX IF NOT EXISTS activity_by_ws_id ON activity(workspace,id DESC);
CREATE INDEX IF NOT EXISTS activity_by_lead ON activity(workspace,lead_id,id DESC);
CREATE INDEX IF NOT EXISTS campaign_queue_idx ON campaign(workspace,source,state);
CREATE INDEX IF NOT EXISTS handover_by_sales ON sales_handover(workspace,sales_id,status);
CREATE INDEX IF NOT EXISTS task_by_lead ON work_task(workspace,lead_id,state);
CREATE INDEX IF NOT EXISTS email_event_by_draft ON email_event(workspace,draft_id,id DESC);
CREATE INDEX IF NOT EXISTS review_by_lead_created ON qualification_review(workspace,lead_id,created);
CREATE INDEX IF NOT EXISTS job_by_ws_kind_state ON job(workspace,kind,state);

-- Phase 10D: local operator feedback for empirical Qwen3:4b quality benchmarking.
CREATE TABLE IF NOT EXISTS ai_feedback (
 workspace TEXT NOT NULL REFERENCES workspace(id),
 id TEXT NOT NULL,
 target_kind TEXT NOT NULL CHECK(target_kind IN ('RESEARCH','EMAIL_DRAFT')),
 target_id TEXT NOT NULL,
 rating TEXT NOT NULL CHECK(rating IN ('USEFUL','NEEDS_EDIT','INACCURATE')),
 note TEXT NOT NULL DEFAULT '',
 actor TEXT NOT NULL,
 created INTEGER NOT NULL,
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,actor) REFERENCES member(workspace,id)
);
CREATE INDEX IF NOT EXISTS ai_feedback_by_ws ON ai_feedback(workspace,target_kind,rating);
CREATE TRIGGER IF NOT EXISTS ai_feedback_immutable_u BEFORE UPDATE ON ai_feedback
BEGIN SELECT RAISE(ABORT,'Immutable AI feedback ledger'); END;
CREATE TRIGGER IF NOT EXISTS ai_feedback_immutable_d BEFORE DELETE ON ai_feedback
BEGIN SELECT RAISE(ABORT,'Immutable AI feedback ledger'); END;

-- Phase 12A: explicit renewal / repeat-opportunity cycles after terminal WON/LOST deals.
CREATE TABLE IF NOT EXISTS opportunity_cycle (
 workspace TEXT NOT NULL, id TEXT NOT NULL, lead_id TEXT NOT NULL,
 prior_deal_id TEXT NOT NULL, reason TEXT NOT NULL,
 opened_by TEXT NOT NULL, opened_at INTEGER NOT NULL,
 consumed_handover_id TEXT,
 PRIMARY KEY(workspace,id),
 FOREIGN KEY(workspace,lead_id) REFERENCES lead(workspace,id),
 FOREIGN KEY(workspace,prior_deal_id) REFERENCES sales_deal(workspace,id),
 FOREIGN KEY(workspace,opened_by) REFERENCES member(workspace,id)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_opportunity_cycle ON opportunity_cycle(workspace,lead_id)
 WHERE consumed_handover_id IS NULL;
