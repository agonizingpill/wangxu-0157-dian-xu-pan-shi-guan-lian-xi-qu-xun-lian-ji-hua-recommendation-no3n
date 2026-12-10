CREATE TABLE members (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "nickname" TEXT CHECK (length(trim(nickname)) BETWEEN 2 AND 40) NOT NULL,
    "min_grade" INTEGER CHECK ("min_grade" BETWEEN 1 AND 8) NOT NULL,
    "max_grade" INTEGER CHECK ("max_grade" BETWEEN 1 AND 8) NOT NULL,
    "preferred" TEXT CHECK ("preferred" IN ('balance', 'reach', 'footwork', 'traverse')) NOT NULL
);
CREATE INDEX members_by_nickname
    ON members ("nickname", record_id);

CREATE TABLE members_revisions (
    record_id TEXT NOT NULL REFERENCES members(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER members_capture_insert
AFTER INSERT ON members
BEGIN
    INSERT INTO members_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('nickname', new."nickname", 'min_grade', new."min_grade", 'max_grade', new."max_grade", 'preferred', new."preferred"));
END;
CREATE TRIGGER members_capture_revision
AFTER UPDATE ON members
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO members_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('nickname', new."nickname", 'min_grade', new."min_grade", 'max_grade', new."max_grade", 'preferred', new."preferred"));
END;
