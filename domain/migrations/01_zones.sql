CREATE TABLE zones (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "name" TEXT CHECK (length(trim(name)) BETWEEN 2 AND 40) NOT NULL,
    "area" TEXT CHECK ("area" IN ('slab', 'vertical', 'overhang')) NOT NULL,
    "capacity" INTEGER CHECK ("capacity" BETWEEN 1 AND 30) NOT NULL,
    "status" TEXT CHECK ("status" IN ('open', 'closed')) NOT NULL
);
CREATE INDEX zones_by_name
    ON zones ("name", record_id);

CREATE TABLE zones_revisions (
    record_id TEXT NOT NULL REFERENCES zones(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER zones_capture_insert
AFTER INSERT ON zones
BEGIN
    INSERT INTO zones_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('name', new."name", 'area', new."area", 'capacity', new."capacity", 'status', new."status"));
END;
CREATE TRIGGER zones_capture_revision
AFTER UPDATE ON zones
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO zones_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('name', new."name", 'area', new."area", 'capacity', new."capacity", 'status', new."status"));
END;
