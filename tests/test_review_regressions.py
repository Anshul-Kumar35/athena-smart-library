"""Regression tests covering synchronization, concurrency, field scoping, ranking, and identifiers."""

from __future__ import annotations

import concurrent.futures
import unittest

from fastapi.testclient import TestClient

from backend.app import app
from backend.dsa_structures import (
    ClassicalSearchAlgorithms,
    LibraryDSAEngine,
    MaxHeap,
)
from backend.recommender import BookRecommendationEngine


def _book(
    bid: int,
    title: str,
    author: str = "Sebastian Thrun",
    category: str = "Robotics & Autonomous Systems",
    isbn: str = "978-0-262-20162-9",
    keywords: list[str] | None = None,
    rating: float | None = 4.6,
    description: str = "",
) -> dict:
    return {
        "id": bid,
        "isbn": isbn,
        "title": title,
        "author": author,
        "category": category,
        "keywords": ["robotics", "slam"] if keywords is None else keywords,
        "rating": rating,
        "description": description,
        "available_copies": 3,
        "total_copies": 3,
    }


class TestCodeReviewRegressions(unittest.TestCase):
    def _assert_engine_synced(self, engine: LibraryDSAEngine, expected_n: int) -> None:
        self.assertEqual(len(engine.by_id), expected_n)
        self.assertEqual(engine.bst.size, expected_n)
        self.assertEqual(engine.linked_list.size, expected_n)
        self.assertEqual(len(engine.raw_books), expected_n)
        self.assertEqual(len(engine.sorted_title_books), expected_n)
        self.assertEqual(len(engine.sorted_title_keys), expected_n)
        self.assertTrue(engine.bst.is_avl_balanced())

    def test_remove_book_uses_stored_title_not_stale_caller_title(self) -> None:
        engine = LibraryDSAEngine()
        engine.rebuild([_book(1, "Alpha Robotics"), _book(2, "Beta Control")])

        # Caller passes a completely wrong/stale title; engine must look up ID #1 in by_id
        removed = engine.remove_book("Stale Edited Title That Does Not Match", 1)
        self.assertTrue(removed)
        self._assert_engine_synced(engine, 1)
        self.assertEqual(engine.bst.search("Alpha")["results"], [])

        # Removing by ID alone works cleanly
        self.assertTrue(engine.remove_book(2))
        self._assert_engine_synced(engine, 0)
        self.assertFalse(engine.remove_book(999))

    def test_insert_is_upsert_and_update_book_leaves_no_stale_title_nodes(self) -> None:
        engine = LibraryDSAEngine()
        engine.insert_book(_book(10, "Original Robotics Title"))
        engine.insert_book(_book(20, "Modern Control Systems"))
        self._assert_engine_synced(engine, 2)

        # Re-inserting existing ID #10 with a new title must upsert, never duplicating sizes
        engine.insert_book(_book(10, "Renamed Autonomous Systems"))
        self._assert_engine_synced(engine, 2)
        self.assertEqual(engine.bst.search("Original Robotics", field="title")["results"], [])
        self.assertEqual(
            [b["id"] for b in engine.bst.search("Renamed Autonomous", field="title")["results"]],
            [10],
        )

        # Explicit update_book on title edit also removes old key and keeps structures synced
        engine.update_book(_book(10, "Zeta Kinematics Monograph"))
        self._assert_engine_synced(engine, 2)
        self.assertEqual(engine.bst.search("Renamed Autonomous", field="title")["results"], [])
        self.assertEqual(
            [b["id"] for b in engine.bst.search("Zeta Kinematics", field="title")["results"]],
            [10],
        )

    def test_thread_safety_under_concurrent_rebuilds_mutations_and_searches(self) -> None:
        engine = LibraryDSAEngine()
        base = [_book(i, f"Volume {i:03d}") for i in range(1, 81)]
        engine.rebuild(base)

        errors: list[Exception] = []

        def writer_worker() -> None:
            try:
                for step in range(25):
                    engine.insert_book(_book(200 + step, f"Dynamic Book {step:03d}"))
                    engine.update_book(_book(200 + step, f"Updated Book {step:03d}"))
                    engine.remove_book(200 + step)
                    if step % 8 == 0:
                        engine.rebuild(base)
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        def reader_worker() -> None:
            try:
                for _ in range(40):
                    engine.execute_search("Volume 0", method="python_builtin", field="title")
                    engine.execute_search("Volume 02", method="binary", field="title")
                    engine.execute_search("Volume", method="bst", field="title")
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(writer_worker)] + [
                pool.submit(reader_worker) for _ in range(5)
            ]
            concurrent.futures.wait(futures)

        self.assertEqual(errors, [])
        self._assert_engine_synced(engine, len(base))

    def test_non_title_field_honored_by_all_algorithms_and_benchmark_matches_align(self) -> None:
        # Book #1 has "Martin" in the TITLE, Book #2 has "Martin" as the AUTHOR
        b1 = _book(1, "Martin Eden", author="Jack London", category="Fictional Books")
        b2 = _book(2, "Clean Architecture", author="Robert C. Martin", category="Engineering")
        b3 = _book(3, "The Art of Robotics", author="John Craig", category="Robotics")
        b4 = _book(4, "Harry Potter and the Prisoner", author="J.K. Rowling", category="Series")

        engine = LibraryDSAEngine()
        engine.rebuild([b1, b2, b3, b4])

        for method in ("bst", "binary", "jump", "linked_list", "linear", "python_builtin"):
            res = engine.execute_search("Martin", method=method, field="author")
            self.assertEqual(
                [b["id"] for b in res["results"]],
                [2],
                msg=f"Method {method} returned wrong hits for field='author'",
            )
            # Also verify O(n) is_avl_balanced() is not computed on every execute_search call
            self.assertNotIn("bst_avl_balanced", res["dsa_snapshots"])

        # Benchmark on "The" (which is a prefix of #3 and mid-title in #4) must report equal match_count
        bench_title = engine.benchmark_all("The", field="title", repeats=5)
        counts_title = {row["match_count"] for row in bench_title["benchmarks"]}
        self.assertEqual(counts_title, {1})

        bench_author = engine.benchmark_all("Martin", field="author", repeats=5)
        counts_author = {row["match_count"] for row in bench_author["benchmarks"]}
        self.assertEqual(counts_author, {1})
        self.assertEqual([b["id"] for b in bench_author["results"]], [2])

    def test_isbn_hyphen_normalization_and_doi_preservation(self) -> None:
        b_hyphen = _book(1, "Introduction to Algorithms", isbn="978-0-262-03384-8")
        b_plain = _book(2, "Deep Learning", isbn="9780262035613")
        b_doi = _book(3, "Vehicular Survey Paper", isbn="10.1109/COMST.2023.998877")
        b_none_kw = _book(4, "Null Keywords Volume", isbn="9781111222233")
        b_none_kw["keywords"] = None  # Issue 20: keywords=None must not crash

        engine = LibraryDSAEngine()
        engine.rebuild([b_hyphen, b_plain, b_doi, b_none_kw])

        # Unhyphenated query matches hyphenated stored ISBN
        r1 = engine.execute_search("9780262033848", method="linear", field="isbn")
        self.assertEqual([b["id"] for b in r1["results"]], [1])

        # Hyphenated query matches unhyphenated stored ISBN
        r2 = engine.execute_search("978-0-262-03561-3", method="linked_list", field="isbn")
        self.assertEqual([b["id"] for b in r2["results"]], [2])

        # DOI query matches cleanly without digit-stripping mangling
        r3 = engine.execute_search("10.1109/COMST.2023", method="bst", field="isbn")
        self.assertEqual([b["id"] for b in r3["results"]], [3])
        r_false_doi = engine.execute_search("101109", method="linear", field="isbn")
        self.assertEqual(r_false_doi["results"], [])

    def test_floyd_heapify_unclamped_ranking_token_matching_and_fallback(self) -> None:
        # 1. Floyd bottom-up heapify in O(C)
        heap = MaxHeap()
        heap.heapify([(15.0, 3, {"id": 3}), (92.5, 2, {"id": 2}), (92.5, 1, {"id": 1}), (44.0, 4, {"id": 4})])
        self.assertEqual([x["id"] for x in heap.pop_top_k(4)], [1, 2, 4, 3])

        # 2. Unclamped ranking + token boundary ("ai" must NOT match "rail" or "maintenance")
        catalog = [
            # Lower ID (#1), surpasses 99 (42 cat + 3 kw hits + 11.25 rating > 100)
            _book(
                1,
                "Applied AI Lab Notes",
                category="Artificial Intelligence & ML",
                keywords=["ai", "neural networks", "transformers"],
                rating=4.5,
            ),
            # Higher ID (#5), much stronger raw score (42 cat + 36*3 kws + 14 title + 12.5 rating = ~176)
            _book(
                5,
                "Modern AI Transformers & Deep Learning",
                category="Artificial Intelligence & ML",
                keywords=["ai", "neural networks", "transformers", "deep learning"],
                rating=5.0,
            ),
            # False-positive trap for substring "ai": "rail" and "maintenance"
            _book(
                2,
                "Railway Track Maintenance Handbook",
                category="Engineering & Core Textbooks",
                keywords=["rail", "maintenance", "civil"],
                rating=4.9,
                description="Routine rail maintenance schedules.",
            ),
            # Unrated research paper (rating=None)
            _book(
                6,
                "Unrated AI Preprint",
                category=" artificial intelligence & ml ",  # spacing/case difference test
                keywords=["ai"],
                rating=None,
            ),
        ]

        rec = BookRecommendationEngine()
        rec.rebuild(catalog)

        res = rec.recommend_by_preferences(
            categories=["Artificial Intelligence & ML"],
            keywords=["ai", "neural networks", "transformers", "deep learning"],
            min_rating=0.0,
            limit=10,
        )
        ranked_ids = [r["book"]["id"] for r in res["recommendations"]]

        # Book #5 (higher raw score) must rank ahead of Book #1 even though both clamp to 99% display
        self.assertEqual(ranked_ids[0], 5)
        self.assertEqual(res["recommendations"][0]["match_score"], 99)
        self.assertEqual(res["recommendations"][1]["match_score"], 99)
        self.assertGreater(
            res["recommendations"][0]["raw_score"],
            res["recommendations"][1]["raw_score"],
        )

        # "Railway Track Maintenance" must NOT match keyword "ai" when searching only keyword=["ai"]
        ai_only = rec.recommend_by_preferences(keywords=["ai"], limit=10)
        ai_ids = {r["book"]["id"] for r in ai_only["recommendations"]}
        self.assertNotIn(2, ai_ids)
        self.assertIn(6, ai_ids)  # Unrated paper included when min_rating == 0

        # When min_rating > 0, unrated paper (#6) is excluded consistently
        rated_only = rec.recommend_by_preferences(keywords=["ai"], min_rating=3.5, limit=10)
        self.assertNotIn(6, {r["book"]["id"] for r in rated_only["recommendations"]})

        # Non-matching keyword triggers explicit fallback + empty_reason instead of silent []
        no_hit = rec.recommend_by_preferences(keywords=["nonexistentquantumxyz"], limit=3)
        self.assertTrue(no_hit["fallback_used"])
        self.assertTrue(bool(no_hit["empty_reason"]))
        self.assertGreater(len(no_hit["recommendations"]), 0)

    def test_api_title_edit_and_debug_verify_endpoint(self) -> None:
        with TestClient(app) as client:
            created = client.post(
                "/api/books",
                json={
                    "isbn": "9780007776665",
                    "title": "Temporary Alpha Monograph",
                    "author": "A. Researcher",
                    "category": "Robotics & Autonomous Systems",
                    "keywords": ["robotics", "control"],
                    "total_copies": 2,
                },
            )
            self.assertEqual(created.status_code, 200)
            bid = created.json()["book"]["id"]

            try:
                # Edit the title via PUT /api/books/{id}
                updated = client.put(
                    f"/api/books/{bid}",
                    json={"title": "Temporary Omega Monograph"},
                )
                self.assertEqual(updated.status_code, 200)

                # Old title must not remain as a stale node; new title must be searchable
                old_hit = client.get(
                    "/api/search",
                    params={"q": "Temporary Alpha Monograph", "method": "bst", "field": "title"},
                ).json()
                self.assertEqual(old_hit["results"], [])

                new_hit = client.get(
                    "/api/search",
                    params={"q": "Temporary Omega Monograph", "method": "bst", "field": "title"},
                ).json()
                self.assertEqual([b["id"] for b in new_hit["results"]], [bid])

                verify = client.get("/api/dsa/verify").json()
                self.assertTrue(verify["avl_balanced"])
                self.assertTrue(verify["sizes_synchronized"])

                # Issue 6: Direct API borrow with invalid USN must be rejected (422) by Pydantic
                bad_usn = client.post(
                    "/api/circulation/borrow",
                    json={
                        "book_id": bid,
                        "borrower_name": "Direct Caller",
                        "borrower_id": "XX",
                        "days": 7,
                    },
                )
                self.assertEqual(bad_usn.status_code, 422)

                # Valid lowercase USN is normalized to uppercase and accepted
                good_usn = client.post(
                    "/api/circulation/borrow",
                    json={
                        "book_id": bid,
                        "borrower_name": "Aarav Sharma",
                        "borrower_id": "1bi25ri007",
                        "days": 7,
                    },
                )
                self.assertEqual(good_usn.status_code, 200)
                self.assertEqual(good_usn.json()["record"]["borrower_id"], "1BI25RI007")

                # Structure Explorer overview returns tree depth, rotations & probe highlights
                overview = client.get("/api/dsa/overview", params={"q": "Temporary"}).json()
                self.assertIn("bst_rotations", overview)
                self.assertIn("bst_avl_balanced", overview)
                self.assertIsNotNone(overview["bst_tree"])
                self.assertIsNotNone(overview["probe_summary"])
            finally:
                del_res = client.delete(f"/api/books/{bid}")
                self.assertEqual(del_res.status_code, 200)
                verify_after = client.get("/api/dsa/verify").json()
                self.assertTrue(verify_after["avl_balanced"])
                self.assertTrue(verify_after["sizes_synchronized"])


if __name__ == "__main__":
    unittest.main()
