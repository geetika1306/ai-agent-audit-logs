
import hashlib
import json
import sqlite3
import time
from datetime import datetime, timezone

from database import get_connection


GENESIS_HASH = "0" * 64


def canonical_json(data):
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def log_event(
    user_id,
    tool_name,
    inputs,
    result_summary,
    tables_accessed=None,
    records_accessed=None,
    decision=None,
    reason=None,
    confidence=None,
    latency_ms=0,
    tokens=None,
):
    event = {
        "user_id": user_id,
        "tool_name": tool_name,
        "inputs": inputs,
        "result_summary": result_summary,
        "tables_accessed": tables_accessed or [],
        "records_accessed": records_accessed or [],
        "decision": decision,
        "reason": reason,
        "confidence": confidence,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "latency_ms": round(float(latency_ms), 2),
        "tokens": tokens,
    }

    with get_connection() as conn:
        conn.execute("BEGIN IMMEDIATE")

        previous = conn.execute("""
            SELECT entry_hash
            FROM audit_logs
            ORDER BY id DESC
            LIMIT 1
        """).fetchone()

        previous_hash = (
            previous["entry_hash"] if previous else GENESIS_HASH
        )

        hash_payload = {
            **event,
            "previous_hash": previous_hash,
        }

        entry_hash = hashlib.sha256(
            canonical_json(hash_payload).encode("utf-8")
        ).hexdigest()

        conn.execute("""
            INSERT INTO audit_logs (
                user_id, tool_name, inputs, result_summary,
                tables_accessed, records_accessed, decision,
                reason, confidence, timestamp, latency_ms, tokens,
                previous_hash, entry_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            event["user_id"],
            event["tool_name"],
            canonical_json(event["inputs"]),
            event["result_summary"],
            canonical_json(event["tables_accessed"]),
            canonical_json(event["records_accessed"]),
            event["decision"],
            event["reason"],
            event["confidence"],
            event["timestamp"],
            event["latency_ms"],
            event["tokens"],
            previous_hash,
            entry_hash,
        ))

    return entry_hash


def verify_audit_chain():
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM audit_logs ORDER BY id ASC
        """).fetchall()

    expected_previous = GENESIS_HASH

    for row in rows:
        if row["previous_hash"] != expected_previous:
            return False, f"Broken chain at log ID {row['id']}"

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

        hash_payload = {
            **event,
            "previous_hash": expected_previous,
        }

        calculated_hash = hashlib.sha256(
            canonical_json(hash_payload).encode("utf-8")
        ).hexdigest()

        if calculated_hash != row["entry_hash"]:
            return False, f"Hash mismatch at log ID {row['id']}"

        expected_previous = row["entry_hash"]

    return True, f"Verified {len(rows)} audit records"


if __name__ == "__main__":
    print(verify_audit_chain())
