"""Content-Based Book Recommendation Engine using Inverted Indexes & Custom Max-Heap."""

from __future__ import annotations

import math
import time
from collections import defaultdict
from typing import Any, Optional

from backend.dsa_structures import MaxHeap, normalize_text

# Cross-domain affinity map so closely related categories also surface smart discoveries
RELATED_CATEGORIES: dict[str, set[str]] = {
    "Robotics & Autonomous Systems": {"Artificial Intelligence & ML", "Engineering & Core Textbooks", "Research Papers", "Science & Physics"},
    "Artificial Intelligence & ML": {"Robotics & Autonomous Systems", "Engineering & Core Textbooks", "Research Papers"},
    "Engineering & Core Textbooks": {"Robotics & Autonomous Systems", "Artificial Intelligence & ML", "Science & Physics", "Research Papers"},
    "Research Papers": {"Robotics & Autonomous Systems", "Artificial Intelligence & ML", "Engineering & Core Textbooks", "Science & Physics"},
    "Popular Book Series": {"Fictional Books", "Story Books", "Horror Books", "Mystery & Thriller"},
    "Story Books": {"Popular Book Series", "Fictional Books"},
    "Fictional Books": {"Popular Book Series", "Story Books", "Mystery & Thriller", "Psychology & Philosophy"},
    "Horror Books": {"Mystery & Thriller", "Popular Book Series", "Fictional Books"},
    "Science & Physics": {"Robotics & Autonomous Systems", "Engineering & Core Textbooks", "Research Papers"},
    "Mystery & Thriller": {"Horror Books", "Fictional Books", "Popular Book Series"},
    "Psychology & Philosophy": {"Fictional Books", "Artificial Intelligence & ML"},
}


class BookRecommendationEngine:
    """Recommends books by Categories, Keywords, or Target Book using Inverted Index + MaxHeap."""

    def __init__(self) -> None:
        self.books_by_id: dict[int, dict[str, Any]] = {}
        self.category_index: dict[str, set[int]] = defaultdict(set)
        self.keyword_index: dict[str, set[int]] = defaultdict(set)
        self.keyword_idf: dict[str, float] = {}

    def rebuild(self, books: list[dict[str, Any]]) -> None:
        """Build inverted indexes and IDF weights across all library books."""
        self.books_by_id.clear()
        self.category_index.clear()
        self.keyword_index.clear()
        self.keyword_idf.clear()

        total_docs = max(1, len(books))
        for b in books:
            bid = int(b["id"])
            self.books_by_id[bid] = b
            cat_norm = normalize_text(b.get("category", ""))
            if cat_norm:
                self.category_index[cat_norm].add(bid)

            for kw in b.get("keywords", []):
                kw_norm = normalize_text(kw)
                if kw_norm:
                    self.keyword_index[kw_norm].add(bid)

        for kw_norm, doc_ids in self.keyword_index.items():
            df = len(doc_ids)
            self.keyword_idf[kw_norm] = math.log((total_docs + 1.0) / (df + 1.0)) + 1.0

    def recommend_for_book(
        self, book_id: int, limit: int = 8, available_only: bool = False
    ) -> dict[str, Any]:
        """Recommend related books for `book_id` using Category + IDF Keyword Jaccard + MaxHeap."""
        t0 = time.perf_counter_ns()
        seed = self.books_by_id.get(book_id)
        if not seed:
            return {"seed_book": None, "recommendations": [], "elapsed_us": 0.0}

        seed_cat = seed.get("category", "")
        seed_kws = [normalize_text(k) for k in seed.get("keywords", []) if normalize_text(k)]
        seed_kw_set = set(seed_kws)
        seed_authors = {
            normalize_text(a) for a in str(seed.get("author", "")).split(",") if a.strip()
        }
        related_cats = RELATED_CATEGORIES.get(seed_cat, set())

        heap = MaxHeap()
        candidates_evaluated = 0

        for cand_id, cand in self.books_by_id.items():
            if cand_id == book_id:
                continue
            if available_only and int(cand.get("available_copies", 0)) <= 0:
                continue

            candidates_evaluated += 1
            score = 0.0
            reasons: list[str] = []

            # 1. Category similarity
            cand_cat = cand.get("category", "")
            same_cat = cand_cat == seed_cat
            if same_cat:
                score += 36.0
                reasons.append(f"Same Category ({cand_cat})")
            elif cand_cat in related_cats:
                score += 14.0
                reasons.append(f"Related Field ({cand_cat})")

            # 2. Shared keywords weighted by Inverse Document Frequency (IDF)
            cand_kws = [
                normalize_text(k) for k in cand.get("keywords", []) if normalize_text(k)
            ]
            cand_kw_set = set(cand_kws)
            shared_exact = sorted(seed_kw_set & cand_kw_set)

            # Also detect partial token overlap between multi-word keywords
            seed_tokens = {tok for kw in seed_kw_set for tok in kw.split() if len(tok) > 3}
            cand_tokens = {tok for kw in cand_kw_set for tok in kw.split() if len(tok) > 3}
            shared_tokens = (seed_tokens & cand_tokens) - {
                tok for kw in shared_exact for tok in kw.split()
            }

            if shared_exact:
                idf_sum = sum(self.keyword_idf.get(k, 1.2) for k in shared_exact)
                union_len = max(1, len(seed_kw_set | cand_kw_set))
                jaccard = len(shared_exact) / union_len
                kw_points = min(46.0, idf_sum * 9.5 + jaccard * 22.0)
                score += kw_points
                reasons.append(f"{len(shared_exact)} shared keyword{'s' if len(shared_exact) > 1 else ''}")

            if shared_tokens:
                score += min(10.0, len(shared_tokens) * 3.5)

            # 3. Author affinity
            cand_authors = {
                normalize_text(a) for a in str(cand.get("author", "")).split(",") if a.strip()
            }
            same_author = bool(seed_authors & cand_authors)
            if same_author:
                score += 16.0
                reasons.append(f"Same Author ({cand['author']})")

            if score <= 5.0:
                continue

            # 4. Rating tie-breaker boost (up to +5 pts)
            rating_boost = max(0.0, (float(cand.get("rating", 4.0)) - 3.5) * 3.2)
            total_score = min(99.0, round(score + rating_boost, 1))

            heap.push(
                total_score,
                cand_id,
                {
                    "book": cand,
                    "match_score": int(round(total_score)),
                    "same_category": same_cat,
                    "same_author": same_author,
                    "shared_keywords": shared_exact[:5],
                    "reasons": reasons,
                },
            )

        top_items = heap.pop_top_k(limit)
        elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
        return {
            "seed_book": seed,
            "engine": "Inverted Index + IDF Jaccard + Binary Max-Heap Top-K",
            "complexity": "O(C + K log C)",
            "candidates_evaluated": candidates_evaluated,
            "elapsed_us": round(elapsed_us, 2),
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
        """Recommend books matching user-selected Categories and/or Keywords via Inverted Index + MaxHeap."""
        t0 = time.perf_counter_ns()
        sel_cats = {normalize_text(c) for c in (categories or []) if normalize_text(c)}
        sel_kws = [normalize_text(k) for k in (keywords or []) if normalize_text(k)]

        # Gather candidate IDs via Inverted Index if filters supplied, else top-rated catalog discovery
        candidate_ids: set[int] = set()
        if sel_cats or sel_kws:
            for c_norm in sel_cats:
                candidate_ids |= self.category_index.get(c_norm, set())
                # Include related categories with lower weight if desired
                for orig_cat, rel_set in RELATED_CATEGORIES.items():
                    if normalize_text(orig_cat) == c_norm:
                        for rc in rel_set:
                            candidate_ids |= self.category_index.get(normalize_text(rc), set())

            for kw_norm in sel_kws:
                if kw_norm in self.keyword_index:
                    candidate_ids |= self.keyword_index[kw_norm]
                # Substring match across inverted keyword dictionary + title/description
                for indexed_kw, ids in self.keyword_index.items():
                    if kw_norm in indexed_kw or indexed_kw in kw_norm:
                        candidate_ids |= ids
                for bid, b in self.books_by_id.items():
                    if kw_norm in normalize_text(b["title"]) or kw_norm in normalize_text(
                        b.get("description", "")
                    ):
                        candidate_ids.add(bid)
        else:
            candidate_ids = set(self.books_by_id.keys())

        heap = MaxHeap()
        evaluated = 0

        for bid in candidate_ids:
            book = self.books_by_id[bid]
            if float(book.get("rating", 0.0)) < min_rating:
                continue
            if available_only and int(book.get("available_copies", 0)) <= 0:
                continue

            evaluated += 1
            score = 0.0
            matched_kws: list[str] = []
            reasons: list[str] = []

            book_cat_norm = normalize_text(book.get("category", ""))
            book_kws_norm = [normalize_text(k) for k in book.get("keywords", [])]
            title_norm = normalize_text(book.get("title", ""))
            desc_norm = normalize_text(book.get("description", ""))

            if sel_cats:
                if book_cat_norm in sel_cats:
                    score += 42.0
                    reasons.append(f"Category: {book['category']}")
                else:
                    # Check related category
                    for orig_cat, rel_set in RELATED_CATEGORIES.items():
                        if normalize_text(orig_cat) in sel_cats and book.get("category") in rel_set:
                            score += 15.0
                            reasons.append(f"Adjacent Category: {book['category']}")
                            break

            for q_kw in sel_kws:
                if q_kw in book_kws_norm:
                    idf = self.keyword_idf.get(q_kw, 1.5)
                    score += 18.0 * min(2.0, idf / 1.5)
                    matched_kws.append(q_kw)
                elif any(q_kw in bkw or bkw in q_kw for bkw in book_kws_norm):
                    score += 12.0
                    matched_kws.append(q_kw)
                elif q_kw in title_norm:
                    score += 14.0
                    matched_kws.append(q_kw)
                elif q_kw in desc_norm:
                    score += 7.0
                    matched_kws.append(q_kw)

            if matched_kws:
                reasons.append(f"Matched: {', '.join(matched_kws[:4])}")

            if not sel_cats and not sel_kws:
                score = float(book.get("rating", 4.0)) * 18.0
                reasons.append("Top Rated Library Pick")

            if score <= 0.0:
                continue

            rating_bonus = float(book.get("rating", 4.0)) * 2.5
            final_score = min(99.0, round(score + rating_bonus, 1))

            heap.push(
                final_score,
                bid,
                {
                    "book": book,
                    "match_score": int(round(final_score)),
                    "same_category": book_cat_norm in sel_cats if sel_cats else False,
                    "shared_keywords": matched_kws[:6] or book.get("keywords", [])[:3],
                    "reasons": reasons,
                },
            )

        top_recs = heap.pop_top_k(limit)
        elapsed_us = (time.perf_counter_ns() - t0) / 1000.0
        return {
            "engine": "Inverted Keyword/Category Index + Binary Max-Heap",
            "complexity": "O(|Candidates| + K log |Candidates|)",
            "candidates_evaluated": evaluated,
            "elapsed_us": round(elapsed_us, 2),
            "recommendations": top_recs,
        }
