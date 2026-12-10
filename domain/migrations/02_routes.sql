CREATE TABLE routes (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "zone_id" TEXT REFERENCES zones(record_id) NOT NULL,
    "move" TEXT CHECK ("move" IN ('balance', 'reach', 'footwork', 'traverse')) NOT NULL,
    "grade" INTEGER CHECK ("grade" BETWEEN 1 AND 8) NOT NULL,
    "color" TEXT CHECK ("color" IN ('blue', 'green', 'orange', 'white')) NOT NULL,
    "status" TEXT CHECK ("status" IN ('ready', 'removed')) NOT NULL
);
CREATE INDEX routes_by_zone_id
    ON routes ("zone_id", record_id);

CREATE TABLE routes_revisions (
    record_id TEXT NOT NULL REFERENCES routes(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER routes_capture_insert
AFTER INSERT ON routes
BEGIN
    INSERT INTO routes_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('zone_id', new."zone_id", 'move', new."move", 'grade', new."grade", 'color', new."color", 'status', new."status"));
END;
CREATE TRIGGER routes_capture_revision
AFTER UPDATE ON routes
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO routes_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('zone_id', new."zone_id", 'move', new."move", 'grade', new."grade", 'color', new."color", 'status', new."status"));
END;
