CREATE TABLE app_identity (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    name TEXT NOT NULL CHECK (name = 'club-hub')
);
CREATE TABLE schema_version (version INTEGER PRIMARY KEY CHECK (version > 0));
CREATE TABLE users (
    id TEXT PRIMARY KEY NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('core', 'eboard'))
);
CREATE TABLE sessions (
    id TEXT PRIMARY KEY NOT NULL,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE club_settings (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    join_code_hash TEXT NOT NULL
);
CREATE INDEX sessions_user_id_idx ON sessions(user_id);
CREATE INDEX sessions_expires_at_idx ON sessions(expires_at);

CREATE TABLE club_events (
    id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    event_date TEXT NOT NULL,
    event_time TEXT,
    director_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    marketing_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    food_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    food_na INTEGER NOT NULL DEFAULT 0 CHECK (food_na IN (0, 1) AND (food_na = 0 OR food_id IS NULL)),
    event_type TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    attendance_url TEXT NOT NULL DEFAULT '',
    speaker TEXT NOT NULL DEFAULT '',
    agenda_url TEXT NOT NULL DEFAULT '',
    flyer_links TEXT NOT NULL DEFAULT '[]',
    speaker_na INTEGER NOT NULL DEFAULT 0 CHECK (speaker_na IN (0, 1)),
    agenda_na INTEGER NOT NULL DEFAULT 0 CHECK (agenda_na IN (0, 1)),
    cancelled_at TEXT,
    cancellation_reason TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE event_checklist (
    event_id TEXT NOT NULL REFERENCES club_events(id) ON DELETE CASCADE,
    item TEXT NOT NULL CHECK (item IN ('flyer', 'instagram_post', 'story_before', 'story_day')),
    completed_at TEXT,
    PRIMARY KEY (event_id, item)
);
CREATE INDEX club_events_date_idx ON club_events(event_date, id);
CREATE INDEX club_events_marketing_idx ON club_events(marketing_id, event_date, id);

CREATE TABLE event_drafts (
    event_id TEXT NOT NULL REFERENCES club_events(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('caption', 'flyer_notes', 'agenda')),
    text TEXT NOT NULL CHECK (length(text) BETWEEN 1 AND 8000),
    state TEXT NOT NULL CHECK (state IN ('proposed', 'accepted', 'edited')),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version > 0),
    updated_at TEXT NOT NULL,
    PRIMARY KEY (event_id, kind)
);

CREATE TABLE demo_seed (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    owner TEXT NOT NULL CHECK (owner = 'club-hub-demo-v1')
);

CREATE TABLE club_president (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT
);
CREATE TABLE meeting_series (
    id TEXT PRIMARY KEY NOT NULL,
    version INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE meeting_schedules (
    series_id TEXT NOT NULL REFERENCES meeting_series(id),
    effective_date TEXT NOT NULL,
    first_date TEXT NOT NULL,
    title TEXT NOT NULL,
    meeting_time TEXT NOT NULL,
    location TEXT NOT NULL,
    PRIMARY KEY (series_id, effective_date)
);
CREATE TABLE meeting_changes (
    series_id TEXT NOT NULL REFERENCES meeting_series(id),
    original_date TEXT NOT NULL,
    moved_date TEXT,
    moved_time TEXT,
    cancelled INTEGER NOT NULL DEFAULT 0 CHECK (cancelled IN (0, 1)),
    PRIMARY KEY (series_id, original_date)
);
