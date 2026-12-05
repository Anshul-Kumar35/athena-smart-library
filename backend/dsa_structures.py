"""Core Data Structures & Algorithms (BST, Doubly Linked List, Classical Searches, Max-Heap).

Implemented from scratch with step-by-step instrumentation for live visualization
and empirical algorithm benchmarking in the Smart Library System.
"""

from __future__ import annotations

import bisect
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any, Optional


def normalize_text(text: str) -> str:
    """Normalize text for case-insensitive lexicographical comparisons."""
    return re.sub(r"\s+", " ", str(text or "").strip().lower())


# ============================================================================
# 1. SELF-BALANCING AVL BINARY SEARCH TREE (BookBST)
# ============================================================================


@dataclass
class BSTNode:
    """Node in the self-balancing AVL Binary Search Tree keyed by (normalized_title, book_id)."""

    key: str
    book: dict[str, Any]
    left: Optional["BSTNode"] = None
    right: Optional["BSTNode"] = None
    node_height: int = 1


class BookBST:
    """Self-balancing AVL Binary Search Tree indexing books by (normalized_title, id).

    Maintains |height(left) - height(right)| <= 1 at every node via LL, RR, LR, and RL
    rotations during dynamic insertions and deletions, guaranteeing O(log n) height.
    """

    def __init__(self) -> None:
        self.root: Optional[BSTNode] = None
        self.size: int = 0
        self.rotations: int = 0

    @staticmethod
    def make_key(book: dict[str, Any]) -> str:
        return normalize_text(book.get("title", ""))

    @staticmethod
    def _nh(node: Optional[BSTNode]) -> int:
        return node.node_height if node is not None else 0

    @classmethod
    def _update_height(cls, node: BSTNode) -> None:
        node.node_height = 1 + max(cls._nh(node.left), cls._nh(node.right))

    @classmethod
    def _balance_factor(cls, node: Optional[BSTNode]) -> int:
        if node is None:
            return 0
        return cls._nh(node.left) - cls._nh(node.right)

    def _rotate_right(self, y: BSTNode) -> BSTNode:
        x = y.left
        assert x is not None
        t2 = x.right
        x.right = y
        y.left = t2
        self._update_height(y)
        self._update_height(x)
        self.rotations += 1
        return x

    def _rotate_left(self, x: BSTNode) -> BSTNode:
        y = x.right
        assert y is not None
        t2 = y.left
        y.left = x
        x.right = t2
        self._update_height(x)
        self._update_height(y)
        self.rotations += 1
        return y

    def _rebalance(self, node: BSTNode) -> BSTNode:
        self._update_height(node)
        bf = self._balance_factor(node)

        # Left-heavy
        if bf > 1:
            if self._balance_factor(node.left) < 0 and node.left is not None:
                node.left = self._rotate_left(node.left)  # LR case
            return self._rotate_right(node)  # LL case

        # Right-heavy
        if bf < -1:
            if self._balance_factor(node.right) > 0 and node.right is not None:
                node.right = self._rotate_right(node.right)  # RL case
            return self._rotate_left(node)  # RR case

        return node

    def clear(self) -> None:
        self.root = None
        self.size = 0
        self.rotations = 0

    def build_balanced(self, books: list[dict[str, Any]]) -> None:
        """Build a height-balanced AVL tree in O(n log n) via recursive median partitioning."""
        self.clear()
        sorted_books = sorted(
            books, key=lambda b: (self.make_key(b), int(b.get("id", 0)))
        )
        self.root = self._build_median_recursive(sorted_books, 0, len(sorted_books) - 1)
        self.size = len(sorted_books)

    def _build_median_recursive(
        self, arr: list[dict[str, Any]], low: int, high: int
    ) -> Optional[BSTNode]:
        if low > high:
            return None
        mid = (low + high) // 2
        book = arr[mid]
        node = BSTNode(key=self.make_key(book), book=book)
        node.left = self._build_median_recursive(arr, low, mid - 1)
        node.right = self._build_median_recursive(arr, mid + 1, high)
        self._update_height(node)
        return node

    def insert(self, book: dict[str, Any]) -> None:
        """Dynamic O(log n) AVL insertion with automatic rotation rebalancing."""
        key = self.make_key(book)
        book_id = int(book.get("id", 0))
        inserted_new = False

        def _insert_rec(node: Optional[BSTNode]) -> BSTNode:
            nonlocal inserted_new
            if node is None:
                inserted_new = True
                return BSTNode(key=key, book=book, node_height=1)

            curr_id = int(node.book.get("id", 0))
            if (key, book_id) < (node.key, curr_id):
                node.left = _insert_rec(node.left)
            elif (key, book_id) > (node.key, curr_id):
                node.right = _insert_rec(node.right)
            else:
                node.book = book
                return node

            return self._rebalance(node)

        self.root = _insert_rec(self.root)
        if inserted_new:
            self.size += 1

    def delete(self, title: str, book_id: int) -> bool:
        """Dynamic O(log n) AVL deletion by (normalized_title, book_id) with rebalancing."""
        target_key = normalize_text(title)
        deleted = False

        def _delete_rec(node: Optional[BSTNode], k: str, bid: int) -> Optional[BSTNode]:
            nonlocal deleted
            if node is None:
                return None

            node_id = int(node.book.get("id", 0))
            if (k, bid) < (node.key, node_id):
                node.left = _delete_rec(node.left, k, bid)
            elif (k, bid) > (node.key, node_id):
                node.right = _delete_rec(node.right, k, bid)
            else:
                deleted = True
                if node.left is None:
                    return node.right
                if node.right is None:
                    return node.left

                # Replace with in-order successor (minimum in right subtree)
                succ = node.right
                while succ.left is not None:
                    succ = succ.left
                succ_key = succ.key
                succ_book = succ.book
                succ_id = int(succ_book.get("id", 0))
                node.key = succ_key
                node.book = succ_book
                node.right = _delete_rec(node.right, succ_key, succ_id)

            return self._rebalance(node)

        self.root = _delete_rec(self.root, target_key, book_id)
        if deleted:
            self.size -= 1
        return deleted

    def height(self) -> int:
        """Return exact O(1) cached height of the AVL BST."""
        return self._nh(self.root)

    def is_avl_balanced(self) -> bool:
        """Verify strict BST ordering, cached heights, and |BF| <= 1 across every node."""

        def _check(
            node: Optional[BSTNode],
            low_bound: Optional[tuple[str, int]],
            high_bound: Optional[tuple[str, int]],
        ) -> tuple[bool, int]:
            if node is None:
                return True, 0
            composite = (node.key, int(node.book.get("id", 0)))
            if low_bound is not None and composite <= low_bound:
                return False, 0
            if high_bound is not None and composite >= high_bound:
                return False, 0

            ok_l, h_l = _check(node.left, low_bound, composite)
            if not ok_l:
                return False, 0
            ok_r, h_r = _check(node.right, composite, high_bound)
            if not ok_r:
                return False, 0

            actual_h = 1 + max(h_l, h_r)
            if abs(h_l - h_r) > 1 or node.node_height != actual_h:
                return False, actual_h
            return True, actual_h

        valid, _ = _check(self.root, None, None)
        return valid

    def inorder_traversal(self, limit: int = 200) -> list[dict[str, Any]]:
        """Perform recursive Left -> Root -> Right traversal yielding sorted books."""
        results: list[dict[str, Any]] = []

        def _inorder(node: Optional[BSTNode]) -> None:
            if node is None or len(results) >= limit:
                return
            _inorder(node.left)
            if len(results) < limit:
                results.append(node.book)
            _inorder(node.right)

        _inorder(self.root)
        return results

    def search(self, query: str) -> dict[str, Any]:
        """Search BST using O(log n + k) lexicographical range pruning on title prefixes.

        If no title starts with `query` (e.g. mid-title word or author query), records the
        exact logarithmic miss path and optionally runs an annotated in-order fallback scan
        so users still see matching books while observing true BST behavior.
        """
        norm_q = normalize_text(query)
        if not norm_q:
            items = self.inorder_traversal(limit=120)
            return {
                "algorithm": "Binary Search Tree (In-Order Traversal)",
                "complexity_time": "O(n)",
                "complexity_space": "O(h)",
                "mode": "inorder_all",
                "comparisons": len(items),
                "nodes_visited": len(items),
                "elapsed_us": 0.0,
                "results": items,
                "trace": [],
            }

        low_key = norm_q
        high_key = norm_q + "\uffff"

        trace: list[dict[str, Any]] = []
        prefix_matches: list[dict[str, Any]] = []
        comparisons = 0
        nodes_visited = 0

        t0 = time.perf_counter_ns()

        def _pruned_bst_range(node: Optional[BSTNode], depth: int) -> None:
            nonlocal comparisons, nodes_visited
            if node is None:
                return

            nodes_visited += 1
            comparisons += 1

            is_match = low_key <= node.key <= high_key
            if node.key < low_key:
                decision = "prune_left -> go_right"
            elif node.key > high_key:
                decision = "prune_right -> go_left"
            else:
                decision = "prefix_match -> explore_overlap"

            if len(trace) < 28:
                trace.append(
                    {
                        "step": nodes_visited,
                        "book_id": node.book["id"],
                        "title": node.book["title"],
                        "depth": depth,
                        "key": node.key,
                        "matched": is_match,
                        "decision": decision,
                    }
                )

            # Only recurse left if keys >= low_key can exist in left subtree
            if node.key >= low_key:
                _pruned_bst_range(node.left, depth + 1)

            if is_match:
                prefix_matches.append(node.book)

            # Only recurse right if keys <= high_key can exist in right subtree
            if node.key <= high_key:
                _pruned_bst_range(node.right, depth + 1)

        _pruned_bst_range(self.root, 0)
        elapsed_prefix_us = (time.perf_counter_ns() - t0) / 1000.0

        if prefix_matches:
            return {
                "algorithm": "Binary Search Tree (Pruned Prefix/Exact Search)",
                "complexity_time": "O(log n + k)",
                "complexity_space": "O(h)",
                "mode": "bst_pruned_logarithmic",
                "comparisons": comparisons,
                "nodes_visited": nodes_visited,
                "tree_height": self.height(),
                "elapsed_us": round(elapsed_prefix_us, 2),
                "results": prefix_matches,
                "trace": trace,
            }

        # Annotated fallback: logarithmic prefix probe missed -> in-order substring check
        fallback_matches: list[dict[str, Any]] = []
        t1 = time.perf_counter_ns()
        inorder_comparisons = 0

        def _inorder_contains(node: Optional[BSTNode]) -> None:
            nonlocal inorder_comparisons
            if node is None:
                return
            _inorder_contains(node.left)
            inorder_comparisons += 1
            b = node.book
            haystack = f"{b['title']} {b['author']} {b['category']} {' '.join(b.get('keywords', []))}".lower()
            if norm_q in haystack:
                fallback_matches.append(b)
            _inorder_contains(node.right)

        _inorder_contains(self.root)
        elapsed_total_us = elapsed_prefix_us + ((time.perf_counter_ns() - t1) / 1000.0)

        return {
            "algorithm": "BST Prefix Probe O(log n) + In-Order Subtree Scan",
            "complexity_time": "O(log n) → O(n)",
            "complexity_space": "O(h)",
            "mode": "bst_probe_then_inorder",
            "bst_probe_comparisons": comparisons,
            "comparisons": comparisons + inorder_comparisons,
            "nodes_visited": nodes_visited,
            "tree_height": self.height(),
            "elapsed_us": round(elapsed_total_us, 2),
            "results": fallback_matches,
            "trace": trace,
        }

    def get_tree_snapshot(
        self, max_depth: int = 3, highlight_ids: Optional[set[int]] = None
    ) -> Optional[dict[str, Any]]:
        """Serialize top levels of the live BST for interactive SVG/DOM visualization."""
        hl = highlight_ids or set()

        def _serialize(node: Optional[BSTNode], depth: int) -> Optional[dict[str, Any]]:
            if node is None or depth > max_depth:
                return None
            bid = int(node.book["id"])
            return {
                "book_id": bid,
                "title": node.book["title"],
                "short_title": (
                    node.book["title"][:20] + "…"
                    if len(node.book["title"]) > 21
                    else node.book["title"]
                ),
                "depth": depth,
                "highlighted": bid in hl,
                "left": _serialize(node.left, depth + 1),
                "right": _serialize(node.right, depth + 1),
            }

        return _serialize(self.root, 0)


# ============================================================================
# 2. DOUBLY LINKED LIST (BookLinkedList)
# ============================================================================


class DLLNode:
    """Doubly Linked List Node holding a library book reference and bidirectional pointers."""

    __slots__ = ("book", "prev", "next")

    def __init__(self, book: dict[str, Any]) -> None:
        self.book: dict[str, Any] = book
        self.prev: Optional["DLLNode"] = None
        self.next: Optional["DLLNode"] = None


class BookLinkedList:
    """Doubly Linked List supporting O(1) head/tail insertion, bidirectional traversal, and search."""

    def __init__(self) -> None:
        self.head: Optional[DLLNode] = None
        self.tail: Optional[DLLNode] = None
        self.size: int = 0

    def clear(self) -> None:
        self.head = None
        self.tail = None
        self.size = 0

    def append(self, book: dict[str, Any]) -> None:
        """Insert a book node at the tail of the Doubly Linked List in O(1)."""
        node = DLLNode(book)
        if self.tail is None:
            self.head = self.tail = node
        else:
            node.prev = self.tail
            self.tail.next = node
            self.tail = node
        self.size += 1

    def prepend(self, book: dict[str, Any]) -> None:
        """Insert a book node at the head of the Doubly Linked List in O(1)."""
        node = DLLNode(book)
        if self.head is None:
            self.head = self.tail = node
        else:
            node.next = self.head
            self.head.prev = node
            self.head = node
        self.size += 1

    def update_by_id(self, book_id: int, updated_book: dict[str, Any]) -> bool:
        """Traverse list to update book payload in-place."""
        curr = self.head
        while curr is not None:
            if int(curr.book["id"]) == book_id:
                curr.book = updated_book
                return True
            curr = curr.next
        return False

    def delete_by_id(self, book_id: int) -> bool:
        """Delete node matching book_id by relinking prev/next pointers."""
        curr = self.head
        while curr is not None:
            if int(curr.book["id"]) == book_id:
                if curr.prev is not None:
                    curr.prev.next = curr.next
                else:
                    self.head = curr.next

                if curr.next is not None:
                    curr.next.prev = curr.prev
                else:
                    self.tail = curr.prev

                curr.prev = None
                curr.next = None
                self.size -= 1
                return True
            curr = curr.next
        return False

    def search(self, query: str, field: str = "all") -> dict[str, Any]:
        """Sequential pointer-chasing search from head -> tail across Doubly Linked List."""
        norm_q = normalize_text(query)
        t0 = time.perf_counter_ns()

        results: list[dict[str, Any]] = []
        trace: list[dict[str, Any]] = []
        comparisons = 0
        hops = 0

        curr = self.head
        while curr is not None:
            hops += 1
            comparisons += 1
            b = curr.book

            if not norm_q:
                matched = True
                matched_on = "all"
            else:
                matched, matched_on = _match_book_field(b, norm_q, field)

            if matched:
                results.append(b)

            if len(trace) < 24 or (matched and len(trace) < 35):
                trace.append(
                    {
                        "hop": hops,
                        "book_id": b["id"],
                        "title": b["title"],
                        "author": b["author"],
                        "matched": matched,
                        "matched_on": matched_on if matched else None,
                        "has_prev": curr.prev is not None,
                        "has_next": curr.next is not None,
                    }
                )

            # Early termination if searching exact unique ISBN
            if field == "isbn" and matched and norm_q == normalize_text(b["isbn"]):
                break

            curr = curr.next

        elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
        return {
            "algorithm": "Doubly Linked List Sequential Traversal",
            "complexity_time": "O(n)",
            "complexity_space": "O(1) auxiliary",
            "mode": "linked_list_head_to_tail",
            "comparisons": comparisons,
            "nodes_visited": hops,
            "list_size": self.size,
            "elapsed_us": round(elapsed_us, 2),
            "results": results,
            "trace": trace,
        }

    def get_chain_snapshot(
        self, limit: int = 12, highlight_ids: Optional[set[int]] = None
    ) -> dict[str, Any]:
        """Return first `limit` nodes plus tail summary for UI visualization."""
        hl = highlight_ids or set()
        nodes: list[dict[str, Any]] = []
        curr = self.head
        idx = 0
        while curr is not None and idx < limit:
            bid = int(curr.book["id"])
            nodes.append(
                {
                    "index": idx,
                    "book_id": bid,
                    "title": curr.book["title"],
                    "short_title": (
                        curr.book["title"][:18] + "…"
                        if len(curr.book["title"]) > 19
                        else curr.book["title"]
                    ),
                    "prev_id": int(curr.prev.book["id"]) if curr.prev else None,
                    "next_id": int(curr.next.book["id"]) if curr.next else None,
                    "highlighted": bid in hl,
                }
            )
            curr = curr.next
            idx += 1

        return {
            "size": self.size,
            "head_title": self.head.book["title"] if self.head else None,
            "tail_title": self.tail.book["title"] if self.tail else None,
            "nodes": nodes,
            "truncated": self.size > limit,
        }


# ============================================================================
# 3. CLASSICAL SEARCHING ALGORITHMS (Binary Search, Jump Search, Linear Search)
# ============================================================================


def _match_book_field(
    book: dict[str, Any], norm_q: str, field: str = "all"
) -> tuple[bool, str]:
    """Check whether `book` matches `norm_q` in the requested search field."""
    title_l = normalize_text(book.get("title", ""))
    author_l = normalize_text(book.get("author", ""))
    cat_l = normalize_text(book.get("category", ""))
    isbn_l = normalize_text(book.get("isbn", ""))
    kws_l = " ".join(book.get("keywords", [])).lower()

    if field == "title":
        return (norm_q in title_l), "title"
    if field == "author":
        return (norm_q in author_l), "author"
    if field == "category":
        return (norm_q in cat_l), "category"
    if field == "keyword":
        return (norm_q in kws_l), "keyword"
    if field == "isbn":
        clean_q = re.sub(r"[^0-9x]", "", norm_q)
        return (bool(clean_q) and clean_q in isbn_l), "isbn"

    if norm_q in title_l:
        return True, "title"
    if norm_q in author_l:
        return True, "author"
    if norm_q in kws_l:
        return True, "keyword"
    if norm_q in cat_l:
        return True, "category"
    if norm_q in isbn_l:
        return True, "isbn"
    return False, ""


class ClassicalSearchAlgorithms:
    """Array-based classical searching algorithms: Binary Search, Jump Search, Linear Search."""

    @staticmethod
    def binary_search(
        sorted_books: list[dict[str, Any]], query: str
    ) -> dict[str, Any]:
        """Iterative O(log n) Binary Search on title-sorted array (lower-bound prefix + expansion)."""
        norm_q = normalize_text(query)
        n = len(sorted_books)
        if not norm_q:
            return {
                "algorithm": "Binary Search (Sorted Title Array)",
                "complexity_time": "O(log n)",
                "complexity_space": "O(1)",
                "mode": "sorted_array_view",
                "comparisons": 0,
                "nodes_visited": 0,
                "elapsed_us": 0.0,
                "results": sorted_books,
                "trace": [],
            }

        t0 = time.perf_counter_ns()
        low = 0
        high = n - 1
        first_idx = n
        comparisons = 0
        trace: list[dict[str, Any]] = []

        # Lower-bound Binary Search for first title >= norm_q
        while low <= high:
            mid = (low + high) // 2
            mid_book = sorted_books[mid]
            mid_key = normalize_text(mid_book["title"])
            comparisons += 1

            is_prefix = mid_key.startswith(norm_q)
            if mid_key >= norm_q:
                first_idx = mid
                direction = "match_or_greater -> move high = mid - 1"
                trace.append(
                    {
                        "step": comparisons,
                        "low": low,
                        "mid": mid,
                        "high": high,
                        "book_id": mid_book["id"],
                        "mid_title": mid_book["title"],
                        "matched": is_prefix,
                        "decision": direction,
                    }
                )
                high = mid - 1
            else:
                direction = "smaller -> move low = mid + 1"
                trace.append(
                    {
                        "step": comparisons,
                        "low": low,
                        "mid": mid,
                        "high": high,
                        "book_id": mid_book["id"],
                        "mid_title": mid_book["title"],
                        "matched": False,
                        "decision": direction,
                    }
                )
                low = mid + 1

        results: list[dict[str, Any]] = []
        idx = first_idx
        while idx < n:
            comparisons += 1
            candidate = sorted_books[idx]
            if normalize_text(candidate["title"]).startswith(norm_q):
                results.append(candidate)
                idx += 1
            else:
                break

        elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
        if results:
            return {
                "algorithm": "Binary Search (Sorted Array O(log n))",
                "complexity_time": "O(log n + k)",
                "complexity_space": "O(1)",
                "mode": "binary_search_logarithmic",
                "comparisons": comparisons,
                "nodes_visited": len(trace),
                "array_length": n,
                "elapsed_us": round(elapsed_us, 2),
                "results": results,
                "trace": trace,
            }

        # If query wasn't a title prefix, report exact O(log n) miss trace + fallback scan
        t1 = time.perf_counter_ns()
        fallback = [
            b for b in sorted_books if _match_book_field(b, norm_q, "all")[0]
        ]
        total_us = elapsed_us + ((time.perf_counter_ns() - t1) / 1000.0)
        return {
            "algorithm": "Binary Search Probe O(log n) + Fallback Scan",
            "complexity_time": "O(log n) → O(n)",
            "complexity_space": "O(1)",
            "mode": "binary_probe_then_scan",
            "binary_probe_comparisons": comparisons,
            "comparisons": comparisons + n,
            "nodes_visited": len(trace),
            "array_length": n,
            "elapsed_us": round(total_us, 2),
            "results": fallback,
            "trace": trace,
        }

    @staticmethod
    def jump_search(
        sorted_books: list[dict[str, Any]], query: str
    ) -> dict[str, Any]:
        """O(sqrt(n)) Jump Search on sorted title array."""
        norm_q = normalize_text(query)
        n = len(sorted_books)
        if not norm_q or n == 0:
            return {
                "algorithm": "Jump Search (O(√n) Block Jump)",
                "complexity_time": "O(√n)",
                "complexity_space": "O(1)",
                "mode": "jump_search",
                "comparisons": 0,
                "nodes_visited": 0,
                "elapsed_us": 0.0,
                "results": sorted_books,
                "trace": [],
            }

        t0 = time.perf_counter_ns()
        step = max(1, int(math.isqrt(n)))
        prev = 0
        comparisons = 0
        trace: list[dict[str, Any]] = []

        # Block jump phase
        while prev < n:
            check_idx = min(prev + step, n) - 1
            check_book = sorted_books[check_idx]
            check_key = normalize_text(check_book["title"])
            comparisons += 1
            trace.append(
                {
                    "step": comparisons,
                    "phase": "block_jump",
                    "block_start": prev,
                    "check_idx": check_idx,
                    "book_id": check_book["id"],
                    "title": check_book["title"],
                    "matched": check_key.startswith(norm_q),
                    "decision": (
                        f"jump +{step}"
                        if check_key < norm_q
                        else f"target block [{prev}..{check_idx}] found"
                    ),
                }
            )
            if check_key >= norm_q:
                break
            prev += step

        # Linear scan inside candidate block and continuing while prefix holds
        results: list[dict[str, Any]] = []
        scan_idx = min(prev, n)
        while scan_idx < n:
            comparisons += 1
            b = sorted_books[scan_idx]
            b_key = normalize_text(b["title"])
            is_pref = b_key.startswith(norm_q)
            if len(trace) < 28:
                trace.append(
                    {
                        "step": comparisons,
                        "phase": "block_linear_scan",
                        "check_idx": scan_idx,
                        "book_id": b["id"],
                        "title": b["title"],
                        "matched": is_pref,
                        "decision": "collect_match" if is_pref else "scan_next",
                    }
                )
            if is_pref:
                results.append(b)
            elif b_key > norm_q and results:
                break
            elif b_key > norm_q + "\uffff":
                break
            scan_idx += 1

        used_fallback = False
        if not results:
            results = [b for b in sorted_books if _match_book_field(b, norm_q, "all")[0]]
            comparisons += n
            used_fallback = True

        elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
        return {
            "algorithm": "Jump Search (Sorted Block Stride O(√n))",
            "complexity_time": "O(√n) → O(n)" if used_fallback else "O(√n + k)",
            "complexity_space": "O(1)",
            "mode": "jump_search",
            "block_size": step,
            "comparisons": comparisons,
            "nodes_visited": len(trace),
            "elapsed_us": round(elapsed_us, 2),
            "results": results,
            "trace": trace,
        }

    @staticmethod
    def linear_search(
        books: list[dict[str, Any]], query: str, field: str = "all"
    ) -> dict[str, Any]:
        """Full O(n) Linear Search scanning multi-attribute book records with relevance scoring."""
        norm_q = normalize_text(query)
        t0 = time.perf_counter_ns()
        comparisons = 0
        scored_hits: list[tuple[int, dict[str, Any]]] = []
        trace: list[dict[str, Any]] = []

        for idx, book in enumerate(books):
            comparisons += 1
            if not norm_q:
                scored_hits.append((100, book))
                continue

            matched, matched_on = _match_book_field(book, norm_q, field)
            if matched:
                # Score exact/prefix title matches highest
                t_norm = normalize_text(book["title"])
                score = 50
                if t_norm == norm_q:
                    score = 100
                elif t_norm.startswith(norm_q):
                    score = 85
                elif matched_on == "title":
                    score = 75
                elif matched_on == "author":
                    score = 65
                elif matched_on == "keyword":
                    score = 60
                scored_hits.append((score, book))

            if len(trace) < 20 or (matched and len(trace) < 32):
                trace.append(
                    {
                        "step": idx + 1,
                        "index": idx,
                        "book_id": book["id"],
                        "title": book["title"],
                        "matched": matched,
                        "matched_on": matched_on if matched else None,
                    }
                )

        scored_hits.sort(key=lambda pair: (-pair[0], normalize_text(pair[1]["title"])))
        elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
        return {
            "algorithm": "Linear Search (Multi-Field Sequential Scan)",
            "complexity_time": "O(n)",
            "complexity_space": "O(1)",
            "mode": "linear_scan",
            "comparisons": comparisons,
            "nodes_visited": len(books),
            "elapsed_us": round(elapsed_us, 2),
            "results": [b for _, b in scored_hits],
            "trace": trace,
        }

    @staticmethod
    def python_builtin_bisect(
        sorted_books: list[dict[str, Any]],
        sorted_keys: list[str],
        query: str,
    ) -> dict[str, Any]:
        """Reference baseline using Python's C-accelerated bisect.bisect_left + list comprehension."""
        norm_q = normalize_text(query)
        n = len(sorted_books)
        if not norm_q:
            return {
                "algorithm": "Python Built-in (bisect_left / list-comp)",
                "complexity_time": "O(log n + k) [C-ext]",
                "complexity_space": "O(1)",
                "mode": "python_builtin",
                "comparisons": 0,
                "nodes_visited": 0,
                "elapsed_us": 0.0,
                "results": sorted_books,
                "trace": [],
            }

        t0 = time.perf_counter_ns()
        idx = bisect.bisect_left(sorted_keys, norm_q)
        hi = bisect.bisect_right(sorted_keys, norm_q + "\uffff", lo=idx)
        results = sorted_books[idx:hi]
        approx_comp = (math.ceil(math.log2(n + 1)) if n > 0 else 0) + len(results)

        used_fallback = False
        if not results:
            results = [b for b in sorted_books if _match_book_field(b, norm_q, "all")[0]]
            approx_comp += n
            used_fallback = True

        elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
        return {
            "algorithm": "Python Built-in (C bisect / list-comp)",
            "complexity_time": "O(log n) → O(n) [C]" if used_fallback else "O(log n + k) [C]",
            "complexity_space": "O(1)",
            "mode": "python_builtin",
            "comparisons": approx_comp,
            "nodes_visited": approx_comp,
            "elapsed_us": round(elapsed_us, 2),
            "results": results,
            "trace": [],
        }


# ============================================================================
# 4. CUSTOM BINARY MAX-HEAP (For Top-K Book Recommendations)
# ============================================================================


class MaxHeap:
    """From-scratch Binary Max-Heap storing (score, tie_breaker, payload) tuples."""

    def __init__(self) -> None:
        self._data: list[tuple[float, int, dict[str, Any]]] = []

    def __len__(self) -> int:
        return len(self._data)

    def push(self, score: float, book_id: int, payload: dict[str, Any]) -> None:
        """Insert item into Max-Heap in O(log n)."""
        self._data.append((score, -book_id, payload))
        self._sift_up(len(self._data) - 1)

    def pop_max(self) -> Optional[dict[str, Any]]:
        """Extract maximum-scoring item in O(log n)."""
        if not self._data:
            return None
        top = self._data[0][2]
        last = self._data.pop()
        if self._data:
            self._data[0] = last
            self._sift_down(0)
        return top

    def pop_top_k(self, k: int) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        while self._data and len(results) < k:
            item = self.pop_max()
            if item is not None:
                results.append(item)
        return results

    def _sift_up(self, idx: int) -> None:
        while idx > 0:
            parent = (idx - 1) // 2
            if self._data[idx][:2] > self._data[parent][:2]:
                self._data[idx], self._data[parent] = self._data[parent], self._data[idx]
                idx = parent
            else:
                break

    def _sift_down(self, idx: int) -> None:
        n = len(self._data)
        while True:
            largest = idx
            left = 2 * idx + 1
            right = 2 * idx + 2
            if left < n and self._data[left][:2] > self._data[largest][:2]:
                largest = left
            if right < n and self._data[right][:2] > self._data[largest][:2]:
                largest = right
            if largest != idx:
                self._data[idx], self._data[largest] = self._data[largest], self._data[idx]
                idx = largest
            else:
                break


# ============================================================================
# 5. UNIFIED LIBRARY DSA ENGINE
# ============================================================================


class LibraryDSAEngine:
    """Maintains synchronized AVL BST, Doubly Linked List, and Sorted Array over SQLite books."""

    def __init__(self) -> None:
        self.bst = BookBST()
        self.linked_list = BookLinkedList()
        self.raw_books: list[dict[str, Any]] = []
        self.sorted_title_books: list[dict[str, Any]] = []
        self.sorted_title_keys: list[str] = []

    def rebuild(self, books: list[dict[str, Any]]) -> None:
        """Synchronize all in-memory data structures with the database catalog."""
        self.raw_books = list(books)
        self.sorted_title_books = sorted(
            books, key=lambda b: (normalize_text(b["title"]), int(b["id"]))
        )
        self.sorted_title_keys = [normalize_text(b["title"]) for b in self.sorted_title_books]
        self.bst.build_balanced(books)
        self.linked_list.clear()
        for b in books:
            self.linked_list.append(b)

    def insert_book(self, book: dict[str, Any]) -> None:
        """Incrementally insert a book using O(log n) AVL rebalancing & O(1) DLL append."""
        self.raw_books.append(book)
        key = normalize_text(book["title"])
        pos = bisect.bisect_right(self.sorted_title_keys, key)
        self.sorted_title_keys.insert(pos, key)
        self.sorted_title_books.insert(pos, book)
        self.bst.insert(book)
        self.linked_list.append(book)

    def remove_book(self, title: str, book_id: int) -> None:
        """Incrementally delete a book using O(log n) AVL rebalancing & DLL pointer relink."""
        self.raw_books = [b for b in self.raw_books if int(b["id"]) != book_id]
        self.sorted_title_books = [
            b for b in self.sorted_title_books if int(b["id"]) != book_id
        ]
        self.sorted_title_keys = [normalize_text(b["title"]) for b in self.sorted_title_books]
        self.bst.delete(title, book_id)
        self.linked_list.delete_by_id(book_id)

    def execute_search(
        self, query: str, method: str = "bst", field: str = "all"
    ) -> dict[str, Any]:
        """Dispatch search to the selected data structure or classical search algorithm."""
        m = method.lower().strip()
        if m == "bst":
            res = self.bst.search(query)
        elif m in ("linked_list", "linkedlist", "dll"):
            res = self.linked_list.search(query, field=field)
        elif m in ("binary", "binary_search"):
            res = ClassicalSearchAlgorithms.binary_search(self.sorted_title_books, query)
        elif m in ("jump", "jump_search"):
            res = ClassicalSearchAlgorithms.jump_search(self.sorted_title_books, query)
        elif m in ("python_builtin", "builtin"):
            res = ClassicalSearchAlgorithms.python_builtin_bisect(
                self.sorted_title_books, self.sorted_title_keys, query
            )
        else:
            res = ClassicalSearchAlgorithms.linear_search(self.raw_books, query, field=field)

        matched_ids = {int(b["id"]) for b in res["results"]}
        visited_ids = {
            int(step["book_id"]) for step in res.get("trace", []) if "book_id" in step
        }
        res["dsa_snapshots"] = {
            "bst_tree": self.bst.get_tree_snapshot(
                max_depth=3, highlight_ids=visited_ids | matched_ids
            ),
            "linked_list_chain": self.linked_list.get_chain_snapshot(
                limit=10, highlight_ids=matched_ids
            ),
            "bst_height": self.bst.height(),
            "bst_size": self.bst.size,
            "bst_avl_balanced": self.bst.is_avl_balanced(),
            "linked_list_size": self.linked_list.size,
        }
        return res

    def benchmark_all(self, query: str, field: str = "all", repeats: int = 20) -> dict[str, Any]:
        """Run identical search across AVL BST, Binary, Jump, Linked List, Linear, and Python Built-in."""
        reps = max(1, min(repeats, 100))

        def _timed(fn):
            t0 = time.perf_counter_ns()
            out = None
            for _ in range(reps):
                out = fn()
            avg_us = ((time.perf_counter_ns() - t0) / 1000.0) / reps
            assert out is not None
            out["elapsed_us"] = round(avg_us, 2)
            return out

        bst_res = _timed(lambda: self.bst.search(query))
        bin_res = _timed(
            lambda: ClassicalSearchAlgorithms.binary_search(self.sorted_title_books, query)
        )
        jmp_res = _timed(
            lambda: ClassicalSearchAlgorithms.jump_search(self.sorted_title_books, query)
        )
        dll_res = _timed(lambda: self.linked_list.search(query, field=field))
        lin_res = _timed(
            lambda: ClassicalSearchAlgorithms.linear_search(self.raw_books, query, field=field)
        )
        py_res = _timed(
            lambda: ClassicalSearchAlgorithms.python_builtin_bisect(
                self.sorted_title_books, self.sorted_title_keys, query
            )
        )

        runs = [
            {"key": "bst", "label": "AVL Binary Search Tree", **self._summary_of(bst_res)},
            {"key": "binary", "label": "Binary Search (Sorted Array)", **self._summary_of(bin_res)},
            {"key": "jump", "label": "Jump Search (Block √n)", **self._summary_of(jmp_res)},
            {"key": "linked_list", "label": "Doubly Linked List", **self._summary_of(dll_res)},
            {"key": "linear", "label": "Linear Search (Full Scan)", **self._summary_of(lin_res)},
            {"key": "python_builtin", "label": "Python Built-in (C bisect / comp)", **self._summary_of(py_res)},
        ]

        matched_ids = {int(b["id"]) for b in bst_res["results"]}
        visited_bst = {
            int(step["book_id"]) for step in bst_res.get("trace", []) if "book_id" in step
        }

        return {
            "query": query,
            "total_books_indexed": len(self.raw_books),
            "bst_height": self.bst.height(),
            "benchmarks": runs,
            "results": lin_res["results"] if field != "title" and not bst_res["results"] else bst_res["results"],
            "traces": {
                "bst": bst_res["trace"],
                "binary": bin_res["trace"],
                "jump": jmp_res["trace"],
                "linked_list": dll_res["trace"],
                "linear": lin_res["trace"],
            },
            "dsa_snapshots": {
                "bst_tree": self.bst.get_tree_snapshot(
                    max_depth=3, highlight_ids=visited_bst | matched_ids
                ),
                "linked_list_chain": self.linked_list.get_chain_snapshot(
                    limit=10, highlight_ids=matched_ids
                ),
            },
        }

    @staticmethod
    def _summary_of(res: dict[str, Any]) -> dict[str, Any]:
        return {
            "algorithm": res["algorithm"],
            "complexity_time": res["complexity_time"],
            "complexity_space": res["complexity_space"],
            "comparisons": res["comparisons"],
            "nodes_visited": res["nodes_visited"],
            "elapsed_us": res["elapsed_us"],
            "match_count": len(res["results"]),
            "mode": res.get("mode", ""),
        }
