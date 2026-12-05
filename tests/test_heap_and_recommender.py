"""Focused unit tests for Binary MaxHeap ordering and BookRecommendationEngine."""

from __future__ import annotations

import random
import unittest

from backend.dsa_structures import MaxHeap
from backend.recommender import BookRecommendationEngine


class TestMaxHeapAndRecommender(unittest.TestCase):
    def test_empty_heap_behavior(self) -> None:
        heap = MaxHeap()
        self.assertEqual(len(heap), 0)
        self.assertIsNone(heap.pop_max())
        self.assertEqual(heap.pop_top_k(10), [])

    def test_strict_max_heap_ordering_and_tie_breaking(self) -> None:
        rng = random.Random(101)
        heap = MaxHeap()
        scores = [round(rng.uniform(1.0, 99.9), 2) for _ in range(150)]
        for idx, sc in enumerate(scores, start=1):
            heap.push(sc, idx, {"id": idx, "score": sc})

        extracted = [heap.pop_max()["score"] for _ in range(150)]
        self.assertEqual(extracted, sorted(scores, reverse=True))
        self.assertEqual(len(heap), 0)

        # Deterministic tie-breaking: identical scores pop smaller book_id first
        tie_heap = MaxHeap()
        tie_heap.push(80.0, 30, {"id": 30})
        tie_heap.push(80.0, 5, {"id": 5})
        tie_heap.push(80.0, 12, {"id": 12})
        self.assertEqual([x["id"] for x in tie_heap.pop_top_k(10)], [5, 12, 30])

    def test_recommender_empty_and_availability_filtering(self) -> None:
        rec = BookRecommendationEngine()
        rec.rebuild([])
        self.assertEqual(rec.recommend_for_book(1)["recommendations"], [])
        self.assertEqual(rec.recommend_by_preferences(categories=["Robotics"])["recommendations"], [])

        sample_catalog = [
            {
                "id": 1,
                "title": "Probabilistic Robotics",
                "author": "Sebastian Thrun",
                "category": "Robotics & Autonomous Systems",
                "keywords": ["slam", "kalman filter", "robotics"],
                "rating": 4.7,
                "available_copies": 3,
            },
            {
                "id": 2,
                "title": "SLAM for Autonomous Mobile Robots",
                "author": "R. Siegwart",
                "category": "Robotics & Autonomous Systems",
                "keywords": ["slam", "kalman filter", "autonomous"],
                "rating": 4.5,
                "available_copies": 0,  # Checked out
            },
            {
                "id": 3,
                "title": "Modern Control for Robotics",
                "author": "K. Lynch",
                "category": "Robotics & Autonomous Systems",
                "keywords": ["robotics", "control"],
                "rating": 4.4,
                "available_copies": 2,
            },
        ]
        rec.rebuild(sample_catalog)

        # #2 shares rare keywords ("slam", "kalman filter") so it ranks #1 normally
        all_recs = rec.recommend_for_book(1, limit=5, available_only=False)["recommendations"]
        self.assertEqual(all_recs[0]["book"]["id"], 2)

        # With available_only=True, checked-out #2 is filtered out cleanly
        avail_recs = rec.recommend_for_book(1, limit=5, available_only=True)["recommendations"]
        self.assertEqual([r["book"]["id"] for r in avail_recs], [3])


if __name__ == "__main__":
    unittest.main()
