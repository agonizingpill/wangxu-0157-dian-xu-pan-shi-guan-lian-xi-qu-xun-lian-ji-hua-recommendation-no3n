CREATE TABLE shifts (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "day" INTEGER CHECK ("day" BETWEEN 1 AND 40000) NOT NULL,
    "rotation" TEXT CHECK ("rotation" IN ('varied', 'preferred')) NOT NULL,
    "status" TEXT CHECK ("status" IN ('open', 'closed')) NOT NULL,
    "arranged_at" TEXT
);
CREATE INDEX shifts_by_day
    ON shifts ("day", record_id);

CREATE TABLE shift_zones (
    shift_id TEXT NOT NULL REFERENCES shifts(record_id),
    zone_id TEXT NOT NULL REFERENCES zones(record_id),
    position INTEGER NOT NULL CHECK (position >= 1),
    PRIMARY KEY (shift_id, zone_id),
    UNIQUE (shift_id, position)
);
CREATE INDEX shift_zones_by_zone
    ON shift_zones (zone_id, shift_id);

CREATE TABLE shifts_revisions (
    record_id TEXT NOT NULL REFERENCES shifts(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER shifts_capture_insert
AFTER INSERT ON shifts
BEGIN
    INSERT INTO shifts_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('day', new."day", 'rotation', new."rotation", 'status', new."status", 'arranged_at', new."arranged_at"));
END;
CREATE TRIGGER shifts_capture_revision
AFTER UPDATE ON shifts
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO shifts_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('day', new."day", 'rotation', new."rotation", 'status', new."status", 'arranged_at', new."arranged_at"));
END;

CREATE TABLE seats (
    record_id TEXT PRIMARY KEY CHECK (length(trim(record_id)) BETWEEN 1 AND 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    "shift_id" TEXT NOT NULL REFERENCES shifts(record_id),
    "member_id" TEXT NOT NULL REFERENCES members(record_id),
    "zone_id" TEXT REFERENCES zones(record_id),
    "route_id" TEXT REFERENCES routes(record_id),
    "seat_no" INTEGER CHECK ("seat_no" BETWEEN 1 AND 30),
    "status" TEXT CHECK ("status" IN ('waiting', 'seated', 'queued')) NOT NULL,
    "arrival" INTEGER NOT NULL CHECK ("arrival" >= 1),
    "position" INTEGER CHECK ("position" >= 1),
    UNIQUE (shift_id, member_id),
    UNIQUE (shift_id, arrival),
    CHECK (
        ("status" = 'waiting' AND "zone_id" IS NULL AND "route_id" IS NULL AND "seat_no" IS NULL AND "position" IS NULL)
        OR ("status" = 'seated' AND "zone_id" IS NOT NULL AND "route_id" IS NOT NULL AND "seat_no" IS NOT NULL AND "position" IS NULL)
        OR ("status" = 'queued' AND "zone_id" IS NULL AND "route_id" IS NULL AND "seat_no" IS NULL AND "position" IS NOT NULL)
    )
);
CREATE UNIQUE INDEX seats_by_place
    ON seats (shift_id, zone_id, seat_no)
    WHERE zone_id IS NOT NULL;
CREATE INDEX seats_by_member
    ON seats ("member_id", record_id);
CREATE INDEX seats_by_shift_status
    ON seats ("shift_id", "status", record_id);

CREATE TABLE seats_revisions (
    record_id TEXT NOT NULL REFERENCES seats(record_id),
    revision INTEGER NOT NULL CHECK(revision >= 1),
    snapshot TEXT NOT NULL CHECK(json_valid(snapshot)),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(record_id, revision)
);
CREATE TRIGGER seats_capture_insert
AFTER INSERT ON seats
BEGIN
    INSERT INTO seats_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('shift_id', new."shift_id", 'member_id', new."member_id", 'zone_id', new."zone_id", 'route_id', new."route_id", 'seat_no', new."seat_no", 'status', new."status", 'arrival', new."arrival", 'position', new."position"));
END;
CREATE TRIGGER seats_capture_revision
AFTER UPDATE ON seats
BEGIN
    SELECT CASE WHEN old.record_id != new.record_id OR new.revision != old.revision + 1
                THEN RAISE(ABORT, 'A revised record must keep its identity and advance one revision') END;
    INSERT INTO seats_revisions (record_id, revision, snapshot)
    VALUES (new.record_id, new.revision, json_object('shift_id', new."shift_id", 'member_id', new."member_id", 'zone_id', new."zone_id", 'route_id', new."route_id", 'seat_no', new."seat_no", 'status', new."status", 'arrival', new."arrival", 'position', new."position"));
END;
