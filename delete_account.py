
import time
from datetime import datetime, timezone

from langgraph.types import interrupt

from database import get_connection
from audit_logger import log_event
from guarded import guarded
from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig 

def account_permission(bound, config):
    user_id = config.get("configurable", {}).get("demo_user_id")
    target_user_id = bound.arguments.get("target_user_id")

    # Demo users cannot delete other users' accounts.
    return bool(user_id and target_user_id == user_id)


def account_approval_required(bound, config):
    return True


def account_approval_payload(bound, config):
    return {
        "type": "account_deletion_approval",
        "user_id": bound.arguments["target_user_id"],
        "message": (
            f"Approve account deletion for "
            f"{bound.arguments['target_user_id']}?"
        ),
    }

@tool
@guarded(
    action="delete_account",
    permission_check=account_permission,
    approval_required=account_approval_required,
    approval_payload=account_approval_payload,
)
def delete_account(
    target_user_id: str,
    config: RunnableConfig,
) -> str:
    """Delete a demo account only after permission and human approval."""

    with get_connection() as conn:
        row = conn.execute(
            "SELECT status FROM accounts WHERE user_id = ?",
            (target_user_id,),
        ).fetchone()

        if not row:
            return "Account deletion failed: account not found."

        if row["status"] != "active":
            return "Account deletion stopped: account is not active."

        conn.execute(
            "UPDATE accounts SET status = 'deleted' WHERE user_id = ?",
            (target_user_id,),
        )

    return f"Demo account {target_user_id} marked as deleted."
