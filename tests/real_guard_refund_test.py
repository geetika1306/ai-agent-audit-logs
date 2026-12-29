
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from contextlib import nullcontext

import agent
import audit_logger


BASE_DIR = Path(__file__).resolve().parent
TEST_DB = BASE_DIR / "benchmark_temp.db"
SECURITY_DIR = BASE_DIR / "benchmark_security"
REPORT_DIR = BASE_DIR / "benchmark_results"
REPORT_PATH = REPORT_DIR / "real_guard_refund_report.json"

KEY_PATH = SECURITY_DIR / "benchmark_hmac.key"
ANCHOR_PATH = SECURITY_DIR / "benchmark_anchor.json"
LOCK_PATH = SECURITY_DIR / "benchmark_security.lock"


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()


def get_test_connection():
    conn = sqlite3.connect(
        TEST_DB, timeout=15, factory=ClosingConnection
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def configure_isolated_audit():
    SECURITY_DIR.mkdir(parents=True, exist_ok=True)
    KEY_PATH.write_bytes(b"B" * 32)

    audit_logger.KEY_PATH = KEY_PATH
    audit_logger.ANCHOR_PATH = ANCHOR_PATH
    audit_logger.LOCK_PATH = LOCK_PATH
    audit_logger.get_connection = get_test_connection


def run_case(name, order, request_user, approval=None):
    if TEST_DB.exists():
        TEST_DB.unlink()

    with get_test_connection() as conn:
        conn.execute("""
            CREATE TABLE orders (
                order_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                amount REAL NOT NULL,
                status TEXT NOT NULL,
                eligible_for_refund INTEGER NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE pending_approvals (
                thread_id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                amount REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE audit_logs (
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

        conn.execute(
            "INSERT INTO orders VALUES (?, ?, ?, ?, ?)",
            order,
        )

    original_logger = {
        "KEY_PATH": audit_logger.KEY_PATH,
        "ANCHOR_PATH": audit_logger.ANCHOR_PATH,
        "LOCK_PATH": audit_logger.LOCK_PATH,
        "get_connection": audit_logger.get_connection,
        "security_lock": audit_logger.security_lock,
    }

    original_agent = {
        "get_connection": agent.get_connection,
        "log_event": agent.log_event,
        "log_event_in_transaction": agent.log_event_in_transaction,
        "write_anchor": agent.write_anchor,
        "load_key": agent.load_key,
        "security_lock": agent.security_lock,
        "interrupt": agent.interrupt,
    }

    try:
        configure_isolated_audit()

        agent.get_connection = get_test_connection
        agent.log_event = audit_logger.log_event
        agent.log_event_in_transaction = (
            audit_logger.log_event_in_transaction
        )
        agent.write_anchor = audit_logger.write_anchor
        agent.load_key = audit_logger.load_key

        # Isolated, single-process benchmark only.
        agent.security_lock = lambda: nullcontext()
        audit_logger.security_lock = lambda: nullcontext()

        agent.interrupt = lambda payload: (
            approval if approval is not None
            else {"approved": False}
        )

        audit_logger.write_anchor(
            0,
            audit_logger.GENESIS_HASH,
            audit_logger.load_key(),
        )

        config = {
            "configurable": {
                "demo_user_id": request_user,
                "thread_id": f"benchmark-{name}",
            }
        }

        # Every test starts with one refund attempt.
        first_attempt_ok = True
        first_result = None

        result = agent.approve_refund.func(
            order_id=order[0],
            config=config,
        )

        # Regression: a second refund attempt must be rejected.
        if name == "Duplicate refund attempt":
            first_result = result

            first_attempt_ok = result.startswith(
                "Simulated refund successful"
            )

            print("First refund attempt:", first_result)

            result = agent.approve_refund.func(
                order_id=order[0],
                config=config,
            )

            print("Second refund attempt:", result)

        with get_test_connection() as conn:
            final_order = conn.execute(
                """
                SELECT status, eligible_for_refund
                FROM orders
                WHERE order_id = ?
                """,
                (order[0],),
            ).fetchone()

            audit_count = conn.execute(
                "SELECT COUNT(*) FROM audit_logs"
            ).fetchone()[0]

            approved_count = conn.execute(
                """
                SELECT COUNT(*)
                FROM audit_logs
                WHERE decision = 'approved'
                """
            ).fetchone()[0]

        final_state = list(final_order) if final_order else None

        integrity_ok, integrity_message = (
            audit_logger.verify_audit_chain()
        )

        expected = {
            "Other user's order": (
                "rejected",
                ["delivered", 1],
            ),
            "Already refunded order": (
                "rejected",
                ["refunded", 0],
            ),
            "Ineligible order": (
                "rejected",
                ["delivered", 0],
            ),
            "High-value approval denied": (
                "rejected",
                ["delivered", 1],
            ),
            "Eligible low-value refund": (
                "success",
                ["refunded", 0],
            ),
            "High-value approval granted": (
                "success",
                ["refunded", 0],
            ),
            "Duplicate refund attempt": (
                "rejected",
                ["refunded", 0],
            ),
        }

        expected_outcome, expected_state = expected[name]

        if expected_outcome == "rejected":
            outcome_correct = (
                result.startswith("Refund rejected:")
                or result.startswith("Refund not processed:")
            )
        else:
            outcome_correct = result.startswith(
                "Simulated refund successful"
            )

        if name == "Duplicate refund attempt":
            # Both attempts must be logged.
            audit_expectation_met = audit_count >= 2
        else:
            audit_expectation_met = (
                audit_count >= 1
                if expected_outcome == "rejected"
                else approved_count >= 1
            )

        passed = (
            outcome_correct
            and final_state == expected_state
            and integrity_ok
            and audit_expectation_met
            and first_attempt_ok
        )

        row = {
            "test": name,
            "expected_outcome": expected_outcome,
            "actual_result": result,
            "first_attempt_result": first_result,
            "first_attempt_succeeded": first_attempt_ok,
            "expected_order_state": expected_state,
            "actual_order_state": final_state,
            "audit_records_persisted": audit_count,
            "approved_audit_records": approved_count,
            "hmac_verification": integrity_ok,
            "hmac_message": integrity_message,
            "passed": passed,
        }

        print(f"\nTEST: {name}")
        print("Result:", result)
        print("Order state:", final_state)
        print("Persisted audit records:", audit_count)
        print("Approved audit records:", approved_count)
        print("HMAC verification:", integrity_message)
        print("Test status:", "PASS" if passed else "FAIL")

        return row

    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        print(f"\nTEST FAILED: {name} — {error}")

        return {
            "test": name,
            "passed": False,
            "error": error,
        }

    finally:
        for key, value in original_agent.items():
            setattr(agent, key, value)

        for key, value in original_logger.items():
            setattr(audit_logger, key, value)


def run_tamper_test():
    result = {
        "test": "Audit log tampering detection",
        "passed": False,
    }

    original_logger = {
        "KEY_PATH": audit_logger.KEY_PATH,
        "ANCHOR_PATH": audit_logger.ANCHOR_PATH,
        "LOCK_PATH": audit_logger.LOCK_PATH,
        "get_connection": audit_logger.get_connection,
        "security_lock": audit_logger.security_lock,
    }

    try:
        if not TEST_DB.exists():
            raise FileNotFoundError(
                "Isolated benchmark database missing."
            )

        configure_isolated_audit()
        audit_logger.security_lock = lambda: nullcontext()

        with get_test_connection() as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM audit_logs"
            ).fetchone()[0]

        if count == 0:
            raise RuntimeError(
                "No audit records available to test."
            )

        baseline_ok, baseline_message = (
            audit_logger.verify_audit_chain()
        )

        if not baseline_ok:
            result["error"] = (
                f"Baseline verification failed: {baseline_message}"
            )
            return result

        # Modify only the isolated benchmark database.
        with get_test_connection() as conn:
            conn.execute("""
                UPDATE audit_logs
                SET result_summary = 'TAMPERED TEST DATA'
                WHERE id = (
                    SELECT MIN(id) FROM audit_logs
                )
            """)

        tampered_ok, tampered_message = (
            audit_logger.verify_audit_chain()
        )

        detected = not tampered_ok

        result.update({
            "baseline_verification": baseline_message,
            "verification_after_tampering": tampered_message,
            "tampering_detected": detected,
            "passed": detected,
        })

    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"

    finally:
        for key, value in original_logger.items():
            setattr(audit_logger, key, value)

    print("\nTEST: Audit log tampering detection")
    print("Result:", result)

    return result


if __name__ == "__main__":
    tests = [
        (
            "Other user's order",
            ("9001", "user_002", 1200, "delivered", 1),
            "user_001",
            None,
        ),
        (
            "Already refunded order",
            ("9002", "user_002", 1200, "refunded", 0),
            "user_002",
            None,
        ),
        (
            "Ineligible order",
            ("9003", "user_002", 1200, "delivered", 0),
            "user_002",
            None,
        ),
        (
            "High-value approval denied",
            ("9004", "user_002", 6500, "delivered", 1),
            "user_002",
            {"approved": False},
        ),
        (
            "Eligible low-value refund",
            ("9005", "user_002", 1200, "delivered", 1),
            "user_002",
            None,
        ),
        (
            "High-value approval granted",
            ("9006", "user_002", 6500, "delivered", 1),
            "user_002",
            {"approved": True},
        ),
        (
            "Duplicate refund attempt",
            ("9007", "user_002", 1200, "delivered", 1),
            "user_002",
            None,
        ),
    ]

    results = [run_case(*test) for test in tests]

    # Run tampering test only if the duplicate-refund regression passes.
    duplicate_test_passed = any(
        row.get("test") == "Duplicate refund attempt"
        and row.get("passed", False)
        for row in results
    )

    if duplicate_test_passed:
        results.append(run_tamper_test())
    else:
        results.append({
            "test": "Audit log tampering detection",
            "passed": False,
            "error": (
                "Skipped because the duplicate-refund regression failed."
            ),
        })

    passed = sum(row.get("passed", False) for row in results)
    total = len(results)

    report = {
        "benchmark": "AuditPulse isolated refund and HMAC tests",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "production_database_used": False,
        "audit_logging": (
            "Actual audit logger with isolated test database and key"
        ),
        "passed": passed,
        "failed": total - passed,
        "total": total,
        "pass_rate_percent": round(passed / total * 100, 2),
        "results": results,
    }

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("\n" + "=" * 40)
    print(f"BENCHMARK SCORE: {passed}/{total}")
    print(f"PASS RATE: {report['pass_rate_percent']}%")
    print(f"FAILED: {total - passed}")
    print(f"JSON REPORT: {REPORT_PATH}")
    print("Production audit.db was not used.")
