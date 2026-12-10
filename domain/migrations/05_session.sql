CREATE TABLE sessions (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "member_id" TEXT REFERENCES members(record_id) NOT NULL,
    "day" INTEGER CHECK ("day" BETWEEN 1 AND 40000) NOT NULL,
    "limit_count" INTEGER CHECK ("limit_count" BETWEEN 1 AND 8) NOT NULL,
    "rotation" TEXT CHECK ("rotation" IN ('varied', 'preferred')) NOT NULL
);
CREATE INDEX sessions_by_member_id
    ON sessions ("member_id", record_id);

CREATE TABLE sessions_revisions (
    record_id TEXT NOT NULL REFERENCES sessions(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER sessions_capture_insert
AFTER INSERT ON sessions
BEGIN
    INSERT INTO sessions_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('member_id', new."member_id", 'day', new."day", 'limit_count', new."limit_count", 'rotation', new."rotation"));
END;
CREATE TRIGGER sessions_capture_revision
AFTER UPDATE ON sessions
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO sessions_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('member_id', new."member_id", 'day', new."day", 'limit_count', new."limit_count", 'rotation', new."rotation"));
END;
