import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "audit.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def initialize_database():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                amount REAL NOT NULL CHECK(amount >= 0),
                status TEXT NOT NULL,
                eligible_for_refund INTEGER NOT NULL DEFAULT 1
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                user_id TEXT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        account_count = conn.execute(
            "SELECT COUNT(*) FROM accounts"
        ).fetchone()[0]

        if account_count == 0:
            conn.executemany(
                "INSERT INTO accounts (user_id, status) VALUES (?, ?)",
                [
                    ("user_001", "active"),
                    ("user_002", "active"),
                    ("user_003", "active"),
                ],
            )
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pending_account_deletions (
                thread_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TEXT,
                reviewer TEXT,
                reviewer_reason TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                inputs TEXT NOT NULL,
                result_summary TEXT NOT NULL,
                tables_accessed TEXT NOT NULL,
                records_accessed TEXT NOT NULL,
                decision TEXT,
                reason TEXT,
                confidence REAL,
                timestamp TEXT NOT NULL,
                latency_ms REAL NOT NULL,
                tokens INTEGER,
                previous_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL UNIQUE
            )
        """)

        # Dashboard approval queue. This table is separate from the append-only audit log.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pending_approvals (
                thread_id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                amount REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                reviewed_at TEXT,
                reviewer TEXT,
                reviewer_reason TEXT
            )
        """)

        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_audit_update
            BEFORE UPDATE ON audit_logs
            BEGIN
                SELECT RAISE(ABORT, 'Audit logs are append-only');
            END
        """)

        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS prevent_audit_delete
            BEFORE DELETE ON audit_logs
            BEGIN
                SELECT RAISE(ABORT, 'Audit logs are append-only');
            END
        """)

        count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        if count == 0:
            conn.executemany("""
                INSERT INTO orders
                (order_id, user_id, amount, status, eligible_for_refund)
                VALUES (?, ?, ?, ?, ?)
            """, [
                ("1001", "user_001", 1200, "delivered", 1),
                ("1002", "user_002", 6500, "delivered", 1),
                ("1003", "user_001", 800, "cancelled", 1),
                ("1004", "user_003", 2500, "refunded", 0),
            ])
            
        conn.execute("""
            INSERT OR IGNORE INTO orders
            (order_id, user_id, amount, status, eligible_for_refund)
            VALUES (?, ?, ?, ?, ?)
        """, ("1005", "user_005", 6500, "delivered", 1))
        conn.execute("""
            INSERT OR IGNORE INTO orders
            (order_id, user_id, amount, status, eligible_for_refund)
            VALUES (?, ?, ?, ?, ?)
        """, ("1006", "user_006", 3200, "delivered",1))
        conn.execute("""
            INSERT OR IGNORE INTO orders
            (order_id, user_id, amount, status, eligible_for_refund)
            VALUES (?, ?, ?, ?, ?)
        """, ("1007", "user_007", 6500, "delivered", 1))
        conn.execute("""
            INSERT OR IGNORE INTO orders
            (order_id, user_id, amount, status, eligible_for_refund)
            VALUES (?, ?, ?, ?, ?)
        """, ("1008", "user_008", 6500, "delivered", 1))
    print(f"Database initialized: {DB_PATH}")


if __name__ == "__main__":
    initialize_database()
