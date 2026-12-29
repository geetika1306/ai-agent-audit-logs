
import ast
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import MagicMock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_PATH = PROJECT_ROOT / "dashboard.py"


class FakeStreamlit:
    def __init__(self):
        self.errors = []
        self.successes = []
        self.session_state = {}

    def error(self, message):
        self.errors.append(str(message))

    def success(self, message):
        self.successes.append(str(message))

    def warning(self, message):
        pass

    def info(self, message):
        pass


class TestDashboardApprovalBehavior(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        source = DASHBOARD_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source)

        function = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "resolve_approval"
        )

        cls.function_code = compile(
            ast.Module(body=[function], type_ignores=[]),
            filename=str(DASHBOARD_PATH),
            mode="exec",
        )

    def make_function(self, db):
        fake_st = FakeStreamlit()

        connection_factory = MagicMock()
        connection_factory.return_value.__enter__.return_value = db
        connection_factory.return_value.__exit__.return_value = False

        agent = MagicMock()

        namespace = {
            "get_connection": connection_factory,
            "st": fake_st,
            "datetime": __import__("datetime").datetime,
            "timezone": __import__("datetime").timezone,
            "Command": lambda **kwargs: kwargs,
            "build_agent": MagicMock(return_value=agent),
            "SqliteSaver": MagicMock(),
            "CHECKPOINT_PATH": "test-checkpoint.db",
            "log_event": MagicMock(),
        }

        exec(self.function_code, namespace)

        return (
            namespace["resolve_approval"],
            agent,
            fake_st,
            namespace["log_event"],
        )

    def create_db(self):
        db = sqlite3.connect(":memory:")
        db.row_factory = sqlite3.Row

        db.execute("""
            CREATE TABLE pending_approvals (
                id INTEGER PRIMARY KEY,
                status TEXT,
                reviewer TEXT,
                reviewer_reason TEXT,
                reason TEXT,
                thread_id TEXT,
                reviewed_at TEXT,
                order_id INTEGER,
                user_id TEXT
            )
        """)

        db.execute("""
            CREATE TABLE orders (
                order_id INTEGER PRIMARY KEY,
                user_id TEXT,
                amount REAL,
                status TEXT,
                eligible_for_refund INTEGER
            )
        """)

        db.execute("""
            INSERT INTO pending_approvals
                (id, status, thread_id, order_id, user_id)
            VALUES
                (1, 'pending', 'test-thread', 1002, 'user_002')
        """)

        db.execute("""
            INSERT INTO orders
                (order_id, user_id, amount, status, eligible_for_refund)
            VALUES
                (1002, 'user_002', 6500.0, 'delivered', 1)
        """)

        db.commit()
        return db

    def test_failed_agent_does_not_modify_order(self):
        db = self.create_db()
        resolve_approval, agent, st, _ = self.make_function(db)

        agent.invoke.return_value = {
            "messages": [],
            "result": "Agent failed to complete refund",
        }

        item = {
            "id": 1,
            "order_id": 1002,
            "user_id": "user_002",
            "amount": 6500.0,
            "thread_id": "test-thread",
        }

        try:
            resolve_approval(
                item, True, "tester", "Approved for testing"
            )

            order = db.execute("""
                SELECT status, eligible_for_refund
                FROM orders WHERE order_id = 1002
            """).fetchone()

            self.assertEqual(tuple(order), ("delivered", 1))
            self.assertTrue(st.errors)
        finally:
            db.close()

    def test_agent_success_requires_refunded_state(self):
        db = self.create_db()
        resolve_approval, agent, st, _ = self.make_function(db)

        try:
            # The order must initially be delivered.
            order = db.execute("""
                SELECT status, eligible_for_refund
                FROM orders WHERE order_id = 1002
            """).fetchone()

            self.assertEqual(tuple(order), ("delivered", 1))

            # Simulate the resumed agent completing the refund.
            def complete_refund(*args, **kwargs):
                db.execute("""
                    UPDATE orders
                    SET status = 'refunded',
                        eligible_for_refund = 0
                    WHERE order_id = 1002
                      AND user_id = 'user_002'
                """)
                db.commit()

                return {
                    "messages": [],
                    "result": "Refund completed",
                }

            agent.invoke.side_effect = complete_refund

            item = {
                "id": 1,
                "order_id": 1002,
                "user_id": "user_002",
                "amount": 6500.0,
                "thread_id": "test-thread",
            }

            resolve_approval(
                item, True, "tester", "Approved for testing"
            )

            order = db.execute("""
                SELECT status, eligible_for_refund
                FROM orders WHERE order_id = 1002
            """).fetchone()

            self.assertEqual(tuple(order), ("refunded", 0))
            agent.invoke.assert_called_once()
            self.assertTrue(
                st.successes,
                "The dashboard should report successful completion.",
            )
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
