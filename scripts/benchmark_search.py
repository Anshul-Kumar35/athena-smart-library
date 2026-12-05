"""Reproducible Search Benchmark comparing custom DSA engines vs Python built-ins.

Usage:
    python scripts/benchmark_search.py
"""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.database import get_all_books
from backend.dsa_structures import ClassicalSearchAlgorithms, LibraryDSAEngine, normalize_text


def run_suite(books: list[dict], query: str, iterations: int = 500) -> list[dict]:
    engine = LibraryDSAEngine()
    engine.rebuild(books)
    norm_q = normalize_text(query)

    candidates = [
        ("AVL Binary Search Tree", "O(log n + k)", lambda: engine.bst.search(query)),
        (
            "Binary Search (Sorted Array)",
            "O(log n + k)",
            lambda: ClassicalSearchAlgorithms.binary_search(engine.sorted_title_books, query),
        ),
        (
            "Jump Search (Block √n)",
            "O(√n + k)",
            lambda: ClassicalSearchAlgorithms.jump_search(engine.sorted_title_books, query),
        ),
        (
            "Doubly Linked List",
            "O(n)",
            lambda: engine.linked_list.search(query, field="title"),
        ),
        (
            "Linear Search (Multi-Field)",
            "O(n)",
            lambda: ClassicalSearchAlgorithms.linear_search(engine.raw_books, query, field="title"),
        ),
        (
            "Python Built-in (bisect_left)",
            "O(log n + k) [C]",
            lambda: ClassicalSearchAlgorithms.python_builtin_bisect(
                engine.sorted_title_books, engine.sorted_title_keys, query
            ),
        ),
        (
            "Python Built-in (list-comp scan)",
            "O(n) [C]",
            lambda: {
                "comparisons": len(engine.raw_books),
                "results": [
                    b for b in engine.raw_books if norm_q in normalize_text(b["title"])
                ],
            },
        ),
    ]

    rows = []
    for name, complexity, fn in candidates:
        # Warmup
        sample = fn()
        samples_us = []
        for _ in range(iterations):
            t0 = time.perf_counter_ns()
            fn()
            samples_us.append((time.perf_counter_ns() - t0) / 1000.0)

        rows.append(
            {
                "name": name,
                "complexity": complexity,
                "median_us": round(statistics.median(samples_us), 2),
                "mean_us": round(statistics.mean(samples_us), 2),
                "comparisons": sample["comparisons"],
                "matches": len(sample["results"]),
            }
        )
    return rows


def build_scaled_catalog(base_books: list[dict], target_n: int = 5000) -> list[dict]:
    scaled = []
    idx = 1
    while len(scaled) < target_n:
        for b in base_books:
            if len(scaled) >= target_n:
                break
            copy_b = dict(b)
            copy_b["id"] = idx
            if idx > len(base_books):
                copy_b["title"] = f"{b['title']} (Vol. {idx})"
            scaled.append(copy_b)
            idx += 1
    return scaled


def print_markdown_table(title: str, rows: list[dict]) -> None:
    print(f"\n### {title}\n")
    print("| Algorithm / Implementation | Time Complexity | Comparisons | Median Latency (µs) | Mean Latency (µs) | Matches |")
    print("| :--- | :--- | ---: | ---: | ---: | ---: |")
    for r in rows:
        print(
            f"| **{r['name']}** | `{r['complexity']}` | {r['comparisons']:,} | "
            f"**{r['median_us']:.2f} µs** | {r['mean_us']:.2f} µs | {r['matches']} |"
        )


def main() -> None:
    books = get_all_books()
    query = "Probabilistic Robotics"

    rows_306 = run_suite(books, query=query, iterations=800)
    print_markdown_table(f"Catalog N = {len(books)} Real Books (Query: `{query}`)", rows_306)

    books_5k = build_scaled_catalog(books, target_n=5000)
    rows_5k = run_suite(books_5k, query=query, iterations=300)
    print_markdown_table(f"Scaled Stress Catalog N = {len(books_5k):,} Books (Query: `{query}`)", rows_5k)


if __name__ == "__main__":
    main()
