
import hashlib
import hmac
import json
import os
import sqlite3
import time
import msvcrt

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from database import DB_PATH, get_connection


GENESIS_HASH = "0" * 64

SECURITY_DIR = Path(os.environ["APPDATA"]) / "AuditPulse"
KEY_PATH = SECURITY_DIR / "audit_hmac.key"
ANCHOR_PATH = SECURITY_DIR / "audit_anchor.json"
LOCK_PATH = SECURITY_DIR / "audit_security.lock"


def canonical_json(data):
    return json.dumps(
        data,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def load_key():
    if not KEY_PATH.exists():
        raise FileNotFoundError(
            f"Audit HMAC key not found: {KEY_PATH}"
        )

    key = KEY_PATH.read_bytes()

    if len(key) < 32:
        raise ValueError("Audit HMAC key is invalid or too short.")

    return key


def sign(data, key):
    return hmac.new(
        key,
        canonical_json(data).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


@contextmanager
def security_lock():
    """Serialize audit writes and verification across processes."""
    SECURITY_DIR.mkdir(parents=True, exist_ok=True)

    with open(LOCK_PATH, "a+b") as lock_file:
        lock_file.seek(0, os.SEEK_END)

        if lock_file.tell() == 0:
            lock_file.write(b"\0")
            lock_file.flush()

        lock_file.seek(0)
        msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)

        try:
            yield
        finally:
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)


def write_anchor(latest_id, latest_hash, key):
    payload = {
        "latest_id": latest_id,
        "latest_hash": latest_hash,
    }

    anchor = {
        **payload,
        "anchor_hmac": sign(payload, key),
    }

    temporary_path = ANCHOR_PATH.with_suffix(".tmp")

    with open(temporary_path, "w", encoding="utf-8") as file:
        json.dump(anchor, file, indent=2)
        file.flush()
        os.fsync(file.fileno())

    os.replace(temporary_path, ANCHOR_PATH)


def read_anchor(key):
    if not ANCHOR_PATH.exists():
        raise FileNotFoundError(
            f"External audit anchor not found: {ANCHOR_PATH}"
        )

    with open(ANCHOR_PATH, "r", encoding="utf-8") as file:
        anchor = json.load(file)

    payload = {
        "latest_id": anchor["latest_id"],
        "latest_hash": anchor["latest_hash"],
    }

    expected_signature = sign(payload, key)

    if not hmac.compare_digest(
        expected_signature,
        anchor.get("anchor_hmac", ""),
    ):
        raise ValueError("External audit anchor signature is invalid.")

    return payload


def event_from_row(row):
    return {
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
    latency_ms=None,
    tokens=None,
):
    start = time.perf_counter()
    key = load_key()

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
        "latency_ms": (
            round(latency_ms, 2)
            if latency_ms is not None
            else None
        ),
        "tokens": tokens,
    }

    with security_lock():
        conn = get_connection()

        try:
            conn.execute("BEGIN IMMEDIATE")

            previous = conn.execute("""
                SELECT entry_hash
                FROM audit_logs
                ORDER BY id DESC
                LIMIT 1
            """).fetchone()

            previous_hash = (
                previous["entry_hash"]
                if previous
                else GENESIS_HASH
            )

            hash_payload = {
                **event,
                "previous_hash": previous_hash,
            }

            entry_hash = sign(hash_payload, key)

            cursor = conn.execute("""
                INSERT INTO audit_logs (
                    user_id,
                    tool_name,
                    inputs,
                    result_summary,
                    tables_accessed,
                    records_accessed,
                    decision,
                    reason,
                    confidence,
                    timestamp,
                    latency_ms,
                    tokens,
                    previous_hash,
                    entry_hash
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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

            latest_id = cursor.lastrowid
            conn.commit()

        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

        # Update the signed external anchor after the database commit.
        write_anchor(latest_id, entry_hash, key)

    return latest_id


def verify_audit_chain():
    try:
        key = load_key()

        with security_lock():
            anchor = read_anchor(key)

            conn = get_connection()
            try:
                rows = conn.execute("""
                    SELECT *
                    FROM audit_logs
                    ORDER BY id ASC
                """).fetchall()
            finally:
                conn.close()

            previous_hash = GENESIS_HASH

            for row in rows:
                if row["previous_hash"] != previous_hash:
                    return (
                        False,
                        f"Previous-hash mismatch at audit ID {row['id']}",
                    )

                event = event_from_row(row)

                hash_payload = {
                    **event,
                    "previous_hash": previous_hash,
                }

                expected_hash = sign(hash_payload, key)

                if not hmac.compare_digest(
                    expected_hash,
                    row["entry_hash"],
                ):
                    return (
                        False,
                        f"HMAC mismatch at audit ID {row['id']}",
                    )

                previous_hash = row["entry_hash"]

            if rows:
                actual_id = rows[-1]["id"]
                actual_hash = rows[-1]["entry_hash"]
            else:
                actual_id = 0
                actual_hash = GENESIS_HASH

            if anchor["latest_id"] != actual_id:
                return (
                    False,
                    "External anchor ID mismatch: "
                    f"anchor={anchor['latest_id']}, database={actual_id}",
                )

            if not hmac.compare_digest(
                anchor["latest_hash"],
                actual_hash,
            ):
                return (
                    False,
                    "External anchor hash mismatch. "
                    "The audit tail may have been changed or deleted.",
                )

            return (
                True,
                f"Verified {len(rows)} HMAC-protected audit records "
                "and external anchor.",
            )

    except Exception as exc:
        return False, f"Audit security verification failed: {exc}"
