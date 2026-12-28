
import sqlite3
from pathlib import Path

import audit_logger

BASE_DIR = Path(__file__).resolve().parent
TEST_DB = BASE_DIR / "benchmark_temp.db"
SECURITY_DIR = BASE_DIR / "benchmark_security"

# Use only the isolated benchmark database and security files.
audit_logger.KEY_PATH = SECURITY_DIR / "benchmark_hmac.key"
audit_logger.ANCHOR_PATH = SECURITY_DIR / "benchmark_anchor.json"
audit_logger.LOCK_PATH = SECURITY_DIR / "benchmark_security.lock"
def get_test_connection():
    conn = sqlite3.connect(TEST_DB, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn

audit_logger.get_connection = get_test_connection
audit_logger.security_lock = lambda: __import__("contextlib").nullcontext()

if not TEST_DB.exists():
    raise FileNotFoundError(
        "benchmark_temp.db not found. Run real_guard_refund_test.py first."
    )

# Confirm the test database has audit records.
with sqlite3.connect(TEST_DB) as conn:
    count = conn.execute(
        "SELECT COUNT(*) FROM audit_logs"
    ).fetchone()[0]

if count == 0:
    raise RuntimeError(
        "No audit records found. Run real_guard_refund_test.py first."
    )

# Verify integrity before tampering.
before_ok, before_message = audit_logger.verify_audit_chain()
print("BEFORE TAMPERING:", before_ok, before_message)

if not before_ok:
    raise RuntimeError(
        "Baseline verification failed. Stopping without modifying records."
    )

# Tamper with a test audit record without updating its HMAC.
with sqlite3.connect(TEST_DB) as conn:
    conn.execute("""
        UPDATE audit_logs
        SET result_summary = 'TAMPERED TEST DATA'
        WHERE id = (SELECT MIN(id) FROM audit_logs)
    """)

# The original HMAC should no longer match.
after_ok, after_message = audit_logger.verify_audit_chain()
print("AFTER TAMPERING:", after_ok, after_message)

if not after_ok:
    print("TEST STATUS: PASS — tampering detected.")
else:
    print("TEST STATUS: FAIL — tampering was not detected.")
