"""Focused unit tests for Doubly Linked List and Classical Searching Algorithms."""

from __future__ import annotations

import unittest

from backend.dsa_structures import (
    BookLinkedList,
    ClassicalSearchAlgorithms,
    normalize_text,
)


def _sample_books() -> list[dict]:
    raw = [
        {"id": 1, "isbn": "9780001", "title": "Algorithms Unlocked", "author": "Cormen", "category": "CS", "keywords": ["algorithms"]},
        {"id": 2, "isbn": "9780002", "title": "Deep Learning", "author": "Goodfellow", "category": "AI", "keywords": ["neural networks"]},
        {"id": 3, "isbn": "9780003", "title": "Deep Learning", "author": "Chollet", "category": "AI", "keywords": ["keras"]},
        {"id": 4, "isbn": "9780004", "title": "Modern Robotics", "author": "Lynch", "category": "Robotics", "keywords": ["kinematics"]},
        {"id": 5, "isbn": "9780005", "title": "Zero to One", "author": "Thiel", "category": "Business", "keywords": ["startups"]},
    ]
    return raw


class TestLinkedListAndClassicalSearch(unittest.TestCase):
    def _verify_dll_pointers(self, dll: BookLinkedList) -> list[int]:
        if dll.size == 0:
            self.assertIsNone(dll.head)
            self.assertIsNone(dll.tail)
            return []

        self.assertIsNone(dll.head.prev)
        self.assertIsNone(dll.tail.next)

        forward_ids: list[int] = []
        curr = dll.head
        prev_node = None
        while curr is not None:
            self.assertIs(curr.prev, prev_node)
            forward_ids.append(curr.book["id"])
            prev_node = curr
            curr = curr.next

        self.assertIs(prev_node, dll.tail)
        self.assertEqual(len(forward_ids), dll.size)
        return forward_ids

    def test_empty_catalog_across_all_search_algorithms(self) -> None:
        dll = BookLinkedList()
        self.assertEqual(dll.search("Deep")["results"], [])
        self.assertFalse(dll.delete_by_id(99))

        self.assertEqual(ClassicalSearchAlgorithms.binary_search([], "Deep")["results"], [])
        self.assertEqual(ClassicalSearchAlgorithms.jump_search([], "Deep")["results"], [])
        self.assertEqual(ClassicalSearchAlgorithms.linear_search([], "Deep")["results"], [])
        self.assertEqual(
            ClassicalSearchAlgorithms.python_builtin_bisect([], [], "Deep")["results"], []
        )

    def test_doubly_linked_list_head_middle_tail_deletions(self) -> None:
        dll = BookLinkedList()
        books = _sample_books()
        for b in books[1:]:
            dll.append(b)
        dll.prepend(books[0])

        self.assertEqual(self._verify_dll_pointers(dll), [1, 2, 3, 4, 5])

        # Delete head (#1), middle (#3), and tail (#5)
        self.assertTrue(dll.delete_by_id(1))
        self.assertEqual(self._verify_dll_pointers(dll), [2, 3, 4, 5])

        self.assertTrue(dll.delete_by_id(3))
        self.assertEqual(self._verify_dll_pointers(dll), [2, 4, 5])

        self.assertTrue(dll.delete_by_id(5))
        self.assertEqual(self._verify_dll_pointers(dll), [2, 4])

        # Exact ISBN search triggers early pointer-chase exit on #2
        isbn_res = dll.search("9780002", field="isbn")
        self.assertEqual(len(isbn_res["results"]), 1)
        self.assertEqual(isbn_res["nodes_visited"], 1)

    def test_duplicate_titles_and_boundaries_in_sorted_searches(self) -> None:
        books = _sample_books()
        sorted_books = sorted(books, key=lambda b: (normalize_text(b["title"]), b["id"]))
        sorted_keys = [normalize_text(b["title"]) for b in sorted_books]

        # Duplicate title "Deep Learning" (#2 and #3)
        for res in (
            ClassicalSearchAlgorithms.binary_search(sorted_books, "Deep Learning"),
            ClassicalSearchAlgorithms.jump_search(sorted_books, "Deep Learning"),
            ClassicalSearchAlgorithms.python_builtin_bisect(sorted_books, sorted_keys, "Deep Learning"),
        ):
            self.assertEqual([b["id"] for b in res["results"]], [2, 3])

        # First boundary ("Algorithms Unlocked") & last boundary ("Zero to One")
        self.assertEqual(
            ClassicalSearchAlgorithms.binary_search(sorted_books, "Algorithms")["results"][0]["id"], 1
        )
        self.assertEqual(
            ClassicalSearchAlgorithms.jump_search(sorted_books, "Zero")["results"][0]["id"], 5
        )


if __name__ == "__main__":
    unittest.main()
