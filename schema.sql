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
