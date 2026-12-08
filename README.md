<div align="center">
  <img src="frontend/assets/athena-logo.svg" alt="Athena Crest Logo" width="84" height="84" />
  <h1>Athena — Smart Library Management &amp; Book Discovery</h1>
  <p>
    <strong>An archival library management, apples-to-apples search benchmark, and content-based book recommendation platform built with FastAPI, SQLite, and from-scratch Data Structures &amp; Algorithms.</strong>
  </p>
</div>

---

## Interface Preview

![Athena Archival Homepage — Editorial Hero, 3D Fanned Volume Deck & Interactive Shelves](docs/screenshots/01-home-light.png)

<details>
<summary><strong>More Screenshots (Search Latency Chronograph &amp; Nocturnal Dark Mode Recommendations)</strong></summary>
<br />

### Live Query Chronograph &amp; Multi-Algorithm Speed Comparison
![Live Search Execution Time Comparison](docs/screenshots/02-search-benchmark.png)

### Dark Mode &amp; Reactive Recommendation Studio
![Dark Mode Personalized Recommendations](docs/screenshots/03-dark-recommendations.png)

</details>

---

## Key Features

- **306+ Real Books &amp; Academic Publications**: Seeded from the Open Library Web API and academic archives across 11 wings:
  - **Robotics &amp; Autonomous Systems** (*Craig*, *Thrun Probabilistic Robotics*, *Lynch Modern Robotics*, *Corke*, *LaValle*, *ROS*)
  - **Artificial Intelligence &amp; ML** (*Russell &amp; Norvig*, *Goodfellow Deep Learning*, *Sutton &amp; Barto*, *Bishop*, *Szeliski*)
  - **Engineering &amp; Core Textbooks** (*CLRS Algorithms*, *Oppenheim Signals &amp; Systems*, *Ogata Control Engineering*, *Sedra &amp; Smith*, *Morris Mano*)
  - **Research Papers** — Landmark peer-reviewed publications across AI, Robotics, SLAM, Networking, and Distributed Systems
  - **Popular Book Series**, **Story Books**, **Fictional Books**, **Horror Books**, **Mystery &amp; Thriller**, **Science &amp; Physics**, and **Psychology &amp; Philosophy**
- **Bespoke Archival Editorial UI &amp; Dynamic UX**:
  - Interactive **3D Fanned Curator Volume Deck** in the hero, tactile hardcover spine lighting &amp; cursor-tracked 3D card tilt, spring-physics gliding navigation tabs, inline shelf pagination (`‹` `›`) alongside **See More**, `/` instant search shortcut, and a **Surprise Me** serendipity volume picker.
  - **3-Tier Rating Badges** (**Green** `> 3.7`, **Brown** `2.1 – 3.7`, **Red** `< 2.1`, plus explicit `Unrated` handling) and persistent **Light / Nocturnal Dark Mode**.
- **Field-Scoped Live Search &amp; Precision Latency Chronograph**:
  - Switch between **AVL Tree (BST)**, **Binary Search**, **Jump Search (`√n`)**, **Doubly Linked List**, **Linear Scan**, and **Python Built-in (`bisect`)** across `All Fields`, `Title Only`, `Author`, `Keywords`, or `ISBN / DOI`.
  - Side-by-side **Benchmark** drawer runs GC-suspended median sweeps over precomputed keys on an identical predicate so every engine solves the exact same query.
- **Token-Indexed Recommendation Studio**:
  - Ranks related volumes via **Category Affinity**, **Whole-Token Inverted Posting Lists**, **IDF-Weighted Jaccard Similarity**, and **Floyd's `O(C)` bottom-up Binary Max-Heap** (ranking on unclamped raw relevance scores with graceful top-rated fallback when filters match zero items).
- **Student Circulation Desk &amp; Live Web Import**:
  - **Live Book Autocomplete &amp; Auto-Fill** when issuing loans, **`1BI` Student USN** validation (`1BI25RI007`, `1BI24CS100`) with department quick-chips (`RI`, `CS`, `IS`, `AI`, `EC`, `EI`, `ET`), and one-click live bibliographic import from Open Library.

---

## Core Data Structures &amp; Algorithms

All indexing and ranking structures are implemented from scratch with `RLock` thread safety in [`backend/dsa_structures.py`](backend/dsa_structures.py) and [`backend/recommender.py`](backend/recommender.py):

| Component | Implementation &amp; Mutation Costs | Query Complexity | Space |
| :--- | :--- | :--- | :--- |
| **Self-Balancing AVL Tree (`BookBST`)** | Keyed by `(normalized_title, book_id)` for duplicate-title safety. Bulk-built via median partitioning in `O(n log n)` and rebalanced via **LL, RR, LR, RL rotations** (`\|BF\| <= 1`) on `insert` / `delete` in `O(log n)`. | `O(log n + k)` title prefix; `O(n)` non-prefix / non-title fallback | `O(n)` |
| **Synchronized Engine (`LibraryDSAEngine`)** | Upserts &amp; deletes via authoritative `by_id` lookup under `threading.RLock`: **AVL: `O(log n)`**; **DLL: `O(1)` append / `O(n)` update-delete**; **Sorted Array: `O(log n)` bisect + `O(n)` `memmove`**. | Dispatches to active structure (`O(1)` bounded UI snapshots) | `O(n)` |
| **Doubly Linked List (`BookLinkedList`)** | Bidirectional `DLLNode` chain (`prev` ⇄ `next`) with cached normalized metadata and early-exit exact ISBN/DOI termination. | `O(n)` pointer-chasing scan | `O(n)` |
| **Binary Search** | Iterative lower-bound search over precomputed `sorted_title_keys` followed by contiguous prefix scan. | `O(log n + k)` title prefix | `O(1)` aux |
| **Jump Search** | Block-stride `⌊√n⌋` jump phase over precomputed keys followed by bounded linear scan inside the candidate block. | `O(√n + k)` title prefix | `O(1)` aux |
| **Linear Search** | Multi-attribute relevance-weighted scan over precomputed `BookNormMeta` (supports hyphen-agnostic ISBNs and preserved DOIs). | `O(n)` | `O(1)` aux |
| **Binary Max-Heap (`MaxHeap`)** | Array-backed binary heap keyed on unclamped `(raw_score, -book_id)`. Uses **Floyd's bottom-up `heapify` in `O(C)`** followed by `K` `pop_max` extractions (`O(K log C)`), avoiding `O(C log C)` one-by-one insertion. | **`O(C + K log C)`** | `O(C)` |
| **Inverted Token &amp; Phrase Indexes** | Hash-map posting lists (`category_index`, `keyword_index`, `keyword_token_index`, `title_token_index`, `desc_token_index`) with whole-token matching (`>= 5`-char stem threshold prevents short substring noise such as `"ai"` matching `"rail"`). | `O(1)` per token posting lookup + intersection | `O(V + P)` |

> **Practical Note on Title-Ordered BST Pruning:** Because `BookBST` (like `Binary Search` and `Jump Search`) is ordered lexicographically by `normalized_title`, subtree range pruning achieves `O(log n + k)` **only on title-prefix queries** (e.g., `"Probabilistic..."`). Queries scoped to `author`, `isbn`, or mid-title words cannot prune subtrees on a title key and fall back to an `O(n)` scan — which is why whole-word topic, title, and description discovery in the Recommendation Engine routes through hash-based **Inverted Token Indexes** instead.

---

## Apples-to-Apples Search Benchmarks (Custom DSA vs. Python Built-ins)

Measured via [`scripts/benchmark_search.py`](scripts/benchmark_search.py) on Python 3.10 (Windows x64) for query `"Probabilistic Robotics"` (`field="title"`). To guarantee an apples-to-apples algorithmic comparison:
1. Every engine operates on **precomputed normalized keys** (zero regex normalization inside timed probes).
2. Visualization trace allocation is disabled (`capture_trace=False`) during timed runs.
3. Python's cyclic garbage collector is suspended (`gc.disable()`) around each sweep, reporting **Median** and **Minimum** latency (`µs`).
4. All 7 implementations evaluate the exact same title-prefix predicate and return identical match counts.

### 1. Live SQLite Catalog (`N = 306` Books, 1,000 sweeps)

| Algorithm / Implementation | Complexity | Comparisons | Median Latency | Min Latency | Speedup vs. Linear |
| :--- | :--- | ---: | ---: | ---: | ---: |
| **Python Built-in (`bisect_left` in C)** | `O(log n + k)` | 10 | **1.30 µs** | 1.20 µs | 41.2× |
| **AVL Binary Search Tree (`BookBST`)** | `O(log n + k)` | 9 | **3.10 µs** | 2.70 µs | 17.3× |
| **Binary Search (Pure Python)** | `O(log n + k)` | 10 | **3.40 µs** | 1.70 µs | 15.7× |
| **Jump Search (`O(√n)` Block Stride)** | `O(√n + k)` | 29 | **4.80 µs** | 4.30 µs | 11.1× |
| **Python Built-in (List-Comp Scan in C)** | `O(n)` | 306 | **15.00 µs** | 14.30 µs | 3.6× |
| **Linear Search (Sequential Array Scan)** | `O(n)` | 306 | **53.50 µs** | 49.10 µs | 1.0× |
| **Doubly Linked List (`BookLinkedList`)** | `O(n)` | 306 | **70.55 µs** | 64.70 µs | 0.8× |

### 2. Large Synthetic Stress Catalog (`N = 100,000` Books, 60 sweeps)

| Algorithm / Implementation | Complexity | Comparisons | Median Latency | Min Latency | Speedup vs. Linear |
| :--- | :--- | ---: | ---: | ---: | ---: |
| **Python Built-in (`bisect_left` in C)** | `O(log n + k)` | 18 | **1.50 µs** | 1.40 µs | **14,245.7×** |
| **Binary Search (Pure Python)** | `O(log n + k)` | 18 | **2.60 µs** | 2.50 µs | **8,218.7×** |
| **AVL Binary Search Tree (`BookBST`)** | `O(log n + k)` | 17 | **5.00 µs** | 4.50 µs | **4,273.7×** |
| **Jump Search (`O(√n)` Block Stride)** | `O(√n + k)` | 479 | **54.65 µs** | 53.10 µs | 391.0× |
| **Python Built-in (List-Comp Scan in C)** | `O(n)` | 100,000 | **6,923.65 µs** | 5,903.40 µs | 3.1× |
| **Linear Search (Sequential Array Scan)** | `O(n)` | 100,000 | **21,368.55 µs** | 20,365.10 µs | 1.0× |
| **Doubly Linked List (`BookLinkedList`)** | `O(n)` | 100,000 | **26,740.40 µs** | 24,392.80 µs | 0.8× |

> **Hardware &amp; Asymptotic Insights at `N = 100,000`:**
> - Once per-probe regex overhead is removed, pure-Python **Binary Search (`2.60 µs`)** is within `1.7×` of C's `bisect_left` (`1.50 µs`) and ~`2×` faster than the recursive pointer-based **AVL BST (`5.00 µs`)** on static reads thanks to contiguous array cache locality — while the AVL BST avoids the sorted array's `O(n)` `memmove` penalty on dynamic inserts and deletes.
> - Similarly, `O(n)` **Array Linear Search (`21.37 ms`)** outperforms `O(n)` **Doubly Linked List traversal (`26.74 ms`)** because sequential list slots prefetch cleanly compared to pointer chasing across heap-allocated `DLLNode` objects.

Reproduce locally anytime:
```bash
python scripts/benchmark_search.py
```

---

## Project Structure

```text
├── backend/
│   ├── app.py               # Thread-safe FastAPI REST API, incremental upserts & debug verification
│   ├── database.py          # SQLite schema, CRUD, and student circulation transactions
│   ├── dsa_structures.py    # Self-balancing AVL BST, Doubly Linked List, Binary/Jump/Linear Search, Floyd MaxHeap
│   ├── recommender.py       # Inverted Phrase/Token Indexes + IDF Jaccard + O(C) MaxHeap Recommender
│   └── seed_books.py        # Open Library API fetcher & database seeder (306+ items)
├── database/
│   ├── books_seed.json      # Portable JSON seed snapshot of 306+ real books & papers
│   └── library.db           # Pre-populated SQLite relational database
├── frontend/
│   ├── index.html           # Archival Editorial Single-Page Web Application
│   ├── assets/              # Custom Athena SVG crest logo & wing banners
│   ├── css/styles.css       # Warm vellum / nocturnal copper design system, 3D book physics & motion
│   └── js/app.js            # Interactive 3D fanned deck, live search, shelf pagers & chronograph
├── scripts/
│   └── benchmark_search.py  # Apples-to-apples CLI search benchmark (N=306, N=5,000, N=100,000)
├── tests/
│   ├── test_bst_avl.py                # AVL rotations, adversarial sorted inserts, deletes & duplicates
│   ├── test_linked_list_and_search.py # DLL pointer invariants, boundaries & empty-catalog searches
│   ├── test_heap_and_recommender.py   # MaxHeap ordering, tie-breaking & availability filtering
│   ├── test_circulation_and_api.py    # Double-issue/double-return edge cases & FastAPI integration
│   └── test_review_regressions.py     # Upsert/delete sync, RLock concurrency, field scoping, ISBN/DOI & ranking
├── docs/screenshots/        # High-resolution UI screenshots
├── launch_server.py         # Smart launcher (waits for backend readiness + optional Cloudflare Tunnel)
├── run.bat                  # One-click Windows local launcher (opens http://127.0.0.1:8000)
└── start_live_link.bat      # One-click Windows public HTTPS link launcher (trycloudflare.com)
```

---

## Getting Started

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the Application

- **One-Click Local Launch (Windows)**: Double-click **`run.bat`** (or run `python launch_server.py`). Waits until `/api/stats` responds `200 OK` before opening http://127.0.0.1:8000.
- **One-Click Shareable Public HTTPS Link (Windows)**: Double-click **`start_live_link.bat`** (or run `python launch_server.py --public`) to start both the backend and a public `trycloudflare.com` tunnel.
- **Manual Terminal Command (Windows / macOS / Linux)**:
  ```bash
  python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
  ```

---

## Running Automated Tests (20 Unit &amp; Regression Tests)

```bash
python -m unittest discover -s tests -v
```

---

## License

Distributed under the [MIT License](LICENSE).
