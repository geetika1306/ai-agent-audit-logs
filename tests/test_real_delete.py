
import gc
import secrets
import shutil
from pathlib import Path
from unittest.mock import patch

import database
import audit_logger
import guarded as guarded_module
from delete_account import delete_account


TEST_DIR = Path(__file__).resolve().parent / "test_delete_data"


def main():
    TEST_DIR.mkdir(exist_ok=True)

    # Use isolated test files, never production files.
    database.DB_PATH = TEST_DIR / "test.db"
    audit_logger.KEY_PATH = TEST_DIR / "test.key"
    audit_logger.ANCHOR_PATH = TEST_DIR / "test_anchor.json"
    audit_logger.LOCK_PATH = TEST_DIR / "test.lock"

    # Start with a fresh test environment.
    gc.collect()
    if database.DB_PATH.exists():
        database.DB_PATH.unlink()

    for path in (
        audit_logger.KEY_PATH,
        audit_logger.ANCHOR_PATH,
        audit_logger.LOCK_PATH,
    ):
        if path.exists():
            path.unlink()

    # Generate an isolated test HMAC key.
    audit_logger.KEY_PATH.write_bytes(secrets.token_bytes(32))

    database.initialize_database()

    # Test 1: Unauthorized deletion must be blocked.
    result = delete_account.func(
        target_user_id="user_001",
        config={
            "configurable": {
                "demo_user_id": "user_002",
                "thread_id": "unauthorized-test",
            }
        },
    )

    print("\nTEST 1: Unauthorized deletion")
    print("Result:", result)

    with database.get_connection() as conn:
        status = conn.execute(
            "SELECT status FROM accounts WHERE user_id = ?",
            ("user_001",),
        ).fetchone()["status"]

    print("Account status:", status)
    assert status == "active", "Unauthorized deletion changed account status"
    assert "permission denied" in result.lower(), result

    # Test 2: Explicit human approval.
    with patch.object(
        guarded_module,
        "interrupt",
        return_value={
            "approved": True,
            "reviewer": "test_reviewer",
            "reason": "Isolated security test",
        },
    ):
        result = delete_account.func(
            target_user_id="user_001",
            config={
                "configurable": {
                    "demo_user_id": "user_001",
                    "thread_id": "approved-test",
                }
            },
        )

    print("\nTEST 2: Approved deletion")
    print("Result:", result)

    with database.get_connection() as conn:
        status = conn.execute(
            "SELECT status FROM accounts WHERE user_id = ?",
            ("user_001",),
        ).fetchone()["status"]

        request = conn.execute(
            """
            SELECT status FROM pending_account_deletions
            WHERE thread_id = ?
            """,
            ("approved-test",),
        ).fetchone()

    print("Account status:", status)
    print("Approval request status:", request["status"] if request else None)

    assert status == "deleted", f"Unexpected account status: {status}"
    assert request is not None, "Approval request was not recorded"
    assert request["status"] == "approved", (
        f"Unexpected approval status: {request['status']}"
    )

    # Test 3: Verify the isolated HMAC audit chain.
    valid, message = audit_logger.verify_audit_chain()
    print("\nTEST 3: HMAC audit verification")
    print("Result:", message)
    assert valid, message

    print("\nPASS: All account-deletion checks passed.")
    print("Test database and security files:", TEST_DIR)
    print("These are isolated test files; production data was not used.")


if __name__ == "__main__":
    main()
