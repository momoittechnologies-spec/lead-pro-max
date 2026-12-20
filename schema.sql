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
