"""Content-Based Book Recommendation Engine using Inverted Token Indexes & O(C) Max-Heap."""

from __future__ import annotations

import math
import re
import threading
import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Optional

from backend.dsa_structures import MaxHeap, normalize_text

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_MIN_STEM_LEN = 5

# Cross-domain affinity map so closely related categories also surface smart discoveries
RELATED_CATEGORIES: dict[str, set[str]] = {
    "Robotics & Autonomous Systems": {
        "Artificial Intelligence & ML",
        "Engineering & Core Textbooks",
        "Research Papers",
        "Science & Physics",
    },
    "Artificial Intelligence & ML": {
        "Robotics & Autonomous Systems",
        "Engineering & Core Textbooks",
        "Research Papers",
    },
    "Engineering & Core Textbooks": {
        "Robotics & Autonomous Systems",
        "Artificial Intelligence & ML",
        "Science & Physics",
        "Research Papers",
    },
    "Research Papers": {
        "Robotics & Autonomous Systems",
        "Artificial Intelligence & ML",
        "Engineering & Core Textbooks",
        "Science & Physics",
    },
    "Popular Book Series": {
        "Fictional Books",
        "Story Books",
        "Horror Books",
        "Mystery & Thriller",
    },
    "Story Books": {"Popular Book Series", "Fictional Books"},
    "Fictional Books": {
        "Popular Book Series",
        "Story Books",
        "Mystery & Thriller",
        "Psychology & Philosophy",
    },
    "Horror Books": {"Mystery & Thriller", "Popular Book Series", "Fictional Books"},
    "Science & Physics": {
        "Robotics & Autonomous Systems",
        "Engineering & Core Textbooks",
        "Research Papers",
    },
    "Mystery & Thriller": {"Horror Books", "Fictional Books", "Popular Book Series"},
    "Psychology & Philosophy": {"Fictional Books", "Artificial Intelligence & ML"},
}

# Precomputed normalized category affinity lookup (eliminates raw-string casing/spacing mismatches)
NORMALIZED_RELATED_CATEGORIES: dict[str, frozenset[str]] = {
    normalize_text(cat): frozenset(normalize_text(rc) for rc in rel_set if normalize_text(rc))
    for cat, rel_set in RELATED_CATEGORIES.items()
}


def tokenize_words(text: Any) -> tuple[str, ...]:
    """Extract lowercase alphanumeric whole-word tokens."""
    if not text:
        return ()
    return tuple(_TOKEN_RE.findall(str(text).lower()))


def parse_optional_rating(raw: Any) -> Optional[float]:
    """Unified rating policy: missing or non-positive values are treated as unrated (None)."""
    if raw is None or raw == "":
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    if math.isnan(val) or val <= 0.0:
        return None
    return val


@dataclass(slots=True)
class _BookRecDoc:
    """Precomputed normalized fields & token sets for O(1) per-candidate scoring."""

    book_id: int
    cat_norm: str
    kw_list: tuple[str, ...]
    kw_set: frozenset[str]
    kw_tokens: frozenset[str]
    title_norm: str
    title_tokens: frozenset[str]
    desc_norm: str
    desc_tokens: frozenset[str]
    authors: frozenset[str]
    rating: Optional[float]


def _build_rec_doc(book: dict[str, Any]) -> _BookRecDoc:
    bid = int(book["id"])
    cat_norm = normalize_text(book.get("category", ""))

    raw_kws = book.get("keywords")
    if raw_kws is None:
        kw_iter: list[Any] = []
    elif isinstance(raw_kws, str):
        kw_iter = [k.strip() for k in raw_kws.split(",")]
    else:
        kw_iter = list(raw_kws)

    kw_list = tuple(normalize_text(k) for k in kw_iter if normalize_text(k))
    kw_set = frozenset(kw_list)
    kw_tokens = frozenset(tok for kw in kw_list for tok in tokenize_words(kw))

    title_norm = normalize_text(book.get("title", ""))
    title_tokens = frozenset(tokenize_words(title_norm))

    desc_norm = normalize_text(book.get("description", ""))
    desc_tokens = frozenset(tokenize_words(desc_norm))

    authors = frozenset(
        normalize_text(a)
        for a in str(book.get("author") or "").split(",")
        if normalize_text(a)
    )
    rating = parse_optional_rating(book.get("rating"))

    return _BookRecDoc(
        book_id=bid,
        cat_norm=cat_norm,
        kw_list=kw_list,
        kw_set=kw_set,
        kw_tokens=kw_tokens,
        title_norm=title_norm,
        title_tokens=title_tokens,
        desc_norm=desc_norm,
        desc_tokens=desc_tokens,
        authors=authors,
        rating=rating,
    )


def _tokens_match_target(
    query_tokens: tuple[str, ...], target_tokens: frozenset[str]
) -> bool:
    """Whole-token matching with optional >=5-char prefix stemming (prevents 'ai' -> 'rail')."""
    if not query_tokens or not target_tokens:
        return False
    for qt in query_tokens:
        if qt in target_tokens:
            continue
        if len(qt) >= _MIN_STEM_LEN and any(
            len(tt) >= _MIN_STEM_LEN and (tt.startswith(qt) or qt.startswith(tt))
            for tt in target_tokens
        ):
            continue
        return False
    return True


class BookRecommendationEngine:
    """Recommends books by Categories, Keywords, or Seed Book via Inverted Indexes + O(C) MaxHeap."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.books_by_id: dict[int, dict[str, Any]] = {}
        self.docs_by_id: dict[int, _BookRecDoc] = {}
        self.category_index: dict[str, set[int]] = defaultdict(set)
        self.keyword_index: dict[str, set[int]] = defaultdict(set)
        self.keyword_token_index: dict[str, set[int]] = defaultdict(set)
        self.title_token_index: dict[str, set[int]] = defaultdict(set)
        self.desc_token_index: dict[str, set[int]] = defaultdict(set)
        self.keyword_idf: dict[str, float] = {}

    def rebuild(self, books: list[dict[str, Any]]) -> None:
        """Precompute normalized docs, inverted phrase/token indexes, and IDF weights atomically."""
        new_books: dict[int, dict[str, Any]] = {}
        new_docs: dict[int, _BookRecDoc] = {}
        new_cat_idx: dict[str, set[int]] = defaultdict(set)
        new_kw_idx: dict[str, set[int]] = defaultdict(set)
        new_kw_tok_idx: dict[str, set[int]] = defaultdict(set)
        new_title_tok_idx: dict[str, set[int]] = defaultdict(set)
        new_desc_tok_idx: dict[str, set[int]] = defaultdict(set)

        for b in books:
            bid = int(b["id"])
            doc = _build_rec_doc(b)
            new_books[bid] = b
            new_docs[bid] = doc

            if doc.cat_norm:
                new_cat_idx[doc.cat_norm].add(bid)
            for kw in doc.kw_set:
                new_kw_idx[kw].add(bid)
            for tok in doc.kw_tokens:
                new_kw_tok_idx[tok].add(bid)
            for tok in doc.title_tokens:
                new_title_tok_idx[tok].add(bid)
            for tok in doc.desc_tokens:
                new_desc_tok_idx[tok].add(bid)

        total_docs = max(1, len(new_books))
        new_idf: dict[str, float] = {}
        for kw_norm, doc_ids in new_kw_idx.items():
            df = len(doc_ids)
            new_idf[kw_norm] = math.log((total_docs + 1.0) / (df + 1.0)) + 1.0

        with self._lock:
            self.books_by_id = new_books
            self.docs_by_id = new_docs
            self.category_index = new_cat_idx
            self.keyword_index = new_kw_idx
            self.keyword_token_index = new_kw_tok_idx
            self.title_token_index = new_title_tok_idx
            self.desc_token_index = new_desc_tok_idx
            self.keyword_idf = new_idf

    def upsert_book(self, book: dict[str, Any]) -> None:
        """Incrementally insert or update a single book in all inverted indexes."""
        with self._lock:
            bid = int(book["id"])
            if bid in self.books_by_id:
                self._remove_book_unlocked(bid)

            doc = _build_rec_doc(book)
            self.books_by_id[bid] = book
            self.docs_by_id[bid] = doc

            if doc.cat_norm:
                self.category_index[doc.cat_norm].add(bid)
            for kw in doc.kw_set:
                self.keyword_index[kw].add(bid)
            for tok in doc.kw_tokens:
                self.keyword_token_index[tok].add(bid)
            for tok in doc.title_tokens:
                self.title_token_index[tok].add(bid)
            for tok in doc.desc_tokens:
                self.desc_token_index[tok].add(bid)

            self._recompute_idf_unlocked()

    def remove_book(self, book_id: int) -> bool:
        """Incrementally remove a book from all inverted indexes."""
        with self._lock:
            removed = self._remove_book_unlocked(int(book_id))
            if removed:
                self._recompute_idf_unlocked()
            return removed

    def _remove_book_unlocked(self, bid: int) -> bool:
        old_doc = self.docs_by_id.pop(bid, None)
        self.books_by_id.pop(bid, None)
        if old_doc is None:
            return False

        if old_doc.cat_norm and old_doc.cat_norm in self.category_index:
            self.category_index[old_doc.cat_norm].discard(bid)
            if not self.category_index[old_doc.cat_norm]:
                del self.category_index[old_doc.cat_norm]

        for kw in old_doc.kw_set:
            if kw in self.keyword_index:
                self.keyword_index[kw].discard(bid)
                if not self.keyword_index[kw]:
                    del self.keyword_index[kw]

        for tok in old_doc.kw_tokens:
            if tok in self.keyword_token_index:
                self.keyword_token_index[tok].discard(bid)
                if not self.keyword_token_index[tok]:
                    del self.keyword_token_index[tok]

        for tok in old_doc.title_tokens:
            if tok in self.title_token_index:
                self.title_token_index[tok].discard(bid)
                if not self.title_token_index[tok]:
                    del self.title_token_index[tok]

        for tok in old_doc.desc_tokens:
            if tok in self.desc_token_index:
                self.desc_token_index[tok].discard(bid)
                if not self.desc_token_index[tok]:
                    del self.desc_token_index[tok]

        return True

    def _recompute_idf_unlocked(self) -> None:
        total_docs = max(1, len(self.books_by_id))
        self.keyword_idf = {
            kw: math.log((total_docs + 1.0) / (len(ids) + 1.0)) + 1.0
            for kw, ids in self.keyword_index.items()
            if ids
        }

    def _gather_token_posting_ids(
        self, token_index: dict[str, set[int]], query_tokens: tuple[str, ...]
    ) -> set[int]:
        """Intersect posting lists for multi-token queries with >=5-char stem expansion."""
        if not query_tokens:
            return set()
        per_token_sets: list[set[int]] = []
        for qt in query_tokens:
            hits = set(token_index.get(qt, ()))
            if len(qt) >= _MIN_STEM_LEN:
                for indexed_tok, ids in token_index.items():
                    if len(indexed_tok) >= _MIN_STEM_LEN and (
                        indexed_tok.startswith(qt) or qt.startswith(indexed_tok)
                    ):
                        hits |= ids
            if not hits:
                return set()
            per_token_sets.append(hits)

        # Intersect smallest posting lists first
        per_token_sets.sort(key=len)
        acc = set(per_token_sets[0])
        for s in per_token_sets[1:]:
            acc &= s
            if not acc:
                break
        return acc

    def recommend_for_book(
        self, book_id: int, limit: int = 8, available_only: bool = False
    ) -> dict[str, Any]:
        """Recommend related books for `book_id` using Category + IDF Jaccard + O(C) MaxHeap."""
        t0 = time.perf_counter_ns()
        with self._lock:
            seed = self.books_by_id.get(book_id)
            seed_doc = self.docs_by_id.get(book_id)
            if not seed or not seed_doc:
                return {
                    "seed_book": None,
                    "recommendations": [],
                    "empty_reason": "Seed book not found.",
                    "elapsed_us": 0.0,
                }

            related_cat_norms = NORMALIZED_RELATED_CATEGORIES.get(
                seed_doc.cat_norm, frozenset()
            )
            seed_long_tokens = {tok for tok in seed_doc.kw_tokens if len(tok) > 3}

            # Gather candidates via inverted indexes instead of blindly scanning unrelated items
            candidate_ids: set[int] = set()
            if seed_doc.cat_norm:
                candidate_ids |= self.category_index.get(seed_doc.cat_norm, set())
            for rc_norm in related_cat_norms:
                candidate_ids |= self.category_index.get(rc_norm, set())
            for kw in seed_doc.kw_set:
                candidate_ids |= self.keyword_index.get(kw, set())
            for tok in seed_long_tokens:
                candidate_ids |= self.keyword_token_index.get(tok, set())

            # Include same-author candidates
            if seed_doc.authors:
                for cid, cdoc in self.docs_by_id.items():
                    if seed_doc.authors & cdoc.authors:
                        candidate_ids.add(cid)

            candidate_ids.discard(book_id)

            heap_entries: list[tuple[float, int, dict[str, Any]]] = []
            candidates_evaluated = 0

            for cand_id in candidate_ids:
                cand = self.books_by_id[cand_id]
                cdoc = self.docs_by_id[cand_id]
                if available_only and int(cand.get("available_copies", 0)) <= 0:
                    continue

                candidates_evaluated += 1
                score = 0.0
                reasons: list[str] = []

                # 1. Category similarity (normalized comparison)
                cand_cat_label = cand.get("category", "")
                same_cat = bool(seed_doc.cat_norm and cdoc.cat_norm == seed_doc.cat_norm)
                if same_cat:
                    score += 36.0
                    reasons.append(f"Same Category ({cand_cat_label})")
                elif cdoc.cat_norm in related_cat_norms:
                    score += 14.0
                    reasons.append(f"Related Field ({cand_cat_label})")

                # 2. Shared keywords weighted by Inverse Document Frequency (IDF)
                shared_exact = sorted(seed_doc.kw_set & cdoc.kw_set)
                cand_long_tokens = {tok for tok in cdoc.kw_tokens if len(tok) > 3}
                exact_covered_tokens = {
                    tok for kw in shared_exact for tok in tokenize_words(kw)
                }
                shared_tokens = (seed_long_tokens & cand_long_tokens) - exact_covered_tokens

                if shared_exact:
                    idf_sum = sum(self.keyword_idf.get(k, 1.2) for k in shared_exact)
                    union_len = max(1, len(seed_doc.kw_set | cdoc.kw_set))
                    jaccard = len(shared_exact) / union_len
                    kw_points = min(46.0, idf_sum * 9.5 + jaccard * 22.0)
                    score += kw_points
                    reasons.append(
                        f"{len(shared_exact)} shared keyword{'s' if len(shared_exact) > 1 else ''}"
                    )

                if shared_tokens:
                    score += min(10.0, len(shared_tokens) * 3.5)

                # 3. Author affinity
                same_author = bool(seed_doc.authors and (seed_doc.authors & cdoc.authors))
                if same_author:
                    score += 16.0
                    reasons.append(f"Same Author ({cand['author']})")

                if score <= 5.0:
                    continue

                # 4. Consistent rating tie-breaker boost (unrated items get 0.0 boost)
                rating_boost = (
                    0.0
                    if cdoc.rating is None
                    else max(0.0, (cdoc.rating - 3.5) * 3.2)
                )
                raw_score = score + rating_boost
                display_score = min(99, max(1, int(round(raw_score))))

                heap_entries.append(
                    (
                        raw_score,
                        cand_id,
                        {
                            "book": cand,
                            "match_score": display_score,
                            "raw_score": round(raw_score, 2),
                            "same_category": same_cat,
                            "same_author": same_author,
                            "shared_keywords": shared_exact[:5],
                            "reasons": reasons,
                        },
                    )
                )

            # Bottom-up O(C) Floyd heapify + O(K log C) extraction -> true O(C + K log C)
            heap = MaxHeap()
            heap.heapify(heap_entries)
            top_items = heap.pop_top_k(limit)

        elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
        return {
            "seed_book": seed,
            "engine": "Inverted Index + IDF Jaccard + Floyd O(C) Max-Heap Top-K",
            "complexity": "O(C + K log C)",
            "candidates_evaluated": candidates_evaluated,
            "elapsed_us": round(elapsed_us, 2),
            "empty_reason": None if top_items else "No related books satisfied the current filters.",
            "recommendations": top_items,
        }

    def recommend_by_preferences(
        self,
        categories: Optional[list[str]] = None,
        keywords: Optional[list[str]] = None,
        min_rating: float = 0.0,
        available_only: bool = False,
        limit: int = 12,
    ) -> dict[str, Any]:
        """Recommend books matching Categories and/or Keywords via Inverted Token Index + O(C) MaxHeap."""
        t0 = time.perf_counter_ns()
        sel_cats = {normalize_text(c) for c in (categories or []) if normalize_text(c)}
        sel_kws: list[tuple[str, tuple[str, ...]]] = []
        seen_q_kw: set[str] = set()
        for raw_k in keywords or []:
            kn = normalize_text(raw_k)
            if kn and kn not in seen_q_kw:
                seen_q_kw.add(kn)
                sel_kws.append((kn, tokenize_words(kn)))

        with self._lock:
            if not self.books_by_id:
                return {
                    "engine": "Inverted Keyword/Token/Category Index + Floyd O(C) Binary Max-Heap",
                    "complexity": "O(C + K log C)",
                    "candidates_evaluated": 0,
                    "elapsed_us": 0.0,
                    "fallback_used": False,
                    "empty_reason": "The library catalog is currently empty.",
                    "recommendations": [],
                }

            # Precompute expanded adjacent categories once using NORMALIZED_RELATED_CATEGORIES
            adjacent_cats: set[str] = set()
            for c_norm in sel_cats:
                adjacent_cats |= (
                    NORMALIZED_RELATED_CATEGORIES.get(c_norm, frozenset()) - sel_cats
                )

            # Gather candidate IDs strictly via Inverted Indexes (O(1) hash/posting lookups, zero O(K*N) scan)
            candidate_ids: set[int] = set()
            has_filters = bool(sel_cats or sel_kws)

            if has_filters:
                for c_norm in sel_cats:
                    candidate_ids |= self.category_index.get(c_norm, set())
                for rc_norm in adjacent_cats:
                    candidate_ids |= self.category_index.get(rc_norm, set())

                for kw_norm, kw_tokens in sel_kws:
                    if kw_norm in self.keyword_index:
                        candidate_ids |= self.keyword_index[kw_norm]
                    candidate_ids |= self._gather_token_posting_ids(
                        self.keyword_token_index, kw_tokens
                    )
                    candidate_ids |= self._gather_token_posting_ids(
                        self.title_token_index, kw_tokens
                    )
                    candidate_ids |= self._gather_token_posting_ids(
                        self.desc_token_index, kw_tokens
                    )
            else:
                candidate_ids = set(self.books_by_id.keys())

            heap_entries: list[tuple[float, int, dict[str, Any]]] = []
            evaluated = 0

            for bid in candidate_ids:
                book = self.books_by_id[bid]
                doc = self.docs_by_id[bid]

                # Consistent rating policy: unrated (None) is dropped when min_rating > 0, no phantom 4.0 boost
                if min_rating > 0.0 and (doc.rating is None or doc.rating < min_rating):
                    continue
                if available_only and int(book.get("available_copies", 0)) <= 0:
                    continue

                evaluated += 1
                score = 0.0
                matched_kws: list[str] = []
                reasons: list[str] = []

                if sel_cats:
                    if doc.cat_norm in sel_cats:
                        score += 42.0
                        reasons.append(f"Category: {book['category']}")
                    elif doc.cat_norm in adjacent_cats:
                        score += 15.0
                        reasons.append(f"Adjacent Category: {book['category']}")

                for q_kw, q_tokens in sel_kws:
                    if q_kw in doc.kw_set:
                        idf = self.keyword_idf.get(q_kw, 1.5)
                        score += 18.0 * min(2.0, idf / 1.5)
                        matched_kws.append(q_kw)
                    elif _tokens_match_target(q_tokens, doc.kw_tokens):
                        score += 12.0
                        matched_kws.append(q_kw)
                    elif _tokens_match_target(q_tokens, doc.title_tokens):
                        score += 14.0
                        matched_kws.append(q_kw)
                    elif _tokens_match_target(q_tokens, doc.desc_tokens):
                        score += 7.0
                        matched_kws.append(q_kw)

                if matched_kws:
                    reasons.append(f"Matched: {', '.join(matched_kws[:4])}")

                if not has_filters:
                    base_rating = doc.rating if doc.rating is not None else 0.0
                    score = base_rating * 18.0 + (1.0 if base_rating == 0.0 else 0.0)
                    reasons.append("Top Rated Library Pick")

                if score <= 0.0:
                    continue

                rating_bonus = (doc.rating * 2.5) if doc.rating is not None else 0.0
                raw_score = score + rating_bonus
                display_score = min(99, max(1, int(round(raw_score))))

                heap_entries.append(
                    (
                        raw_score,
                        bid,
                        {
                            "book": book,
                            "match_score": display_score,
                            "raw_score": round(raw_score, 2),
                            "same_category": doc.cat_norm in sel_cats if sel_cats else False,
                            "shared_keywords": matched_kws[:6]
                            or list(book.get("keywords") or [])[:3],
                            "reasons": reasons,
                        },
                    )
                )

            # Bottom-up O(C) Floyd heapify + O(K log C) extraction -> true O(C + K log C)
            heap = MaxHeap()
            heap.heapify(heap_entries)
            top_recs = heap.pop_top_k(limit)

            fallback_used = False
            empty_reason: Optional[str] = None

            # Non-silent empty-result handling: fall back to top-rated picks with explicit reason
            if not top_recs and has_filters:
                fallback_entries: list[tuple[float, int, dict[str, Any]]] = []
                for bid, book in self.books_by_id.items():
                    doc = self.docs_by_id[bid]
                    if min_rating > 0.0 and (doc.rating is None or doc.rating < min_rating):
                        continue
                    if available_only and int(book.get("available_copies", 0)) <= 0:
                        continue
                    r_val = doc.rating if doc.rating is not None else 0.0
                    fb_raw = r_val * 16.0 + 1.0
                    fallback_entries.append(
                        (
                            fb_raw,
                            bid,
                            {
                                "book": book,
                                "match_score": min(95, max(1, int(round(fb_raw)))),
                                "raw_score": round(fb_raw, 2),
                                "same_category": False,
                                "shared_keywords": list(book.get("keywords") or [])[:3],
                                "reasons": ["Fallback: Top Rated Library Pick"],
                                "is_fallback": True,
                            },
                        )
                    )

                if fallback_entries:
                    fb_heap = MaxHeap()
                    fb_heap.heapify(fallback_entries)
                    top_recs = fb_heap.pop_top_k(limit)
                    fallback_used = True
                    empty_reason = (
                        "No direct keyword or category matches were found — showing top-rated library picks instead."
                    )
                else:
                    empty_reason = (
                        "No titles in the catalog matched your filters and rating/availability constraints."
                    )

        elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
        return {
            "engine": "Inverted Keyword/Token/Category Index + Floyd O(C) Binary Max-Heap",
            "complexity": "O(C + K log C)",
            "candidates_evaluated": evaluated,
            "elapsed_us": round(elapsed_us, 2),
            "fallback_used": fallback_used,
            "empty_reason": empty_reason,
            "recommendations": top_recs,
        }
