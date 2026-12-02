"""Async SQLite database manager mirroring all 11 Firestore collections."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS technicians (
    technician_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    assigned_hub TEXT NOT NULL,
    preferred_languages_json TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assets (
    asset_id TEXT PRIMARY KEY,
    rack_id TEXT NOT NULL,
    site_hub TEXT NOT NULL,
    hardware_model TEXT NOT NULL,
    serial_number TEXT NOT NULL,
    status TEXT NOT NULL,
    primary_psu_part_id TEXT,
    metadata_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_assets_rack ON assets (rack_id, site_hub);

CREATE TABLE IF NOT EXISTS inventory (
    part_id TEXT PRIMARY KEY,
    part_name TEXT NOT NULL,
    part_description TEXT NOT NULL,
    hardware_compatibility_json TEXT NOT NULL,
    warehouse_location TEXT NOT NULL,
    available_quantity INTEGER NOT NULL CHECK (available_quantity >= 0),
    reserved_quantity INTEGER NOT NULL DEFAULT 0 CHECK (reserved_quantity >= 0),
    minimum_stock_level INTEGER NOT NULL DEFAULT 1,
    last_updated TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_inventory_hub ON inventory (warehouse_location);

CREATE TABLE IF NOT EXISTS inventory_reservations (
    reservation_id TEXT PRIMARY KEY,
    part_id TEXT NOT NULL,
    warehouse_location TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    technician_id TEXT NOT NULL,
    work_order_id TEXT,
    session_id TEXT,
    status TEXT NOT NULL,
    idempotency_key TEXT UNIQUE NOT NULL,
    created_at TEXT NOT NULL,
    released_at TEXT
);

CREATE TABLE IF NOT EXISTS work_orders (
    work_order_id TEXT PRIMARY KEY,
    technician_id TEXT NOT NULL,
    incident_id TEXT,
    rack_id TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    issue_description TEXT NOT NULL,
    diagnosed_issue TEXT NOT NULL,
    recommended_action TEXT NOT NULL,
    required_spare_part TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    warehouse TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    confirmation_timestamp TEXT,
    audit_reference TEXT NOT NULL,
    idempotency_key TEXT UNIQUE NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_work_orders_status ON work_orders (status, created_at);

CREATE TABLE IF NOT EXISTS incident_tickets (
    incident_id TEXT PRIMARY KEY,
    rack_id TEXT,
    hardware_model TEXT NOT NULL,
    symptom TEXT NOT NULL,
    root_cause TEXT NOT NULL,
    resolution_steps TEXT NOT NULL,
    replaced_part_id TEXT,
    resolution_time_minutes INTEGER,
    source_system TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_documents (
    document_id TEXT PRIMARY KEY,
    document_name TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    file_path TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    total_pages INTEGER NOT NULL,
    storage_uri TEXT NOT NULL,
    is_demo_seeded INTEGER NOT NULL DEFAULT 0,
    uploaded_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    chunk_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    document_name TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    section_title TEXT NOT NULL,
    content TEXT NOT NULL,
    keywords_json TEXT NOT NULL,
    FOREIGN KEY (document_id) REFERENCES knowledge_documents (document_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON knowledge_chunks (document_id, page_number);

CREATE TABLE IF NOT EXISTS voice_sessions (
    session_id TEXT PRIMARY KEY,
    technician_id TEXT NOT NULL,
    status TEXT NOT NULL,
    ui_state TEXT NOT NULL,
    detected_language TEXT NOT NULL DEFAULT 'Hinglish',
    active_asset_id TEXT,
    active_rack_id TEXT,
    resumption_handle TEXT,
    started_at TEXT NOT NULL,
    ended_at TEXT
);

CREATE TABLE IF NOT EXISTS conversation_messages (
    message_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    speaker TEXT NOT NULL,
    text TEXT NOT NULL,
    language TEXT NOT NULL,
    was_interrupted INTEGER NOT NULL DEFAULT 0,
    is_read_back INTEGER NOT NULL DEFAULT 0,
    timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON conversation_messages (session_id, timestamp);

CREATE TABLE IF NOT EXISTS pending_actions (
    action_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    technician_id TEXT NOT NULL,
    action_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    read_back_summary TEXT NOT NULL,
    status TEXT NOT NULL,
    idempotency_key TEXT UNIQUE NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    resolved_at TEXT,
    resolution_source TEXT
);
CREATE INDEX IF NOT EXISTS idx_pending_session ON pending_actions (session_id, status);

CREATE TABLE IF NOT EXISTS audit_logs (
    audit_id TEXT PRIMARY KEY,
    session_id TEXT,
    technician_id TEXT NOT NULL,
    user_query TEXT,
    detected_language TEXT,
    retrieved_documents_json TEXT NOT NULL,
    citations_json TEXT NOT NULL,
    tools_invoked_json TEXT NOT NULL,
    tool_execution_status TEXT NOT NULL,
    proposed_operation_json TEXT,
    confirmation_status TEXT NOT NULL,
    final_db_changes_json TEXT,
    ai_latency_ms REAL DEFAULT 0,
    rag_latency_ms REAL DEFAULT 0,
    inventory_latency_ms REAL DEFAULT 0,
    work_order_latency_ms REAL DEFAULT 0,
    total_latency_ms REAL DEFAULT 0,
    error_details TEXT,
    audit_hash TEXT NOT NULL,
    previous_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs (created_at DESC);

CREATE TABLE IF NOT EXISTS inventory_transactions (
    transaction_id TEXT PRIMARY KEY,
    part_id TEXT NOT NULL,
    warehouse_location TEXT NOT NULL,
    delta_available INTEGER NOT NULL,
    delta_reserved INTEGER NOT NULL,
    reason TEXT NOT NULL,
    reference_id TEXT NOT NULL,
    performed_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_inv_tx_part ON inventory_transactions (part_id, created_at DESC);
"""


class SQLiteDatabase:
    """Async SQLite wrapper supporting atomic write transactions."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    async def initialize(self) -> None:
        """Create database parent directories and initialize all tables."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path) as conn:
            await conn.executescript(SCHEMA_SQL)
            await conn.commit()

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[aiosqlite.Connection]:
        """Yield a configured SQLite connection with Row factory."""
        conn = await aiosqlite.connect(self.db_path, timeout=15.0)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
        finally:
            await conn.close()

    @asynccontextmanager
    async def write_transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        """Yield an exclusive IMMEDIATE transaction for concurrency-safe mutations."""
        async with self.connection() as conn:
            await conn.execute("BEGIN IMMEDIATE;")
            try:
                yield conn
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise
