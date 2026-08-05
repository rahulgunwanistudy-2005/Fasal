CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS decision_receipts (
    recommendation_id TEXT PRIMARY KEY,
    trace_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    mode TEXT NOT NULL,
    request_json TEXT NOT NULL,
    receipt_json TEXT NOT NULL,
    model_version TEXT NOT NULL,
    solver_version TEXT NOT NULL
);

INSERT OR IGNORE INTO schema_migrations(version) VALUES (1);
