CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('analyst', 'reviewer')),
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS workspace_codes (
    code_hash TEXT PRIMARY KEY,
    session_hash TEXT NOT NULL REFERENCES sessions(token_hash) ON DELETE CASCADE,
    redirect_uri TEXT NOT NULL,
    state_hash TEXT NOT NULL,
    challenge TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS workspace_codes_session ON workspace_codes(session_hash);
CREATE TABLE IF NOT EXISTS workspace_tokens (
    token_hash TEXT PRIMARY KEY,
    session_hash TEXT NOT NULL REFERENCES sessions(token_hash) ON DELETE CASCADE,
    origin TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS workspace_tokens_session ON workspace_tokens(session_hash);
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);
CREATE TABLE IF NOT EXISTS members (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK(role IN ('analyst', 'reviewer')),
    PRIMARY KEY(project_id, user_id)
);
CREATE INDEX IF NOT EXISTS members_by_user ON members(user_id, project_id);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    request_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    user_id TEXT,
    project_id TEXT,
    result TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS audit_request ON audit_events(request_id);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    page_count INTEGER NOT NULL,
    byte_count INTEGER NOT NULL,
    original BLOB NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE(project_id, sha256)
);
CREATE TABLE IF NOT EXISTS document_pages (
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page INTEGER NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY(document_id, page)
);
CREATE TABLE IF NOT EXISTS evidence_chunks (
    id TEXT NOT NULL UNIQUE,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    page INTEGER NOT NULL,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_by_document ON evidence_chunks(document_id, page);
CREATE VIRTUAL TABLE IF NOT EXISTS evidence_fts USING fts5(tokens);
CREATE TABLE IF NOT EXISTS artifacts (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), kind TEXT NOT NULL, scope TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK(status IN ('running','failed','complete')), model TEXT NOT NULL, request_id TEXT NOT NULL,
    content TEXT, error TEXT, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS artifacts_scope ON artifacts(project_id,kind,scope,status);
CREATE TABLE IF NOT EXISTS graph_progress (
    request_id TEXT PRIMARY KEY, completed INTEGER NOT NULL, total INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS model_calls (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), run_id TEXT,
    purpose TEXT NOT NULL, model TEXT NOT NULL, request_id TEXT NOT NULL, result TEXT NOT NULL,
    elapsed_ms INTEGER NOT NULL, tokens INTEGER NOT NULL, provider_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS calls_scope ON model_calls(project_id,run_id,purpose);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), environment_id TEXT NOT NULL REFERENCES artifacts(id),
    idempotency_key TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','running','completed','failed')),
    rounds INTEGER NOT NULL, total_steps INTEGER NOT NULL, completed_steps INTEGER NOT NULL DEFAULT 0, error TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), error_code TEXT,
    UNIQUE(project_id,idempotency_key)
);
CREATE INDEX IF NOT EXISTS runs_project_date ON runs(project_id,created_at);
CREATE TABLE IF NOT EXISTS jobs (
    run_id TEXT PRIMARY KEY REFERENCES runs(id), status TEXT NOT NULL DEFAULT 'queued', lease_owner TEXT,
    lease_until REAL NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS jobs_available ON jobs(status,lease_until);
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,run_id TEXT NOT NULL REFERENCES runs(id),ordinal INTEGER NOT NULL,
    platform TEXT NOT NULL,round INTEGER NOT NULL,role_id TEXT NOT NULL,category TEXT NOT NULL,kind TEXT NOT NULL,
    text TEXT NOT NULL,parent_id TEXT REFERENCES events(id),source_id TEXT NOT NULL,
    visible_ids TEXT NOT NULL,memory_ids TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),UNIQUE(run_id,ordinal)
);
CREATE INDEX IF NOT EXISTS events_channel ON events(run_id,platform,ordinal);
CREATE INDEX IF NOT EXISTS events_actor ON events(run_id,role_id,ordinal);

CREATE TABLE IF NOT EXISTS project_skills (
    project_id TEXT NOT NULL REFERENCES projects(id), skill_id TEXT NOT NULL, enabled INTEGER NOT NULL,
    PRIMARY KEY(project_id,skill_id)
);
CREATE TABLE IF NOT EXISTS research_traces (
    id INTEGER PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), run_id TEXT NOT NULL REFERENCES runs(id),
    user_id TEXT NOT NULL REFERENCES users(id), request_id TEXT NOT NULL, operation TEXT NOT NULL, tool TEXT NOT NULL,
    result TEXT NOT NULL, item_count INTEGER NOT NULL, elapsed_ms INTEGER NOT NULL, skill_version TEXT NOT NULL,
    server_version TEXT NOT NULL, protocol_version TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS research_by_request ON research_traces(project_id,run_id,request_id);
CREATE TABLE IF NOT EXISTS report_progress (
    request_id TEXT PRIMARY KEY, phase TEXT NOT NULL, completed INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dialogues (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), run_id TEXT NOT NULL REFERENCES runs(id),
    user_id TEXT NOT NULL REFERENCES users(id), kind TEXT NOT NULL CHECK(kind IN ('report','interview','survey')),
    question TEXT NOT NULL, model TEXT NOT NULL, skill_version TEXT NOT NULL, report_version TEXT,
    request_id TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS dialogues_scope ON dialogues(project_id,run_id);
CREATE TABLE IF NOT EXISTS dialogue_answers (
    id TEXT PRIMARY KEY, dialogue_id TEXT NOT NULL REFERENCES dialogues(id), role_id TEXT, label TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','answered','insufficient','failed')), text TEXT NOT NULL DEFAULT '',
    references_json TEXT NOT NULL DEFAULT '[]', error_code TEXT, trace_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS demo_visitors (
    token_hash TEXT PRIMARY KEY,
    project_id TEXT UNIQUE REFERENCES projects(id),
    analyst_id TEXT UNIQUE REFERENCES users(id),
    reviewer_id TEXT UNIQUE REFERENCES users(id),
    run_id TEXT UNIQUE REFERENCES runs(id)
);
CREATE TABLE IF NOT EXISTS demo_token_attempts (
    id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES demo_visitors(project_id),
    request_id TEXT NOT NULL, run_id TEXT, purpose TEXT NOT NULL,
    reservation INTEGER NOT NULL CHECK(reservation>0), expires_at REAL NOT NULL,
    basis TEXT NOT NULL DEFAULT 'reserved' CHECK(basis IN ('reserved','reported','estimated','unsent')),
    charged INTEGER CHECK(charged>=0),
    CHECK((basis='reserved') = (charged IS NULL))
);
CREATE INDEX IF NOT EXISTS demo_attempts_project ON demo_token_attempts(project_id);
CREATE INDEX IF NOT EXISTS demo_attempts_pending ON demo_token_attempts(expires_at) WHERE basis='reserved';
