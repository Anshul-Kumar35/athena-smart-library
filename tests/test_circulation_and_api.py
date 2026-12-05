"""Focused tests for SQLite circulation edge cases (double-issuing, double-returning) & FastAPI."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import app
from backend.database import (
    borrow_book,
    create_book,
    get_book_by_id,
    init_db,
    return_book,
)


class TestCirculationEdgeCasesAndAPI(unittest.TestCase):
    def test_double_issue_and_double_return_edge_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            temp_db = Path(tmp) / "test_edge.db"
            init_db(temp_db)

            single_copy = create_book(
                {
                    "isbn": "9789998887776",
                    "title": "Autonomous Quadrotors",
                    "author": "V. Kumar",
                    "category": "Robotics & Autonomous Systems",
                    "keywords": ["drones", "robotics"],
                    "total_copies": 1,
                    "available_copies": 1,
                },
                db_path=temp_db,
            )

            # First issue succeeds and reduces available_copies to 0
            loan = borrow_book(
                single_copy["id"], "Aarav Sharma", "1BI25RI007", days=14, db_path=temp_db
            )
            self.assertEqual(loan["status"], "borrowed")
            self.assertEqual(get_book_by_id(single_copy["id"], temp_db)["available_copies"], 0)

            # Double-issuing when 0 copies remain must raise ValueError
            with self.assertRaisesRegex(ValueError, "No available copies"):
                borrow_book(
                    single_copy["id"], "Priya Nair", "1BI24CS100", days=14, db_path=temp_db
                )

            # Returning the copy restores available_copies to 1
            ret = return_book(loan["id"], db_path=temp_db)
            self.assertEqual(ret["status"], "returned")
            self.assertEqual(get_book_by_id(single_copy["id"], temp_db)["available_copies"], 1)

            # Double-returning the already-returned record must raise ValueError
            with self.assertRaisesRegex(ValueError, "already been returned"):
                return_book(loan["id"], db_path=temp_db)

    def test_production_catalog_and_api_benchmark_endpoints(self) -> None:
        with TestClient(app) as client:
            r_stats = client.get("/api/stats")
            self.assertEqual(r_stats.status_code, 200)
            stats = r_stats.json()
            self.assertGreaterEqual(stats["total_titles"], 300)
            self.assertTrue(stats["dsa_metrics"]["bst_avl_balanced"])

            # Search benchmark compares all 6 engines (including python_builtin & jump)
            r_bench = client.get("/api/search/benchmark", params={"q": "The"})
            self.assertEqual(r_bench.status_code, 200)
            bench_keys = [b["key"] for b in r_bench.json()["benchmarks"]]
            self.assertEqual(
                bench_keys,
                ["bst", "binary", "jump", "linked_list", "linear", "python_builtin"],
            )

            # Dynamic create + delete keeps AVL tree balanced
            r_add = client.post(
                "/api/books",
                json={
                    "isbn": "9780009991112",
                    "title": "Zeta Autonomous Manipulation",
                    "author": "Test Author",
                    "category": "Robotics & Autonomous Systems",
                    "keywords": ["robotics", "manipulation"],
                    "total_copies": 2,
                },
            )
            self.assertEqual(r_add.status_code, 200)
            new_id = r_add.json()["book"]["id"]

            stats_after_add = client.get("/api/stats").json()
            self.assertTrue(stats_after_add["dsa_metrics"]["bst_avl_balanced"])

            r_del = client.delete(f"/api/books/{new_id}")
            self.assertEqual(r_del.status_code, 200)
            self.assertTrue(client.get("/api/stats").json()["dsa_metrics"]["bst_avl_balanced"])


if __name__ == "__main__":
    unittest.main()
