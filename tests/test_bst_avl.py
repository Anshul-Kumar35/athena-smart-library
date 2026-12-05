"""Focused unit tests for the self-balancing AVL Binary Search Tree (BookBST)."""

from __future__ import annotations

import random
import unittest

from backend.dsa_structures import BookBST


def _make_book(bid: int, title: str, author: str = "Author") -> dict:
    return {
        "id": bid,
        "isbn": f"9780000{bid:06d}",
        "title": title,
        "author": author,
        "category": "Engineering & Core Textbooks",
        "keywords": ["algorithms", "trees"],
    }


class TestAVLBinarySearchTree(unittest.TestCase):
    def test_empty_catalog_operations(self) -> None:
        bst = BookBST()
        self.assertEqual(bst.size, 0)
        self.assertEqual(bst.height(), 0)
        self.assertTrue(bst.is_avl_balanced())
        self.assertEqual(bst.inorder_traversal(), [])
        self.assertFalse(bst.delete("Nonexistent", 1))

        res = bst.search("Robotics")
        self.assertEqual(res["results"], [])
        self.assertEqual(res["nodes_visited"], 0)

    def test_adversarial_sorted_insertions_stay_logarithmic(self) -> None:
        """Inserting 200 strictly sorted items into an un-rebalanced BST gives height 200;
        our AVL rotations must keep height <= 9 and |BF| <= 1 at every node."""
        bst = BookBST()
        for i in range(1, 201):
            bst.insert(_make_book(i, f"Book Title {i:04d}"))

        self.assertEqual(bst.size, 200)
        self.assertGreater(bst.rotations, 100)
        self.assertLessEqual(bst.height(), 9)
        self.assertTrue(bst.is_avl_balanced())

        ordered_ids = [b["id"] for b in bst.inorder_traversal(limit=500)]
        self.assertEqual(ordered_ids, list(range(1, 201)))

    def test_double_rotations_lr_and_rl(self) -> None:
        # Left-Right (LR) case: C -> A -> B
        bst_lr = BookBST()
        for bid, t in [(3, "Charlie"), (1, "Alpha"), (2, "Bravo")]:
            bst_lr.insert(_make_book(bid, t))
        self.assertEqual(bst_lr.height(), 2)
        self.assertEqual(bst_lr.root.book["title"], "Bravo")
        self.assertTrue(bst_lr.is_avl_balanced())

        # Right-Left (RL) case: A -> C -> B
        bst_rl = BookBST()
        for bid, t in [(1, "Alpha"), (3, "Charlie"), (2, "Bravo")]:
            bst_rl.insert(_make_book(bid, t))
        self.assertEqual(bst_rl.height(), 2)
        self.assertEqual(bst_rl.root.book["title"], "Bravo")
        self.assertTrue(bst_rl.is_avl_balanced())

    def test_duplicate_titles_preserved_and_selectively_deleted(self) -> None:
        bst = BookBST()
        ed1 = _make_book(10, "Introduction to Robotics", "John J. Craig")
        ed2 = _make_book(25, "Introduction to Robotics", "Saeed B. Niku")
        ed3 = _make_book(42, "Introduction to Robotics", "H. Asada")

        for b in (ed2, ed1, ed3):
            bst.insert(b)

        self.assertEqual(bst.size, 3)
        self.assertTrue(bst.is_avl_balanced())

        hits = bst.search("Introduction to Robotics")["results"]
        self.assertEqual([b["id"] for b in hits], [10, 25, 42])

        # Delete middle edition (#25); #10 and #42 must remain intact
        self.assertTrue(bst.delete("Introduction to Robotics", 25))
        self.assertEqual(bst.size, 2)
        self.assertTrue(bst.is_avl_balanced())
        remaining_ids = [b["id"] for b in bst.search("Introduction to Robotics")["results"]]
        self.assertEqual(remaining_ids, [10, 42])

    def test_randomized_insert_and_delete_maintains_avl_invariants(self) -> None:
        rng = random.Random(42)
        items = [_make_book(i, f"Title {rng.randint(1, 50):03d}") for i in range(1, 121)]
        rng.shuffle(items)

        bst = BookBST()
        for b in items:
            bst.insert(b)
            self.assertTrue(bst.is_avl_balanced())

        self.assertEqual(bst.size, 120)

        # Delete 80 nodes (including root/internal two-child nodes) and check AVL invariant every step
        to_delete = items[:80]
        for b in to_delete:
            ok = bst.delete(b["title"], b["id"])
            self.assertTrue(ok)
            self.assertTrue(bst.is_avl_balanced())

        self.assertEqual(bst.size, 40)

        # Delete remaining 40 nodes down to empty tree
        for b in items[80:]:
            self.assertTrue(bst.delete(b["title"], b["id"]))
        self.assertEqual(bst.size, 0)
        self.assertIsNone(bst.root)
        self.assertEqual(bst.height(), 0)


if __name__ == "__main__":
    unittest.main()
