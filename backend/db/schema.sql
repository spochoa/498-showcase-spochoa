CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY
);

INSERT INTO schema_version(version)
SELECT 1 WHERE NOT EXISTS (SELECT 1 FROM schema_version);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL,
    created_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS sessions_user_id_idx ON sessions(user_id);
CREATE INDEX IF NOT EXISTS sessions_expires_at_idx ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    model TEXT NOT NULL CHECK (model IN ('gpt-6.1-sol', 'gpt-6-luna')),
    workspace_volume TEXT NOT NULL UNIQUE,
    codex_home_volume TEXT NOT NULL UNIQUE,
    chat_thread_id TEXT,
    container_state TEXT NOT NULL DEFAULT 'stopped'
        CHECK (container_state IN ('stopped', 'starting', 'running')),
    last_activity_at REAL NOT NULL,
    restart_required INTEGER NOT NULL DEFAULT 0 CHECK (restart_required IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS agents_user_id_idx ON agents(user_id);

CREATE TABLE IF NOT EXISTS chat_turns (
    id TEXT NOT NULL,
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued', 'starting', 'running', 'completed', 'failed', 'cancelled')),
    summary_message TEXT,
    queue_position INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    PRIMARY KEY (agent_id, id)
);

CREATE INDEX IF NOT EXISTS chat_turns_queue_idx
    ON chat_turns(agent_id, status, queue_position);

-- Additive tables keep existing accounts, agents and chat histories intact.
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
    creator TEXT NOT NULL CHECK (creator IN ('user', 'agent')),
    creator_id TEXT NOT NULL,
    prompt TEXT NOT NULL CHECK (length(prompt) > 0 AND length(CAST(prompt AS BLOB)) <= 32768),
    schedule_type TEXT NOT NULL CHECK (schedule_type IN ('once', 'cron')),
    run_at TEXT,
    cron_expression TEXT,
    next_run_at TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cancelled', 'completed')),
    created_at TEXT NOT NULL,
    UNIQUE (id, agent_id),
    CHECK ((schedule_type = 'once' AND run_at IS NOT NULL AND cron_expression IS NULL)
        OR (schedule_type = 'cron' AND run_at IS NULL AND cron_expression IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS jobs_due_idx ON jobs(status, next_run_at);
CREATE INDEX IF NOT EXISTS jobs_agent_idx ON jobs(agent_id, created_at);

CREATE TABLE IF NOT EXISTS job_runs (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    due_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('queued', 'starting', 'running', 'completed', 'failed', 'cancelled', 'missed')),
    cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK (cancel_requested IN (0, 1)),
    late INTEGER NOT NULL DEFAULT 0 CHECK (late IN (0, 1)),
    catch_up INTEGER NOT NULL DEFAULT 0 CHECK (catch_up IN (0, 1)),
    coalesced_count INTEGER NOT NULL DEFAULT 1 CHECK (coalesced_count >= 1),
    summary_message TEXT NOT NULL DEFAULT '',
    thread_id TEXT,
    changed_files TEXT NOT NULL DEFAULT '[]',
    changed_files_incomplete INTEGER NOT NULL DEFAULT 0 CHECK (changed_files_incomplete IN (0, 1)),
    UNIQUE (job_id, due_at),
    FOREIGN KEY (job_id, agent_id) REFERENCES jobs(id, agent_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS job_runs_agent_status_idx ON job_runs(agent_id, status, due_at, job_id);
CREATE INDEX IF NOT EXISTS job_runs_job_idx ON job_runs(job_id, due_at);
