
import hashlib
import hmac
import json
import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "audit.db"

SECURITY_DIR = Path(os.environ["APPDATA"]) / "AuditPulse"
KEY_PATH = SECURITY_DIR / "audit_hmac.key"
ANCHOR_PATH = SECURITY_DIR / "audit_anchor.json"

GENESIS_HASH = "0" * 64


def canonical_json(data):
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def sign(data, key):
    return hmac.new(
        key,
        canonical_json(data).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def write_anchor(latest_id, latest_hash, key):
    anchor = {
        "latest_id": latest_id,
        "latest_hash": latest_hash,
    }
    anchor["anchor_hmac"] = sign(anchor, key)

    temp_path = ANCHOR_PATH.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(anchor, indent=2),
        encoding="utf-8",
    )
    temp_path.replace(ANCHOR_PATH)


def main():
    if not KEY_PATH.is_file():
        raise RuntimeError(f"HMAC key not found: {KEY_PATH}")

    key = KEY_PATH.read_bytes()
    if len(key) < 32:
        raise RuntimeError("HMAC key is invalid or too short.")

    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row

    try:
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("BEGIN IMMEDIATE")

        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY id ASC"
        ).fetchall()

        # The old chain is being migrated, so temporarily remove
        # the append-only triggers within this transaction.
        conn.execute("DROP TRIGGER IF EXISTS prevent_audit_update")
        conn.execute("DROP TRIGGER IF EXISTS prevent_audit_delete")

        previous_hash = GENESIS_HASH
        latest_id = 0

        for row in rows:
            event = {
                "user_id": row["user_id"],
                "tool_name": row["tool_name"],
                "inputs": json.loads(row["inputs"]),
                "result_summary": row["result_summary"],
                "tables_accessed": json.loads(row["tables_accessed"]),
                "records_accessed": json.loads(row["records_accessed"]),
                "decision": row["decision"],
                "reason": row["reason"],
                "confidence": row["confidence"],
                "timestamp": row["timestamp"],
                "latency_ms": row["latency_ms"],
                "tokens": row["tokens"],
            }

            payload = {
                **event,
                "previous_hash": previous_hash,
            }

            entry_hash = sign(payload, key)

            conn.execute(
                """
                UPDATE audit_logs
                SET previous_hash = ?, entry_hash = ?
                WHERE id = ?
                """,
                (previous_hash, entry_hash, row["id"]),
            )

            previous_hash = entry_hash
            latest_id = row["id"]

        conn.execute("""
            CREATE TRIGGER prevent_audit_update
            BEFORE UPDATE ON audit_logs
            BEGIN
                SELECT RAISE(ABORT, 'Audit logs are append-only');
            END
        """)

        conn.execute("""
            CREATE TRIGGER prevent_audit_delete
            BEFORE DELETE ON audit_logs
            BEGIN
                SELECT RAISE(ABORT, 'Audit logs are append-only');
            END
        """)

        conn.commit()

        # Save a signed checkpoint outside the database.
        write_anchor(latest_id, previous_hash, key)

        print(f"Migrated {len(rows)} audit records to HMAC-SHA256.")
        print(f"Latest audit ID: {latest_id}")
        print(f"External anchor: {ANCHOR_PATH}")
        print("Migration completed.")

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
