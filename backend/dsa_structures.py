"""Core Data Structures & Algorithms (AVL BST, Doubly Linked List, Classical Searches, Max-Heap).

Implemented from scratch with optional step-by-step instrumentation for live visualization,
precomputed search keys for apples-to-apples empirical benchmarking, and RLock thread safety.
"""

from __future__ import annotations

import bisect
import gc
import math
import re
import statistics
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

_WS_RE = re.compile(r"\s+")
_ISBN_QUERY_RE = re.compile(r"^[0-9\-\s]+[xX]?$")
_HYPHEN_SPACE_RE = re.compile(r"[\s\-]+")


def normalize_text(text: Any) -> str:
    """Normalize text for case-insensitive lexicographical comparisons."""
    if text is None:
        return ""
    return _WS_RE.sub(" ", str(text).strip().lower())


@dataclass(slots=True)
class BookNormMeta:
    """Precomputed normalized fields for zero-regex per-probe search matching."""

    title: str
    author: str
    category: str
    isbn_norm: str
    isbn_compact: str
    keywords_joined: str


def build_norm_meta(book: dict[str, Any]) -> BookNormMeta:
    """Precompute normalized searchable fields once at index/insert time."""
    title = normalize_text(book.get("title", ""))
    author = normalize_text(book.get("author", ""))
    category = normalize_text(book.get("category", ""))
    isbn_norm = normalize_text(book.get("isbn", ""))

    # Preserve DOIs / arXiv URIs as structured strings; only compact pure ISBN-like identifiers
    is_doi_or_uri = ("/" in isbn_norm) or isbn_norm.startswith(("10.", "doi:", "arxiv:"))
    isbn_compact = "" if is_doi_or_uri else _HYPHEN_SPACE_RE.sub("", isbn_norm)

    raw_kws = book.get("keywords")
    if raw_kws is None:
        keywords_joined = ""
    elif isinstance(raw_kws, str):
        keywords_joined = normalize_text(raw_kws)
    else:
        keywords_joined = normalize_text(" ".join(str(k) for k in raw_kws if k is not None))

    return BookNormMeta(
        title=title,
        author=author,
        category=category,
        isbn_norm=isbn_norm,
        isbn_compact=isbn_compact,
        keywords_joined=keywords_joined,
    )


def _match_identifier(norm_q: str, meta: BookNormMeta) -> bool:
    """Match ISBN-10/13 (with or without hyphens) and DOIs/arXiv IDs without mangling."""
    if not norm_q:
        return False
    if norm_q in meta.isbn_norm:
        return True
    if meta.isbn_compact and _ISBN_QUERY_RE.match(norm_q):
        q_compact = _HYPHEN_SPACE_RE.sub("", norm_q)
        if len(q_compact) >= 3 and q_compact in meta.isbn_compact:
            return True
    return False


def _exact_identifier_match(norm_q: str, meta: BookNormMeta) -> bool:
    """Check exact identifier equality for early termination on unique ISBN/DOI lookup."""
    if not norm_q:
        return False
    if norm_q == meta.isbn_norm:
        return True
    if meta.isbn_compact and _ISBN_QUERY_RE.match(norm_q):
        return _HYPHEN_SPACE_RE.sub("", norm_q) == meta.isbn_compact
    return False


def _match_book_field(
    book: dict[str, Any],
    norm_q: str,
    field: str = "all",
    meta: Optional[BookNormMeta] = None,
    prefix_only: bool = False,
) -> tuple[bool, str]:
    """Check whether `book` matches `norm_q` in the requested search field."""
    m = meta if meta is not None else build_norm_meta(book)

    if field == "title":
        if prefix_only:
            return m.title.startswith(norm_q), "title"
        return (norm_q in m.title), "title"
    if field == "author":
        return (norm_q in m.author), "author"
    if field == "category":
        return (norm_q in m.category), "category"
    if field == "keyword":
        return (norm_q in m.keywords_joined), "keyword"
    if field == "isbn":
        return _match_identifier(norm_q, m), "isbn"

    # field == "all"
    if prefix_only:
        return m.title.startswith(norm_q), "title"
    if norm_q in m.title:
        return True, "title"
    if norm_q in m.author:
        return True, "author"
    if norm_q in m.keywords_joined:
        return True, "keyword"
    if norm_q in m.category:
        return True, "category"
    if _match_identifier(norm_q, m):
        return True, "isbn"
    return False, ""


# ============================================================================
# 1. SELF-BALANCING AVL BINARY SEARCH TREE (BookBST)
# ============================================================================


@dataclass
class BSTNode:
    """Node in the self-balancing AVL Binary Search Tree keyed by (normalized_title, book_id)."""

    key: str
    book: dict[str, Any]
    book_id: int = 0
    meta: Optional[BookNormMeta] = None
    left: Optional["BSTNode"] = None
    right: Optional["BSTNode"] = None
    node_height: int = 1

    def __post_init__(self) -> None:
        if self.book_id == 0 and "id" in self.book:
            self.book_id = int(self.book.get("id", 0))
        if self.meta is None:
            self.meta = build_norm_meta(self.book)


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

    def build_balanced(
        self,
        books: list[dict[str, Any]],
        metas_by_id: Optional[dict[int, BookNormMeta]] = None,
    ) -> None:
        """Build a height-balanced AVL tree in O(n log n) via recursive median partitioning."""
        self.clear()
        prepared: list[tuple[str, int, dict[str, Any], BookNormMeta]] = []
        for b in books:
            bid = int(b.get("id", 0))
            meta = (
                metas_by_id[bid]
                if (metas_by_id is not None and bid in metas_by_id)
                else build_norm_meta(b)
            )
            prepared.append((meta.title, bid, b, meta))

        prepared.sort(key=lambda item: (item[0], item[1]))
        self.root = self._build_median_recursive(prepared, 0, len(prepared) - 1)
        self.size = len(prepared)

    def _build_median_recursive(
        self,
        arr: list[tuple[str, int, dict[str, Any], BookNormMeta]],
        low: int,
        high: int,
    ) -> Optional[BSTNode]:
        if low > high:
            return None
        mid = (low + high) // 2
        key, bid, book, meta = arr[mid]
        node = BSTNode(key=key, book=book, book_id=bid, meta=meta)
        node.left = self._build_median_recursive(arr, low, mid - 1)
        node.right = self._build_median_recursive(arr, mid + 1, high)
        self._update_height(node)
        return node

    def insert(
        self, book: dict[str, Any], meta: Optional[BookNormMeta] = None
    ) -> None:
        """Dynamic O(log n) AVL insertion with automatic rotation rebalancing."""
        m = meta if meta is not None else build_norm_meta(book)
        key = m.title
        book_id = int(book.get("id", 0))
        inserted_new = False

        def _insert_rec(node: Optional[BSTNode]) -> BSTNode:
            nonlocal inserted_new
            if node is None:
                inserted_new = True
                return BSTNode(key=key, book=book, book_id=book_id, meta=m, node_height=1)

            if (key, book_id) < (node.key, node.book_id):
                node.left = _insert_rec(node.left)
            elif (key, book_id) > (node.key, node.book_id):
                node.right = _insert_rec(node.right)
            else:
                node.book = book
                node.meta = m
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

            if (k, bid) < (node.key, node.book_id):
                node.left = _delete_rec(node.left, k, bid)
            elif (k, bid) > (node.key, node.book_id):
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
                node.key = succ.key
                node.book_id = succ.book_id
                node.book = succ.book
                node.meta = succ.meta
                node.right = _delete_rec(node.right, succ.key, succ.book_id)

            return self._rebalance(node)

        self.root = _delete_rec(self.root, target_key, int(book_id))
        if deleted:
            self.size -= 1
        return deleted

    def height(self) -> int:
        """Return exact O(1) cached height of the AVL BST."""
        return self._nh(self.root)

    def is_avl_balanced(self) -> bool:
        """Verify strict BST ordering, cached heights, and |BF| <= 1 across every node in O(n)."""

        def _check(
            node: Optional[BSTNode],
            low_bound: Optional[tuple[str, int]],
            high_bound: Optional[tuple[str, int]],
        ) -> tuple[bool, int]:
            if node is None:
                return True, 0
            composite = (node.key, node.book_id)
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

    def search(
        self,
        query: str,
        field: str = "all",
        capture_trace: bool = True,
        norm_q: Optional[str] = None,
    ) -> dict[str, Any]:
        """Search BST using O(log n + k) lexicographical range pruning on title prefixes.

        For non-title fields (`author`, `category`, `keyword`, `isbn`), bypasses the
        title-keyed prefix probe and performs an in-order field scan so non-title queries
        never return false title-prefix hits.
        """
        q = norm_q if norm_q is not None else normalize_text(query)
        if not q:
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

        # Non-title field queries cannot use a title-sorted BST index for pruning
        if field not in ("all", "title"):
            t0 = time.perf_counter_ns()
            field_matches: list[dict[str, Any]] = []
            trace: list[dict[str, Any]] = []
            visited = 0

            def _inorder_field(node: Optional[BSTNode], depth: int) -> None:
                nonlocal visited
                if node is None:
                    return
                _inorder_field(node.left, depth + 1)
                visited += 1
                matched, _ = _match_book_field(node.book, q, field=field, meta=node.meta)
                if matched:
                    field_matches.append(node.book)
                if capture_trace and (len(trace) < 20 or (matched and len(trace) < 28)):
                    trace.append(
                        {
                            "step": visited,
                            "book_id": node.book_id,
                            "title": node.book["title"],
                            "depth": depth,
                            "key": node.key,
                            "matched": matched,
                            "decision": f"inorder_field_check({field})",
                        }
                    )
                _inorder_field(node.right, depth + 1)

            _inorder_field(self.root, 0)
            elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
            return {
                "algorithm": f"AVL BST In-Order Field Scan ({field})",
                "complexity_time": "O(n)",
                "complexity_space": "O(h)",
                "mode": "bst_non_title_field_scan",
                "comparisons": visited,
                "nodes_visited": visited,
                "tree_height": self.height(),
                "elapsed_us": round(elapsed_us, 2),
                "results": field_matches,
                "trace": trace,
            }

        low_key = q
        high_key = q + "\uffff"

        trace = []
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
            nk = node.key
            is_match = low_key <= nk <= high_key

            if capture_trace and len(trace) < 28:
                if nk < low_key:
                    decision = "prune_left -> go_right"
                elif nk > high_key:
                    decision = "prune_right -> go_left"
                else:
                    decision = "prefix_match -> explore_overlap"
                trace.append(
                    {
                        "step": nodes_visited,
                        "book_id": node.book_id,
                        "title": node.book["title"],
                        "depth": depth,
                        "key": nk,
                        "matched": is_match,
                        "decision": decision,
                    }
                )

            if nk >= low_key:
                _pruned_bst_range(node.left, depth + 1)

            if is_match:
                prefix_matches.append(node.book)

            if nk <= high_key:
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

        # Annotated fallback: logarithmic prefix probe missed -> in-order substring check honoring `field`
        fallback_matches: list[dict[str, Any]] = []
        t1 = time.perf_counter_ns()
        inorder_comparisons = 0

        def _inorder_contains(node: Optional[BSTNode]) -> None:
            nonlocal inorder_comparisons
            if node is None:
                return
            _inorder_contains(node.left)
            inorder_comparisons += 1
            matched, _ = _match_book_field(node.book, q, field=field, meta=node.meta)
            if matched:
                fallback_matches.append(node.book)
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
        """Serialize top levels of the live BST in O(2^max_depth) for UI visualization."""
        hl = highlight_ids or set()

        def _serialize(node: Optional[BSTNode], depth: int) -> Optional[dict[str, Any]]:
            if node is None or depth > max_depth:
                return None
            bid = node.book_id
            title = node.book["title"]
            return {
                "book_id": bid,
                "title": title,
                "short_title": title[:22] + "…" if len(title) > 23 else title,
                "depth": depth,
                "node_height": node.node_height,
                "balance_factor": self._balance_factor(node),
                "highlighted": bid in hl,
                "left": _serialize(node.left, depth + 1),
                "right": _serialize(node.right, depth + 1),
            }

        return _serialize(self.root, 0)


# ============================================================================
# 2. DOUBLY LINKED LIST (BookLinkedList)
# ============================================================================


class DLLNode:
    """Doubly Linked List Node holding a library book reference, precomputed meta, and pointers."""

    __slots__ = ("book", "book_id", "meta", "prev", "next")

    def __init__(
        self, book: dict[str, Any], meta: Optional[BookNormMeta] = None
    ) -> None:
        self.book: dict[str, Any] = book
        self.book_id: int = int(book.get("id", 0))
        self.meta: BookNormMeta = meta if meta is not None else build_norm_meta(book)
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

    def append(
        self, book: dict[str, Any], meta: Optional[BookNormMeta] = None
    ) -> None:
        """Insert a book node at the tail of the Doubly Linked List in O(1)."""
        node = DLLNode(book, meta=meta)
        if self.tail is None:
            self.head = self.tail = node
        else:
            node.prev = self.tail
            self.tail.next = node
            self.tail = node
        self.size += 1

    def prepend(
        self, book: dict[str, Any], meta: Optional[BookNormMeta] = None
    ) -> None:
        """Insert a book node at the head of the Doubly Linked List in O(1)."""
        node = DLLNode(book, meta=meta)
        if self.head is None:
            self.head = self.tail = node
        else:
            node.next = self.head
            self.head.prev = node
            self.head = node
        self.size += 1

    def update_by_id(
        self,
        book_id: int,
        updated_book: dict[str, Any],
        meta: Optional[BookNormMeta] = None,
    ) -> bool:
        """Traverse list to update book payload and cached search metadata in-place in O(n)."""
        target_id = int(book_id)
        curr = self.head
        while curr is not None:
            if curr.book_id == target_id:
                curr.book = updated_book
                curr.meta = meta if meta is not None else build_norm_meta(updated_book)
                return True
            curr = curr.next
        return False

    def delete_by_id(self, book_id: int) -> bool:
        """Delete node matching book_id in O(n) scan + O(1) pointer relinking."""
        target_id = int(book_id)
        curr = self.head
        while curr is not None:
            if curr.book_id == target_id:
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

    def search(
        self,
        query: str,
        field: str = "all",
        capture_trace: bool = True,
        norm_q: Optional[str] = None,
        prefix_only: bool = False,
    ) -> dict[str, Any]:
        """Sequential pointer-chasing search from head -> tail across Doubly Linked List."""
        q = norm_q if norm_q is not None else normalize_text(query)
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

            if not q:
                matched = True
                matched_on = "all"
            else:
                matched, matched_on = _match_book_field(
                    b, q, field=field, meta=curr.meta, prefix_only=prefix_only
                )

            if matched:
                results.append(b)

            if capture_trace and (len(trace) < 24 or (matched and len(trace) < 35)):
                trace.append(
                    {
                        "hop": hops,
                        "book_id": curr.book_id,
                        "title": b["title"],
                        "author": b["author"],
                        "matched": matched,
                        "matched_on": matched_on if matched else None,
                        "has_prev": curr.prev is not None,
                        "has_next": curr.next is not None,
                    }
                )

            # Early termination if searching exact unique ISBN/DOI
            if field == "isbn" and matched and _exact_identifier_match(q, curr.meta):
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
            bid = curr.book_id
            title = curr.book["title"]
            nodes.append(
                {
                    "index": idx,
                    "book_id": bid,
                    "title": title,
                    "short_title": title[:18] + "…" if len(title) > 19 else title,
                    "prev_id": curr.prev.book_id if curr.prev else None,
                    "next_id": curr.next.book_id if curr.next else None,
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


class ClassicalSearchAlgorithms:
    """Array-based classical searching algorithms using precomputed normalized keys."""

    @staticmethod
    def binary_search(
        sorted_books: list[dict[str, Any]],
        query: str,
        sorted_keys: Optional[list[str]] = None,
        norm_metas: Optional[list[BookNormMeta]] = None,
        field: str = "all",
        capture_trace: bool = True,
        norm_q: Optional[str] = None,
    ) -> dict[str, Any]:
        """Iterative O(log n + k) Binary Search on precomputed title-sorted keys."""
        q = norm_q if norm_q is not None else normalize_text(query)
        n = len(sorted_books)
        if not q or n == 0:
            return {
                "algorithm": "Binary Search (Sorted Title Array)",
                "complexity_time": "O(log n)",
                "complexity_space": "O(1)",
                "mode": "sorted_array_view",
                "comparisons": 0,
                "nodes_visited": 0,
                "elapsed_us": 0.0,
                "results": sorted_books if not q else [],
                "trace": [],
            }

        keys = (
            sorted_keys
            if sorted_keys is not None and len(sorted_keys) == n
            else [normalize_text(b.get("title", "")) for b in sorted_books]
        )

        # Non-title fields fall straight to field scan rather than returning title-prefix hits
        if field not in ("all", "title"):
            t0 = time.perf_counter_ns()
            results = [
                b
                for i, b in enumerate(sorted_books)
                if _match_book_field(
                    b,
                    q,
                    field=field,
                    meta=norm_metas[i] if norm_metas is not None else None,
                )[0]
            ]
            elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
            return {
                "algorithm": f"Sorted Array Field Scan ({field})",
                "complexity_time": "O(n)",
                "complexity_space": "O(1)",
                "mode": "binary_non_title_field_scan",
                "comparisons": n,
                "nodes_visited": n,
                "array_length": n,
                "elapsed_us": round(elapsed_us, 2),
                "results": results,
                "trace": [],
            }

        t0 = time.perf_counter_ns()
        low = 0
        high = n - 1
        first_idx = n
        comparisons = 0
        steps_visited = 0
        trace: list[dict[str, Any]] = []

        # Lower-bound Binary Search for first title >= q
        while low <= high:
            mid = (low + high) // 2
            mid_key = keys[mid]
            comparisons += 1
            steps_visited += 1

            if mid_key >= q:
                first_idx = mid
                if capture_trace:
                    mid_book = sorted_books[mid]
                    trace.append(
                        {
                            "step": comparisons,
                            "low": low,
                            "mid": mid,
                            "high": high,
                            "book_id": mid_book["id"],
                            "mid_title": mid_book["title"],
                            "matched": mid_key.startswith(q),
                            "decision": "match_or_greater -> move high = mid - 1",
                        }
                    )
                high = mid - 1
            else:
                if capture_trace:
                    mid_book = sorted_books[mid]
                    trace.append(
                        {
                            "step": comparisons,
                            "low": low,
                            "mid": mid,
                            "high": high,
                            "book_id": mid_book["id"],
                            "mid_title": mid_book["title"],
                            "matched": False,
                            "decision": "smaller -> move low = mid + 1",
                        }
                    )
                low = mid + 1

        results = []
        idx = first_idx
        while idx < n:
            comparisons += 1
            if keys[idx].startswith(q):
                results.append(sorted_books[idx])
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
                "nodes_visited": steps_visited,
                "array_length": n,
                "elapsed_us": round(elapsed_us, 2),
                "results": results,
                "trace": trace,
            }

        # Fallback scan honoring requested `field` ("title" or "all")
        t1 = time.perf_counter_ns()
        fallback = [
            b
            for i, b in enumerate(sorted_books)
            if _match_book_field(
                b,
                q,
                field=field,
                meta=norm_metas[i] if norm_metas is not None else None,
            )[0]
        ]
        total_us = elapsed_us + ((time.perf_counter_ns() - t1) / 1000.0)
        return {
            "algorithm": "Binary Search Probe O(log n) + Fallback Scan",
            "complexity_time": "O(log n) → O(n)",
            "complexity_space": "O(1)",
            "mode": "binary_probe_then_scan",
            "binary_probe_comparisons": comparisons,
            "comparisons": comparisons + n,
            "nodes_visited": steps_visited,
            "array_length": n,
            "elapsed_us": round(total_us, 2),
            "results": fallback,
            "trace": trace,
        }

    @staticmethod
    def jump_search(
        sorted_books: list[dict[str, Any]],
        query: str,
        sorted_keys: Optional[list[str]] = None,
        norm_metas: Optional[list[BookNormMeta]] = None,
        field: str = "all",
        capture_trace: bool = True,
        norm_q: Optional[str] = None,
    ) -> dict[str, Any]:
        """O(√n + k) Jump Search on precomputed sorted title keys."""
        q = norm_q if norm_q is not None else normalize_text(query)
        n = len(sorted_books)
        if not q or n == 0:
            return {
                "algorithm": "Jump Search (O(√n) Block Jump)",
                "complexity_time": "O(√n)",
                "complexity_space": "O(1)",
                "mode": "jump_search",
                "comparisons": 0,
                "nodes_visited": 0,
                "elapsed_us": 0.0,
                "results": sorted_books if not q else [],
                "trace": [],
            }

        keys = (
            sorted_keys
            if sorted_keys is not None and len(sorted_keys) == n
            else [normalize_text(b.get("title", "")) for b in sorted_books]
        )

        # Non-title fields fall straight to field scan
        if field not in ("all", "title"):
            t0 = time.perf_counter_ns()
            results = [
                b
                for i, b in enumerate(sorted_books)
                if _match_book_field(
                    b,
                    q,
                    field=field,
                    meta=norm_metas[i] if norm_metas is not None else None,
                )[0]
            ]
            elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
            return {
                "algorithm": f"Jump Array Field Scan ({field})",
                "complexity_time": "O(n)",
                "complexity_space": "O(1)",
                "mode": "jump_non_title_field_scan",
                "comparisons": n,
                "nodes_visited": n,
                "elapsed_us": round(elapsed_us, 2),
                "results": results,
                "trace": [],
            }

        t0 = time.perf_counter_ns()
        step = max(1, int(math.isqrt(n)))
        prev = 0
        comparisons = 0
        visited = 0
        trace: list[dict[str, Any]] = []

        # Block jump phase
        while prev < n:
            check_idx = min(prev + step, n) - 1
            check_key = keys[check_idx]
            comparisons += 1
            visited += 1
            if capture_trace:
                check_book = sorted_books[check_idx]
                trace.append(
                    {
                        "step": comparisons,
                        "phase": "block_jump",
                        "block_start": prev,
                        "check_idx": check_idx,
                        "book_id": check_book["id"],
                        "title": check_book["title"],
                        "matched": check_key.startswith(q),
                        "decision": (
                            f"jump +{step}"
                            if check_key < q
                            else f"target block [{prev}..{check_idx}] found"
                        ),
                    }
                )
            if check_key >= q:
                break
            prev += step

        # Linear scan inside candidate block and continuing while prefix holds
        results = []
        scan_idx = min(prev, n)
        while scan_idx < n:
            comparisons += 1
            visited += 1
            b_key = keys[scan_idx]
            is_pref = b_key.startswith(q)
            if capture_trace and len(trace) < 28:
                b = sorted_books[scan_idx]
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
                results.append(sorted_books[scan_idx])
            elif b_key > q:
                # Since array is sorted and b_key > q without starting with q, no later key can start with q
                break
            scan_idx += 1

        used_fallback = False
        if not results:
            results = [
                b
                for i, b in enumerate(sorted_books)
                if _match_book_field(
                    b,
                    q,
                    field=field,
                    meta=norm_metas[i] if norm_metas is not None else None,
                )[0]
            ]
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
            "nodes_visited": visited,
            "elapsed_us": round(elapsed_us, 2),
            "results": results,
            "trace": trace,
        }

    @staticmethod
    def linear_search(
        books: list[dict[str, Any]],
        query: str,
        field: str = "all",
        norm_metas: Optional[list[BookNormMeta]] = None,
        capture_trace: bool = True,
        norm_q: Optional[str] = None,
        prefix_only: bool = False,
    ) -> dict[str, Any]:
        """Full O(n) Linear Search scanning book records with relevance scoring."""
        q = norm_q if norm_q is not None else normalize_text(query)
        t0 = time.perf_counter_ns()
        comparisons = 0
        scored_hits: list[tuple[int, str, dict[str, Any]]] = []
        trace: list[dict[str, Any]] = []

        has_metas = norm_metas is not None and len(norm_metas) == len(books)

        for idx, book in enumerate(books):
            comparisons += 1
            m = norm_metas[idx] if has_metas else build_norm_meta(book)
            if not q:
                scored_hits.append((100, m.title, book))
                continue

            matched, matched_on = _match_book_field(
                book, q, field=field, meta=m, prefix_only=prefix_only
            )
            if matched:
                t_norm = m.title
                score = 50
                if t_norm == q:
                    score = 100
                elif t_norm.startswith(q):
                    score = 85
                elif matched_on == "title":
                    score = 75
                elif matched_on == "author":
                    score = 65
                elif matched_on == "keyword":
                    score = 60
                scored_hits.append((score, t_norm, book))

            if capture_trace and (len(trace) < 20 or (matched and len(trace) < 32)):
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

        scored_hits.sort(key=lambda item: (-item[0], item[1], int(item[2].get("id", 0))))
        elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
        return {
            "algorithm": "Linear Search (Multi-Field Sequential Scan)",
            "complexity_time": "O(n)",
            "complexity_space": "O(1)",
            "mode": "linear_scan",
            "comparisons": comparisons,
            "nodes_visited": len(books),
            "elapsed_us": round(elapsed_us, 2),
            "results": [b for _, _, b in scored_hits],
            "trace": trace,
        }

    @staticmethod
    def python_builtin_bisect(
        sorted_books: list[dict[str, Any]],
        sorted_keys: list[str],
        query: str,
        norm_metas: Optional[list[BookNormMeta]] = None,
        field: str = "all",
        norm_q: Optional[str] = None,
    ) -> dict[str, Any]:
        """Reference baseline using Python's C-accelerated bisect.bisect_left + list comprehension."""
        q = norm_q if norm_q is not None else normalize_text(query)
        n = len(sorted_books)
        if not q or n == 0:
            return {
                "algorithm": "Python Built-in (bisect_left / list-comp)",
                "complexity_time": "O(log n + k) [C-ext]",
                "complexity_space": "O(1)",
                "mode": "python_builtin",
                "comparisons": 0,
                "nodes_visited": 0,
                "elapsed_us": 0.0,
                "results": sorted_books if not q else [],
                "trace": [],
            }

        if field not in ("all", "title"):
            t0 = time.perf_counter_ns()
            results = [
                b
                for i, b in enumerate(sorted_books)
                if _match_book_field(
                    b,
                    q,
                    field=field,
                    meta=norm_metas[i] if norm_metas is not None else None,
                )[0]
            ]
            elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
            return {
                "algorithm": f"Python Built-in List-Comp ({field})",
                "complexity_time": "O(n) [C]",
                "complexity_space": "O(1)",
                "mode": "python_builtin_field_scan",
                "comparisons": n,
                "nodes_visited": n,
                "elapsed_us": round(elapsed_us, 2),
                "results": results,
                "trace": [],
            }

        t0 = time.perf_counter_ns()
        idx = bisect.bisect_left(sorted_keys, q)
        hi = bisect.bisect_right(sorted_keys, q + "\uffff", lo=idx)
        results = sorted_books[idx:hi]
        approx_comp = (math.ceil(math.log2(n + 1)) if n > 0 else 0) + len(results)

        used_fallback = False
        if not results:
            results = [
                b
                for i, b in enumerate(sorted_books)
                if _match_book_field(
                    b,
                    q,
                    field=field,
                    meta=norm_metas[i] if norm_metas is not None else None,
                )[0]
            ]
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
# 4. CUSTOM BINARY MAX-HEAP (Floyd's O(C) Bottom-Up Heapify + O(K log C) Top-K)
# ============================================================================


class MaxHeap:
    """From-scratch Binary Max-Heap storing (raw_score, -book_id, payload) tuples."""

    def __init__(self) -> None:
        self._data: list[tuple[float, int, dict[str, Any]]] = []

    def __len__(self) -> int:
        return len(self._data)

    def heapify(self, items: list[tuple[float, int, dict[str, Any]]]) -> None:
        """Build Max-Heap bottom-up in strict O(C) linear time (Floyd's algorithm)."""
        self._data = [(float(score), -int(book_id), payload) for score, book_id, payload in items]
        n = len(self._data)
        for idx in range((n // 2) - 1, -1, -1):
            self._sift_down(idx)

    def push(self, score: float, book_id: int, payload: dict[str, Any]) -> None:
        """Insert single item into Max-Heap in O(log n)."""
        self._data.append((float(score), -int(book_id), payload))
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
        """Pop top K items in O(K log C) after an O(C) heapify (total O(C + K log C))."""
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
# 5. THREAD-SAFE UNIFIED LIBRARY DSA ENGINE
# ============================================================================


class LibraryDSAEngine:
    """Maintains synchronized AVL BST, Doubly Linked List, and Sorted Arrays with RLock safety."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.bst = BookBST()
        self.linked_list = BookLinkedList()
        self.by_id: dict[int, dict[str, Any]] = {}
        self.meta_by_id: dict[int, BookNormMeta] = {}
        self.raw_books: list[dict[str, Any]] = []
        self.raw_metas: list[BookNormMeta] = []
        self.sorted_title_books: list[dict[str, Any]] = []
        self.sorted_title_keys: list[str] = []
        self.sorted_composite_keys: list[tuple[str, int]] = []
        self.sorted_metas: list[BookNormMeta] = []

    def rebuild(self, books: list[dict[str, Any]]) -> None:
        """Build all structures locally and atomically swap references under RLock."""
        deduped_by_id: dict[int, dict[str, Any]] = {}
        ordered_books: list[dict[str, Any]] = []
        for b in books:
            bid = int(b["id"])
            if bid in deduped_by_id:
                # Replace earlier occurrence in-place so ID uniqueness invariant holds
                deduped_by_id[bid] = b
                ordered_books = [x if int(x["id"]) != bid else b for x in ordered_books]
            else:
                deduped_by_id[bid] = b
                ordered_books.append(b)

        new_meta_by_id = {int(b["id"]): build_norm_meta(b) for b in ordered_books}
        new_raw_metas = [new_meta_by_id[int(b["id"])] for b in ordered_books]

        sorted_triples = sorted(
            ((new_meta_by_id[int(b["id"])].title, int(b["id"]), b) for b in ordered_books),
            key=lambda item: (item[0], item[1]),
        )
        new_sorted_books = [item[2] for item in sorted_triples]
        new_sorted_keys = [item[0] for item in sorted_triples]
        new_sorted_composite = [(item[0], item[1]) for item in sorted_triples]
        new_sorted_metas = [new_meta_by_id[item[1]] for item in sorted_triples]

        new_bst = BookBST()
        new_bst.build_balanced(ordered_books, metas_by_id=new_meta_by_id)

        new_dll = BookLinkedList()
        for b in ordered_books:
            new_dll.append(b, meta=new_meta_by_id[int(b["id"])])

        with self._lock:
            self.by_id = deduped_by_id
            self.meta_by_id = new_meta_by_id
            self.raw_books = ordered_books
            self.raw_metas = new_raw_metas
            self.sorted_title_books = new_sorted_books
            self.sorted_title_keys = new_sorted_keys
            self.sorted_composite_keys = new_sorted_composite
            self.sorted_metas = new_sorted_metas
            self.bst = new_bst
            self.linked_list = new_dll

    def insert_book(self, book: dict[str, Any]) -> None:
        """Upsert a book by ID across all structures.

        Complexity:
            AVL BST: O(log n) insert/rebalance (plus O(log n) delete if ID already existed).
            Doubly Linked List: O(1) tail append (or O(n) in-place update if ID existed).
            Sorted Title Array: O(log n) bisect + O(n) list memmove.
        """
        with self._lock:
            bid = int(book["id"])
            if bid in self.by_id:
                self.update_book(book)
                return

            stored_copy = dict(book)
            meta = build_norm_meta(stored_copy)
            comp_key = (meta.title, bid)

            self.by_id[bid] = stored_copy
            self.meta_by_id[bid] = meta
            self.raw_books.append(stored_copy)
            self.raw_metas.append(meta)

            pos = bisect.bisect_left(self.sorted_composite_keys, comp_key)
            self.sorted_composite_keys.insert(pos, comp_key)
            self.sorted_title_keys.insert(pos, meta.title)
            self.sorted_title_books.insert(pos, stored_copy)
            self.sorted_metas.insert(pos, meta)

            self.bst.insert(stored_copy, meta=meta)
            self.linked_list.append(stored_copy, meta=meta)

    def update_book(self, book: dict[str, Any]) -> None:
        """Update an existing book (including title edits) without leaving stale BST/array entries.

        Complexity:
            AVL BST: O(log n) old-key delete + O(log n) new-key insert.
            Sorted Title Array: O(log n) bisect + O(n) memmove.
            Doubly Linked List & Raw List: O(n) in-place payload update.
        """
        with self._lock:
            bid = int(book["id"])
            old_book = self.by_id.get(bid)
            if old_book is None:
                self.insert_book(book)
                return

            old_meta = self.meta_by_id[bid]
            stored_copy = dict(book)
            new_meta = build_norm_meta(stored_copy)

            # 1. Remove old (old_title, bid) from AVL BST using authoritative stored title
            deleted = self.bst.delete(old_meta.title, bid)
            if not deleted:
                self.bst.delete(old_book.get("title", ""), bid)

            # 2. Remove old entry from sorted arrays via O(log n) bisect + O(n) pop
            old_comp = (old_meta.title, bid)
            old_pos = bisect.bisect_left(self.sorted_composite_keys, old_comp)
            if (
                old_pos < len(self.sorted_composite_keys)
                and self.sorted_composite_keys[old_pos] == old_comp
            ):
                self.sorted_composite_keys.pop(old_pos)
                self.sorted_title_keys.pop(old_pos)
                self.sorted_title_books.pop(old_pos)
                self.sorted_metas.pop(old_pos)
            else:
                # Defensive fallback if external mutation occurred
                for idx_s, sb in enumerate(self.sorted_title_books):
                    if int(sb["id"]) == bid:
                        self.sorted_composite_keys.pop(idx_s)
                        self.sorted_title_keys.pop(idx_s)
                        self.sorted_title_books.pop(idx_s)
                        self.sorted_metas.pop(idx_s)
                        break

            # 3. Insert updated (new_title, bid) into sorted arrays and AVL BST
            new_comp = (new_meta.title, bid)
            new_pos = bisect.bisect_left(self.sorted_composite_keys, new_comp)
            self.sorted_composite_keys.insert(new_pos, new_comp)
            self.sorted_title_keys.insert(new_pos, new_meta.title)
            self.sorted_title_books.insert(new_pos, stored_copy)
            self.sorted_metas.insert(new_pos, new_meta)
            self.bst.insert(stored_copy, meta=new_meta)

            # 4. Update raw_books and Doubly Linked List in-place
            for idx_r, rb in enumerate(self.raw_books):
                if int(rb["id"]) == bid:
                    self.raw_books[idx_r] = stored_copy
                    self.raw_metas[idx_r] = new_meta
                    break

            self.linked_list.update_by_id(bid, stored_copy, meta=new_meta)
            self.by_id[bid] = stored_copy
            self.meta_by_id[bid] = new_meta

    def remove_book(
        self, book_id_or_title: int | str, maybe_book_id: Optional[int] = None
    ) -> bool:
        """Delete a book across all structures using its authoritative stored ID & title.

        Accepts either `remove_book(book_id)` (preferred) or legacy `remove_book(title, book_id)`.
        Caller-supplied titles are ignored in favor of `self.by_id[book_id]` so edited or
        differently normalized titles can never leave ghost nodes in the AVL BST.

        Complexity:
            AVL BST: O(log n) delete + rebalance.
            Sorted Title Array: O(log n) bisect + O(n) memmove.
            Doubly Linked List & Raw List: O(n) scan + O(1) pointer relink / memmove.
        """
        with self._lock:
            if maybe_book_id is not None:
                bid = int(maybe_book_id)
            else:
                bid = int(book_id_or_title)

            stored = self.by_id.get(bid)
            if stored is None:
                return False

            stored_meta = self.meta_by_id[bid]

            # Delete from AVL BST using authoritative cached normalized key
            deleted = self.bst.delete(stored_meta.title, bid)
            if not deleted:
                deleted = self.bst.delete(stored.get("title", ""), bid)

            # Remove from sorted arrays via O(log n) bisect + O(n) pop (no full re-normalization)
            comp = (stored_meta.title, bid)
            pos = bisect.bisect_left(self.sorted_composite_keys, comp)
            if (
                pos < len(self.sorted_composite_keys)
                and self.sorted_composite_keys[pos] == comp
            ):
                self.sorted_composite_keys.pop(pos)
                self.sorted_title_keys.pop(pos)
                self.sorted_title_books.pop(pos)
                self.sorted_metas.pop(pos)
            else:
                for idx_s, sb in enumerate(self.sorted_title_books):
                    if int(sb["id"]) == bid:
                        self.sorted_composite_keys.pop(idx_s)
                        self.sorted_title_keys.pop(idx_s)
                        self.sorted_title_books.pop(idx_s)
                        self.sorted_metas.pop(idx_s)
                        break

            # Remove from raw_books / raw_metas
            for idx_r, rb in enumerate(self.raw_books):
                if int(rb["id"]) == bid:
                    self.raw_books.pop(idx_r)
                    self.raw_metas.pop(idx_r)
                    break

            self.linked_list.delete_by_id(bid)
            del self.by_id[bid]
            del self.meta_by_id[bid]

            # Paranoid self-healing guard if BST size ever diverged
            if not deleted or self.bst.size != len(self.by_id):
                self.bst.build_balanced(self.raw_books, metas_by_id=self.meta_by_id)

            return True

    def execute_search(
        self, query: str, method: str = "bst", field: str = "all"
    ) -> dict[str, Any]:
        """Dispatch search to the selected data structure or classical search algorithm."""
        m = method.lower().strip()
        f = (field or "all").lower().strip()
        norm_q = normalize_text(query)

        with self._lock:
            if m == "bst":
                res = self.bst.search(query, field=f, capture_trace=True, norm_q=norm_q)
            elif m in ("linked_list", "linkedlist", "dll"):
                res = self.linked_list.search(
                    query, field=f, capture_trace=True, norm_q=norm_q
                )
            elif m in ("binary", "binary_search"):
                res = ClassicalSearchAlgorithms.binary_search(
                    self.sorted_title_books,
                    query,
                    sorted_keys=self.sorted_title_keys,
                    norm_metas=self.sorted_metas,
                    field=f,
                    capture_trace=True,
                    norm_q=norm_q,
                )
            elif m in ("jump", "jump_search"):
                res = ClassicalSearchAlgorithms.jump_search(
                    self.sorted_title_books,
                    query,
                    sorted_keys=self.sorted_title_keys,
                    norm_metas=self.sorted_metas,
                    field=f,
                    capture_trace=True,
                    norm_q=norm_q,
                )
            elif m in ("python_builtin", "builtin"):
                res = ClassicalSearchAlgorithms.python_builtin_bisect(
                    self.sorted_title_books,
                    self.sorted_title_keys,
                    query,
                    norm_metas=self.sorted_metas,
                    field=f,
                    norm_q=norm_q,
                )
            else:
                res = ClassicalSearchAlgorithms.linear_search(
                    self.raw_books,
                    query,
                    field=f,
                    norm_metas=self.raw_metas,
                    capture_trace=True,
                    norm_q=norm_q,
                )

            matched_ids = {int(b["id"]) for b in res["results"]}
            visited_ids = {
                int(step["book_id"]) for step in res.get("trace", []) if "book_id" in step
            }
            # O(1) bounded snapshot (max 15 BST nodes & 10 DLL nodes); no O(n) is_avl_balanced walk!
            res["dsa_snapshots"] = {
                "bst_tree": self.bst.get_tree_snapshot(
                    max_depth=3, highlight_ids=visited_ids | matched_ids
                ),
                "linked_list_chain": self.linked_list.get_chain_snapshot(
                    limit=10, highlight_ids=matched_ids
                ),
                "bst_height": self.bst.height(),
                "bst_size": self.bst.size,
                "linked_list_size": self.linked_list.size,
            }
            return res

    def benchmark_all(
        self, query: str, field: str = "title", repeats: int = 25
    ) -> dict[str, Any]:
        """Apples-to-apples benchmark across all 6 search engines on an identical predicate.

        - Uses precomputed normalized keys across every algorithm (no regex inside timed probes).
        - Disables trace allocation (`capture_trace=False`) and Python GC during timed sweeps.
        - Reports median and minimum latencies across `repeats` runs rather than a noisy mean.
        - Aligns search field (`title` by default, or an explicit field such as `author`/`isbn`)
          so all 6 algorithms solve the exact same problem and produce identical `match_count`.
        """
        reps = max(3, min(repeats, 150))
        req_field = (field or "title").lower().strip()
        # Normalize default "all" benchmark requests to "title" so ordered structures are
        # benchmarked on a well-defined single-field problem; explicit non-title fields are honored.
        bench_field = "title" if req_field in ("", "all", "title") else req_field
        norm_q = normalize_text(query)

        with self._lock:
            # Determine if title-prefix matches exist so linear & DLL solve the identical predicate
            has_title_prefix = False
            if norm_q and bench_field == "title" and self.sorted_title_keys:
                idx = bisect.bisect_left(self.sorted_title_keys, norm_q)
                has_title_prefix = (
                    idx < len(self.sorted_title_keys)
                    and self.sorted_title_keys[idx].startswith(norm_q)
                )

            prefix_mode = bench_field == "title" and has_title_prefix

            def _measure(fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
                # Warmup call
                out = fn()
                samples: list[float] = []
                gc_was_enabled = gc.isenabled()
                if gc_was_enabled:
                    gc.disable()
                try:
                    for _ in range(reps):
                        t0 = time.perf_counter_ns()
                        out = fn()
                        samples.append((time.perf_counter_ns() - t0) / 1000.0)
                finally:
                    if gc_was_enabled:
                        gc.enable()

                out["elapsed_us"] = round(statistics.median(samples), 2)
                out["min_us"] = round(min(samples), 2)
                return out

            bst_res = _measure(
                lambda: self.bst.search(
                    query, field=bench_field, capture_trace=False, norm_q=norm_q
                )
            )
            bin_res = _measure(
                lambda: ClassicalSearchAlgorithms.binary_search(
                    self.sorted_title_books,
                    query,
                    sorted_keys=self.sorted_title_keys,
                    norm_metas=self.sorted_metas,
                    field=bench_field,
                    capture_trace=False,
                    norm_q=norm_q,
                )
            )
            jmp_res = _measure(
                lambda: ClassicalSearchAlgorithms.jump_search(
                    self.sorted_title_books,
                    query,
                    sorted_keys=self.sorted_title_keys,
                    norm_metas=self.sorted_metas,
                    field=bench_field,
                    capture_trace=False,
                    norm_q=norm_q,
                )
            )
            dll_res = _measure(
                lambda: self.linked_list.search(
                    query,
                    field=bench_field,
                    capture_trace=False,
                    norm_q=norm_q,
                    prefix_only=prefix_mode,
                )
            )
            lin_res = _measure(
                lambda: ClassicalSearchAlgorithms.linear_search(
                    self.raw_books,
                    query,
                    field=bench_field,
                    norm_metas=self.raw_metas,
                    capture_trace=False,
                    norm_q=norm_q,
                    prefix_only=prefix_mode,
                )
            )
            py_res = _measure(
                lambda: ClassicalSearchAlgorithms.python_builtin_bisect(
                    self.sorted_title_books,
                    self.sorted_title_keys,
                    query,
                    norm_metas=self.sorted_metas,
                    field=bench_field,
                    norm_q=norm_q,
                )
            )

            # Capture traces once outside the timed loop for UI inspection
            bst_traced = self.bst.search(
                query, field=bench_field, capture_trace=True, norm_q=norm_q
            )
            bin_traced = ClassicalSearchAlgorithms.binary_search(
                self.sorted_title_books,
                query,
                sorted_keys=self.sorted_title_keys,
                norm_metas=self.sorted_metas,
                field=bench_field,
                capture_trace=True,
                norm_q=norm_q,
            )
            jmp_traced = ClassicalSearchAlgorithms.jump_search(
                self.sorted_title_books,
                query,
                sorted_keys=self.sorted_title_keys,
                norm_metas=self.sorted_metas,
                field=bench_field,
                capture_trace=True,
                norm_q=norm_q,
            )
            dll_traced = self.linked_list.search(
                query,
                field=bench_field,
                capture_trace=True,
                norm_q=norm_q,
                prefix_only=prefix_mode,
            )
            lin_traced = ClassicalSearchAlgorithms.linear_search(
                self.raw_books,
                query,
                field=bench_field,
                norm_metas=self.raw_metas,
                capture_trace=True,
                norm_q=norm_q,
                prefix_only=prefix_mode,
            )

            runs = [
                {"key": "bst", "label": "AVL Binary Search Tree", **self._summary_of(bst_res)},
                {"key": "binary", "label": "Binary Search (Sorted Array)", **self._summary_of(bin_res)},
                {"key": "jump", "label": "Jump Search (Block √n)", **self._summary_of(jmp_res)},
                {"key": "linked_list", "label": "Doubly Linked List", **self._summary_of(dll_res)},
                {"key": "linear", "label": "Linear Search (Full Scan)", **self._summary_of(lin_res)},
                {"key": "python_builtin", "label": "Python Built-in (C bisect / comp)", **self._summary_of(py_res)},
            ]

            canonical_results = bst_res["results"]
            matched_ids = {int(b["id"]) for b in canonical_results}
            visited_bst = {
                int(step["book_id"])
                for step in bst_traced.get("trace", [])
                if "book_id" in step
            }

            return {
                "query": query,
                "field": bench_field,
                "predicate": "title_prefix" if prefix_mode else f"{bench_field}_contains",
                "repeats": reps,
                "stat": "median",
                "total_books_indexed": len(self.raw_books),
                "bst_height": self.bst.height(),
                "benchmarks": runs,
                "results": canonical_results,
                "traces": {
                    "bst": bst_traced["trace"],
                    "binary": bin_traced["trace"],
                    "jump": jmp_traced["trace"],
                    "linked_list": dll_traced["trace"],
                    "linear": lin_traced["trace"],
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
            "min_us": res.get("min_us", res["elapsed_us"]),
            "match_count": len(res["results"]),
            "mode": res.get("mode", ""),
        }
