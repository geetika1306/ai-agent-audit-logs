
from database import get_connection

with get_connection() as conn:
    rows = conn.execute("""
        SELECT *
        FROM audit_logs
        ORDER BY id DESC
        LIMIT 15
    """).fetchall()

    for row in reversed(rows):
        print(dict(row))
        print("-" * 50)
