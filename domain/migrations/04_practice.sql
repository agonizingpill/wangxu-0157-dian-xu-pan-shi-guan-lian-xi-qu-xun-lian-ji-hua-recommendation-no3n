CREATE TABLE practice (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "member_id" TEXT REFERENCES members(record_id) NOT NULL,
    "route_id" TEXT REFERENCES routes(record_id) NOT NULL,
    "day" INTEGER CHECK ("day" BETWEEN 1 AND 40000) NOT NULL,
    "outcome" TEXT CHECK ("outcome" IN ('attempted', 'completed')) NOT NULL
);
CREATE INDEX practice_by_member_id
    ON practice ("member_id", record_id);

CREATE TABLE practice_revisions (
    record_id TEXT NOT NULL REFERENCES practice(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER practice_capture_insert
AFTER INSERT ON practice
BEGIN
    INSERT INTO practice_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('member_id', new."member_id", 'route_id', new."route_id", 'day', new."day", 'outcome', new."outcome"));
END;
CREATE TRIGGER practice_capture_revision
AFTER UPDATE ON practice
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO practice_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('member_id', new."member_id", 'route_id', new."route_id", 'day', new."day", 'outcome', new."outcome"));
END;
