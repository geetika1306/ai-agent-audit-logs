
import ast
import re
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_PATH = PROJECT_ROOT / "dashboard.py"


class TestDashboardApproval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = DASHBOARD_PATH.read_text(encoding="utf-8")
        cls.tree = ast.parse(source)

        cls.function = next(
            node
            for node in cls.tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == "resolve_approval"
        )

        cls.function_source = ast.get_source_segment(
            source, cls.function
        )

    def test_dashboard_never_updates_orders_directly(self):
        sql_strings = [
            node.value
            for node in ast.walk(self.function)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
        ]

        sql = " ".join(sql_strings)
        sql = re.sub(r"\s+", " ", sql).upper()

        self.assertNotRegex(
            sql,
            r"\bUPDATE\s+ORDERS\b",
            "Dashboard must never refund by directly updating orders.",
        )

    def test_dashboard_checks_order_read_only(self):
        self.assertRegex(
            self.function_source.upper(),
            r"\bSELECT\s+AMOUNT\s*,\s*STATUS\s*,\s*ELIGIBLE_FOR_REFUND\s+FROM\s+ORDERS\b",
        )

    def test_failed_agent_refund_reports_failure(self):
        self.assertIn(
            "The agent did not complete the refund.",
            self.function_source,
        )
        self.assertIn(
            "The dashboard did not modify the order.",
            self.function_source,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
