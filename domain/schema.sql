CREATE TABLE sample_imports (
    fingerprint TEXT PRIMARY KEY,
    imported_rows INTEGER NOT NULL CHECK(imported_rows >= 0),
    seeded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
