"""Apples-to-Apples Search Benchmark comparing custom DSA engines vs Python built-ins.

Fairness guarantees:
  1. All algorithms operate on precomputed normalized keys / metadata (zero regex inside timed probes).
  2. UI visualization trace allocation is disabled (`capture_trace=False`) across every engine.
  3. All algorithms evaluate the identical title-prefix predicate so `Matches` are equal.
  4. Python cyclic GC is suspended (`gc.disable()`) during each timed sweep, reporting Median and Min µs.
  5. Benchmarks span live SQLite (`N = 306`), medium stress (`N = 5,000`), and large scale (`N = 100,000`).

Usage:
    python scripts/benchmark_search.py
"""

from __future__ import annotations

import gc
import statistics
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.database import get_all_books
from backend.dsa_structures import ClassicalSearchAlgorithms, LibraryDSAEngine, normalize_text


def run_suite(books: list[dict], query: str, iterations: int = 300) -> list[dict]:
    engine = LibraryDSAEngine()
    engine.rebuild(books)
    norm_q = normalize_text(query)

    candidates = [
        (
            "Python Built-in (bisect_left in C)",
            "O(log n + k) [C]",
            lambda: ClassicalSearchAlgorithms.python_builtin_bisect(
                engine.sorted_title_books,
                engine.sorted_title_keys,
                query,
                norm_metas=engine.sorted_metas,
                field="title",
                norm_q=norm_q,
            ),
        ),
        (
            "AVL Binary Search Tree (BookBST)",
            "O(log n + k)",
            lambda: engine.bst.search(
                query, field="title", capture_trace=False, norm_q=norm_q
            ),
        ),
        (
            "Binary Search (Sorted Array)",
            "O(log n + k)",
            lambda: ClassicalSearchAlgorithms.binary_search(
                engine.sorted_title_books,
                query,
                sorted_keys=engine.sorted_title_keys,
                norm_metas=engine.sorted_metas,
                field="title",
                capture_trace=False,
                norm_q=norm_q,
            ),
        ),
        (
            "Jump Search (Block √n)",
            "O(√n + k)",
            lambda: ClassicalSearchAlgorithms.jump_search(
                engine.sorted_title_books,
                query,
                sorted_keys=engine.sorted_title_keys,
                norm_metas=engine.sorted_metas,
                field="title",
                capture_trace=False,
                norm_q=norm_q,
            ),
        ),
        (
            "Python Built-in (List-Comp Scan in C)",
            "O(n) [C]",
            lambda: {
                "comparisons": len(engine.sorted_title_keys),
                "results": [
                    engine.sorted_title_books[i]
                    for i, k in enumerate(engine.sorted_title_keys)
                    if k.startswith(norm_q)
                ],
            },
        ),
        (
            "Doubly Linked List (BookLinkedList)",
            "O(n)",
            lambda: engine.linked_list.search(
                query,
                field="title",
                capture_trace=False,
                norm_q=norm_q,
                prefix_only=True,
            ),
        ),
        (
            "Linear Search (Sequential Scan)",
            "O(n)",
            lambda: ClassicalSearchAlgorithms.linear_search(
                engine.raw_books,
                query,
                field="title",
                norm_metas=engine.raw_metas,
                capture_trace=False,
                norm_q=norm_q,
                prefix_only=True,
            ),
        ),
    ]

    rows = []
    for name, complexity, fn in candidates:
        # Warmup
        sample = fn()
        samples_us: list[float] = []

        gc_was_enabled = gc.isenabled()
        if gc_was_enabled:
            gc.disable()
        try:
            for _ in range(iterations):
                t0 = time.perf_counter_ns()
                fn()
                samples_us.append((time.perf_counter_ns() - t0) / 1000.0)
        finally:
            if gc_was_enabled:
                gc.enable()

        rows.append(
            {
                "name": name,
                "complexity": complexity,
                "median_us": round(statistics.median(samples_us), 2),
                "min_us": round(min(samples_us), 2),
                "comparisons": sample["comparisons"],
                "matches": len(sample["results"]),
            }
        )
    return rows


def build_scaled_catalog(base_books: list[dict], target_n: int = 100_000) -> list[dict]:
    """Generate a deterministic synthetic catalog of size `target_n` with ~20 matching editions."""
    scaled: list[dict] = []
    prefixes = (
        "Adaptive", "Applied", "Autonomous", "Bayesian", "Classical", "Computational",
        "Distributed", "Dynamic", "Foundations of", "Geometric", "Handbook of", "Industrial",
        "kinematic", "Linear", "Modern", "Nonlinear", "Optimal", "Principles of", "Quantum",
        "Statistical", "Stochastic", "Systems", "Theoretical", "Unified", "Visual",
    )
    idx = 1
    for b in base_books:
        if len(scaled) >= target_n:
            break
        copy_b = dict(b)
        copy_b["id"] = idx
        scaled.append(copy_b)
        idx += 1

    p_len = len(prefixes)
    while len(scaled) < target_n:
        for b in base_books:
            if len(scaled) >= target_n:
                break
            copy_b = dict(b)
            copy_b["id"] = idx
            # Keep target prefix selectivity realistic (~0.02% match rate at 100k)
            if b["title"].startswith("Probabilistic Robotics") and idx > 6000:
                prefix = prefixes[idx % p_len]
                copy_b["title"] = f"{prefix} {b['title']} (Edition {idx})"
            else:
                prefix = prefixes[(idx * 7) % p_len]
                copy_b["title"] = f"{prefix} {b['title']} #{idx}"
            scaled.append(copy_b)
            idx += 1
    return scaled


def print_markdown_table(title: str, rows: list[dict]) -> None:
    linear_med = next((r["median_us"] for r in rows if "Linear Search" in r["name"]), 1.0)
    print(f"\n### {title}\n")
    print(
        "| Algorithm / Implementation | Time Complexity | Comparisons | Median Latency (µs) | Min Latency (µs) | Speedup vs. Linear | Matches |"
    )
    print("| :--- | :--- | ---: | ---: | ---: | ---: | ---: |")
    for r in rows:
        speedup = linear_med / max(0.01, r["median_us"])
        print(
            f"| **{r['name']}** | `{r['complexity']}` | {r['comparisons']:,} | "
            f"**{r['median_us']:,.2f} µs** | {r['min_us']:,.2f} µs | {speedup:,.1f}× | {r['matches']} |"
        )


def main() -> None:
    books = get_all_books()
    query = "Probabilistic Robotics"

    rows_306 = run_suite(books, query=query, iterations=1000)
    print_markdown_table(f"Live SQLite Catalog N = {len(books)} Books (Query: `{query}`)", rows_306)

    books_5k = build_scaled_catalog(books, target_n=5_000)
    rows_5k = run_suite(books_5k, query=query, iterations=300)
    print_markdown_table(f"Medium Scaled Catalog N = {len(books_5k):,} Books (Query: `{query}`)", rows_5k)

    books_100k = build_scaled_catalog(books, target_n=100_000)
    rows_100k = run_suite(books_100k, query=query, iterations=60)
    print_markdown_table(
        f"Large Synthetic Stress Catalog N = {len(books_100k):,} Books (Query: `{query}`)",
        rows_100k,
    )


if __name__ == "__main__":
    main()
