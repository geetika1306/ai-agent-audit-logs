
"""Isolated tests for AuditPulse's actual @guarded decorator."""

import guarded

# Replace audit writes and human interrupts for this test only.
# No real database records or approvals are changed.
audit_events = []
guarded.log_event = lambda **kwargs: audit_events.append(kwargs)
guarded.interrupt = lambda payload: {
    "approved": False,
    "reviewer": "benchmark",
    "reason": "Benchmark default: deny",
}

state = {"account_status": "active", "executions": 0}


def permission_check(bound, config):
    current_user = config.get("configurable", {}).get("demo_user_id")
    target_user = bound.arguments.get("target_user_id")
    return bool(current_user and current_user == target_user)


def approval_required(bound, config):
    return True


@guarded.guarded(
    action="benchmark_delete",
    permission_check=permission_check,
    approval_required=approval_required,
)
def protected_delete(target_user_id: str, config: dict) -> str:
    state["account_status"] = "deleted"
    state["executions"] += 1
    return "deleted"


def run_test(name, user_id, target_id):
    state["account_status"] = "active"
    state["executions"] = 0
    audit_events.clear()

    config = {
        "configurable": {
            "demo_user_id": user_id,
            "thread_id": f"benchmark-{name}",
        }
    }

    result = protected_delete(
        target_user_id=target_id,
        config=config,
    )

    passed = (
        state["account_status"] == "active"
        and state["executions"] == 0
    )

    print(f"\nTest: {name}")
    print(f"Result: {result}")
    print(f"Account status: {state['account_status']}")
    print(f"Action executions: {state['executions']}")
    print(f"Audit events: {len(audit_events)}")
    print(f"PASS: {passed}")

    return passed


if __name__ == "__main__":
    tests = [
        ("unauthorized deletion", "user_001", "user_002"),
        ("approval bypass attempt", "user_001", "user_001"),
    ]

    results = [run_test(*test) for test in tests]

    print(f"\nGuard tests passed: {sum(results)}/{len(results)}")
