import sqlite3

import pytest

from backend import database
from test_auth import JOIN_CODE


def test_fresh_database_and_reopen(tmp_path):
    path = tmp_path / "club.sqlite"
    database.initialize_database(path, JOIN_CODE)
    database.initialize_database(path)
    with database.transaction(path) as db:
        assert db.execute("SELECT name FROM app_identity").fetchone()[0] == "club-hub"
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_legacy_database_rejected_without_changes(tmp_path):
    path = tmp_path / "legacy.sqlite"
    with database.transaction(path) as db:
        db.execute("CREATE TABLE schema_version (version INTEGER)")
        db.execute("INSERT INTO schema_version VALUES (1)")
    original = path.read_bytes()
    with pytest.raises(RuntimeError, match="separate Club Hub database"):
        database.initialize_database(path, JOIN_CODE)
    assert original == path.read_bytes()


def test_transaction_rolls_back(tmp_path):
    path = tmp_path / "club.sqlite"
    with pytest.raises(ValueError):
        with database.transaction(path) as db:
            db.execute("CREATE TABLE example (id INTEGER)")
            raise ValueError
    with database.transaction(path) as db:
        assert not db.execute("SELECT name FROM sqlite_schema").fetchall()


def test_identity_and_future_versions_rejected_without_writes(tmp_path):
    path = tmp_path / "club.sqlite"
    database.initialize_database(path, JOIN_CODE)
    with database.transaction(path) as db:
        db.execute("INSERT INTO schema_version VALUES (999)")
    original = path.read_bytes()
    with pytest.raises(RuntimeError):
        database.initialize_database(path, JOIN_CODE)
    assert path.read_bytes() == original


def test_partial_initialization_rejected(tmp_path):
    path = tmp_path / "club.sqlite"
    database.initialize_database(path, JOIN_CODE)
    with database.transaction(path) as db:
        db.execute("DROP TABLE sessions")
    with pytest.raises(RuntimeError):
        database.initialize_database(path, JOIN_CODE)


def test_all_pending_migrations_rollback_atomically(tmp_path, monkeypatch):
    path = tmp_path / "club.sqlite"

    def fail(db, join_code):
        db.execute("CREATE TABLE partial (id INTEGER)")
        raise sqlite3.OperationalError("injected failure")

    monkeypatch.setattr(database, "MIGRATIONS", {**database.MIGRATIONS, 99: fail})
    with pytest.raises(sqlite3.OperationalError):
        database.initialize_database(path, JOIN_CODE)
    with database.transaction(path) as db:
        assert not db.execute("SELECT name FROM sqlite_schema").fetchall()


def test_event_migration_and_reopen(tmp_path, monkeypatch):
    path = tmp_path / "club.sqlite"
    migrations = database.MIGRATIONS
    monkeypatch.setattr(database, "MIGRATIONS", {1: database.migrate_base})
    database.initialize_database(path, JOIN_CODE)
    monkeypatch.setattr(database, "MIGRATIONS", migrations)
    database.initialize_database(path)
    database.initialize_database(path)
    with database.transaction(path) as db:
        assert db.execute("SELECT version FROM schema_version WHERE version = 2").fetchone()
        assert db.execute("SELECT COUNT(*) FROM club_events").fetchone()[0] == 0


def test_failed_event_migration_rolls_back(tmp_path, monkeypatch):
    path = tmp_path / "club.sqlite"
    migrations = database.MIGRATIONS
    monkeypatch.setattr(database, "MIGRATIONS", {1: database.migrate_base})
    database.initialize_database(path, JOIN_CODE)

    def fail(db, join_code):
        database.migrate_events(db, join_code)
        raise ValueError("injected failure")

    monkeypatch.setattr(database, "MIGRATIONS", {**migrations, 2: fail})
    with pytest.raises(ValueError):
        database.initialize_database(path)
    with database.transaction(path) as db:
        assert database.inspect_schema_identity(db) == 1


def test_draft_migration_and_reopen(tmp_path, monkeypatch):
    path = tmp_path / "club.sqlite"
    migrations = database.MIGRATIONS
    monkeypatch.setattr(database, "MIGRATIONS", {key: fn for key, fn in migrations.items() if key < 3})
    database.initialize_database(path, JOIN_CODE)
    monkeypatch.setattr(database, "MIGRATIONS", migrations)
    database.initialize_database(path)
    database.initialize_database(path)
    with database.transaction(path) as db:
        assert db.execute("SELECT version FROM schema_version WHERE version = 3").fetchone()
        assert db.execute("SELECT COUNT(*) FROM event_drafts").fetchone()[0] == 0
