
import hashlib
import hmac
import json
import os
import sqlite3
import time
import re

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from database import DB_PATH, get_connection

# Platform-specific file locking.
if os.name == "nt":
    import msvcrt
else:
    import fcntl


GENESIS_HASH = "0" * 64

# Allow security files to be stored in a configured directory.
# Windows defaults to APPDATA; Linux defaults to XDG data storage.
if os.environ.get("AUDITPULSE_SECURITY_DIR"):
    SECURITY_DIR = Path(os.environ["AUDITPULSE_SECURITY_DIR"])
elif os.environ.get("APPDATA"):
    SECURITY_DIR = Path(os.environ["APPDATA"]) / "AuditPulse"
else:
    SECURITY_DIR = (
        Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
        / "AuditPulse"
    )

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
    """Load the existing HMAC key, or a securely configured deployment secret."""
    env_key = os.environ.get("AUDIT_HMAC_KEY")

    if env_key:
        # A 64-character hexadecimal secret represents a 32-byte key.
        if re.fullmatch(r"[0-9a-fA-F]+", env_key) and len(env_key) % 2 == 0:
            try:
                key = bytes.fromhex(env_key)
            except ValueError:
                key = env_key.encode("utf-8")
        else:
            key = env_key.encode("utf-8")

    else:
        if not KEY_PATH.exists():
            raise FileNotFoundError(
                "Audit HMAC key not found. Configure AUDIT_HMAC_KEY "
                "or provide the existing key file at "
                f"{KEY_PATH}. Do not generate a new key for an existing log."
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

        if os.name == "nt":
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)

        try:
            yield
        finally:
            lock_file.seek(0)

            if os.name == "nt":
                msvcrt.locking(
                    lock_file.fileno(),
                    msvcrt.LK_UNLCK,
                    1,
                )
            else:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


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
    if ANCHOR_PATH.exists():
        with open(ANCHOR_PATH, "r", encoding="utf-8") as file:
            anchor = json.load(file)
    else:
        # Use the original trusted anchor from Streamlit Secrets.
        try:
            import streamlit as st

            anchor = {
                "latest_id": int(st.secrets["AUDIT_ANCHOR_LATEST_ID"]),
                "latest_hash": str(
                    st.secrets["AUDIT_ANCHOR_LATEST_HASH"]
                ),
                "anchor_hmac": str(
                    st.secrets["AUDIT_ANCHOR_HMAC"]
                ),
            }
        except Exception as exc:
            raise FileNotFoundError(
                f"External audit anchor not found: {ANCHOR_PATH}. "
                "Configure the original anchor in Streamlit Secrets."
            ) from exc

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


def log_event_in_transaction(
    conn,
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
    """Insert an HMAC-protected audit entry in an existing DB transaction."""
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
        "latency_ms": round(latency_ms or 0.0, 2),
        "tokens": tokens,
    }

    previous = conn.execute("""
        SELECT entry_hash
        FROM audit_logs
        ORDER BY id DESC
        LIMIT 1
    """).fetchone()

    previous_hash = previous["entry_hash"] if previous else GENESIS_HASH

    hash_payload = {
        **event,
        "previous_hash": previous_hash,
    }
    entry_hash = sign(hash_payload, key)

    cursor = conn.execute("""
        INSERT INTO audit_logs (
            user_id, tool_name, inputs, result_summary,
            tables_accessed, records_accessed, decision, reason,
            confidence, timestamp, latency_ms, tokens,
            previous_hash, entry_hash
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

    return cursor.lastrowid, entry_hash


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
    latency_ms: float = 0.0,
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
            round(float(latency_ms), 2)
            if latency_ms is not None
            else 0.0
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


def recover_external_anchor():
    """
    Recover a stale external anchor only if every audit record
    has a valid HMAC chain. Never repair a broken chain.
    """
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
                        f"Recovery refused: previous-hash mismatch "
                        f"at audit ID {row['id']}",
                    )

                event = event_from_row(row)
                hash_payload = {
                    **event,
                    "previous_hash": previous_hash,
                }
                expected_hash = sign(hash_payload, key)

                if not hmac.compare_digest(
                    expected_hash, row["entry_hash"]
                ):
                    return (
                        False,
                        f"Recovery refused: HMAC mismatch "
                        f"at audit ID {row['id']}",
                    )

                previous_hash = row["entry_hash"]

            if rows:
                latest_id = rows[-1]["id"]
                latest_hash = rows[-1]["entry_hash"]
            else:
                latest_id = 0
                latest_hash = GENESIS_HASH

            if latest_id <= anchor["latest_id"]:
                return (
                    False,
                    "Recovery refused: database is not ahead "
                    "of the trusted anchor. Manual investigation required.",
                )

            anchor_position = anchor["latest_id"]

            if anchor_position > 0:
                matching = next(
                    (r for r in rows if r["id"] == anchor_position),
                    None,
                )

                if matching is None or not hmac.compare_digest(
                    matching["entry_hash"], anchor["latest_hash"]
                ):
                    return (
                        False,
                        "Recovery refused: trusted anchor does not "
                        "match the corresponding database record.",
                    )

            elif not hmac.compare_digest(
                anchor["latest_hash"], GENESIS_HASH
            ):
                return (
                    False,
                    "Recovery refused: invalid genesis anchor.",
                )

            write_anchor(latest_id, latest_hash, key)

            return (
                True,
                f"Anchor recovered to audit ID {latest_id} "
                "after validating the complete HMAC chain.",
            )

    except Exception as exc:
        return False, f"Anchor recovery failed: {exc}"
