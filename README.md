<div align="center">
  <img src="frontend/assets/athena-logo.svg" alt="Athena Crest Logo" width="88" height="88" />
  <h1>Athena — Smart Library Management &amp; Book Discovery</h1>
  <p>
    <strong>A full-stack library management, multi-algorithm search benchmark, and book recommendation platform built with FastAPI, SQLite, and from-scratch Data Structures &amp; Algorithms.</strong>
  </p>
</div>

---

## Interface Preview

![Athena Homepage — Visual Spotlights, Floating Covers & Shelves](docs/screenshots/01-home-light.png)

<details>
<summary><strong>More Screenshots (Live Search Speed Benchmark &amp; Dark Mode Recommendations)</strong></summary>
<br />

### Live Query Execution Time &amp; Multi-Algorithm Speed Comparison
![Live Search Execution Time Comparison](docs/screenshots/02-search-benchmark.png)

### Dark Mode &amp; Personalized Recommendation Studio
![Dark Mode Personalized Recommendations](docs/screenshots/03-dark-recommendations.png)

</details>

---

## Key Features

- **306+ Real Books &amp; Academic Publications**: Pre-seeded from the Open Library Web API and academic archives across 11 collections:
  - **Robotics &amp; Autonomous Systems** (*Craig*, *Thrun Probabilistic Robotics*, *Lynch Modern Robotics*, *Corke*, *LaValle*, *ROS*)
  - **Artificial Intelligence &amp; ML** (*Russell &amp; Norvig*, *Goodfellow Deep Learning*, *Sutton &amp; Barto*, *Bishop*, *Szeliski*)
  - **Engineering &amp; Core Textbooks** (*CLRS Algorithms*, *Oppenheim Signals &amp; Systems*, *Ogata Control Engineering*, *Sedra &amp; Smith*, *Morris Mano*)
  - **Research Papers** — Landmark peer-reviewed papers across AI, Robotics, SLAM, Networking, and Distributed Systems
  - **Popular Book Series**, **Story Books**, **Fictional Books**, **Horror Books**, **Mystery &amp; Thriller**, **Science &amp; Physics**, and **Psychology &amp; Philosophy**
- **Live Search Timing &amp; Side-by-Side Algorithm Comparison**:
  - Switch between **AVL Tree Search (BST)**, **Binary Search**, **Jump Search**, **Doubly Linked List**, **Linear Scan**, and **Python Built-in** directly in the search bar.
  - Displays exact query completion time (`µs`) and comparison counts on every search, plus an interactive **⏱ Compare Times** drawer benchmarking all 6 engines side-by-side.
- **Smart Recommendation Engine**:
  - Ranks related reads by **Specializations/Genres &amp; Keywords** or **Similar to a Selected Title** using an **Inverted Category/Keyword Index**, **IDF-Weighted Jaccard Similarity**, and a custom **Binary Max-Heap**.
- **Student Circulation Desk &amp; Live Web Import**:
  - **Live Book Autocomplete &amp; Auto-Fill**: Start typing a title when issuing a loan to get instant book suggestions and auto-populate Author, Category, ISBN/DOI, and Shelf availability.
  - **`1BI` Student USN Support**: Pre-filled `1BI` standard prefix with quick department chips (`RI`, `CS`, `IS`, `AI`, `EC`, `EI`, `ET`) supporting USNs such as `1BI25RI007` and `1BI24CS100`.
  - **3-Tier Dynamic Rating Badges**: **Green** (`> 3.7`), **Brown** (`2.1 – 3.7`), and **Red** (`< 2.1`), plus persistent **Dark / Light Mode**.

---

## Core Data Structures &amp; Algorithms

All indexing and ranking data structures are implemented from scratch in [`backend/dsa_structures.py`](backend/dsa_structures.py) and [`backend/recommender.py`](backend/recommender.py):

| Component | Implementation Details | Time Complexity | Space |
| :--- | :--- | :--- | :--- |
| **Self-Balancing AVL Tree (`BookBST`)** | Keyed by `(normalized_title, book_id)` to support duplicate titles cleanly. Bulk-initialized via median partitioning in `O(n log n)` and dynamically rebalanced via **LL, RR, LR, and RL AVL rotations** on `insert` and `delete` (`\|BF\| <= 1` at every node). | `O(log n + k)` search; `O(log n)` insert/delete | `O(n)` |
| **Doubly Linked List (`BookLinkedList`)** | Bidirectional `DLLNode` chain (`prev` ⇄ `next`) with `O(1)` head/tail insertion, pointer-relinking deletion, and early-exit exact ISBN lookup. | `O(1)` ends; `O(n)` scan | `O(n)` |
| **Binary Search** | Iterative lower-bound search on sorted title array followed by contiguous prefix collection. | `O(log n + k)` | `O(1)` aux |
| **Jump Search** | Block-stride `√n` jump phase followed by bounded linear scan within the target block. | `O(√n + k)` | `O(1)` aux |
| **Linear Search** | Multi-attribute relevance-weighted sequential scan across title, author, ISBN/DOI, category, and keywords. | `O(n)` | `O(1)` aux |
| **Binary Max-Heap (`MaxHeap`)** | Array-backed binary heap (`_sift_up` / `_sift_down`) with deterministic `(score, -book_id)` tie-breaking for Top-K recommendation extraction. | `O(C + K log C)` | `O(C)` |

---

## Empirical Search Benchmarks (Custom DSA vs. Python Built-ins)

Measured via [`scripts/benchmark_search.py`](scripts/benchmark_search.py) on Python 3.10 (Windows x64) for query `"Probabilistic Robotics"` across both the live **306-book SQLite catalog** (800 iterations) and a **5,000-book scaled stress catalog** (300 iterations):

### Live Catalog (`N = 306` Books)

| Algorithm / Implementation | Complexity | Comparisons | Median Latency | Mean Latency |
| :--- | :--- | ---: | ---: | ---: |
| **Python Built-in (`bisect_left` in C)** | `O(log n + k)` | 10 | **2.20 µs** | 2.46 µs |
| **AVL Binary Search Tree (`BookBST`)** | `O(log n + k)` | 9 | **5.90 µs** | 7.23 µs |
| **Binary Search (Pure Python)** | `O(log n + k)` | 10 | **14.70 µs** | 15.16 µs |
| **Jump Search (`O(√n)` Block Stride)** | `O(√n + k)` | 29 | **44.90 µs** | 47.15 µs |
| **Python Built-in (List-Comp Scan in C)** | `O(n)` | 306 | **342.40 µs** | 359.48 µs |
| **Doubly Linked List (`BookLinkedList`)** | `O(n)` | 306 | **1,331.20 µs** | 1,403.97 µs |
| **Linear Search (Multi-Field Scan)** | `O(n)` | 306 | **1,333.50 µs** | 1,395.78 µs |

### Scaled Stress Catalog (`N = 5,000` Books)

| Algorithm / Implementation | Complexity | Comparisons | Median Latency | Speedup vs. Linear |
| :--- | :--- | ---: | ---: | ---: |
| **Python Built-in (`bisect_left` in C)** | `O(log n + k)` | 30 | **7.50 µs** | ~3,374× |
| **AVL Binary Search Tree (`BookBST`)** | `O(log n + k)` | 30 | **14.85 µs** | **~1,704×** |
| **Binary Search (Pure Python)** | `O(log n + k)` | 31 | **46.00 µs** | ~550× |
| **Jump Search (`O(√n)` Block Stride)** | `O(√n + k)` | 74 | **124.80 µs** | ~203× |
| **Python Built-in (List-Comp Scan in C)** | `O(n)` | 5,000 | **14,243.25 µs** | ~1.8× |
| **Doubly Linked List (`BookLinkedList`)** | `O(n)` | 5,000 | **24,257.80 µs** | ~1.04× |
| **Linear Search (Multi-Field Scan)** | `O(n)` | 5,000 | **25,308.55 µs** | 1.0× |

> Even implemented in pure Python, the `O(log n)` **AVL Binary Search Tree** (`14.85 µs`) outperforms Python's C-accelerated `O(n)` list comprehension (`14,243.25 µs`) by **~959×** at `N = 5,000`.

Reproduce locally anytime:
```bash
python scripts/benchmark_search.py
```

---

## Project Structure

```text
├── backend/
│   ├── app.py               # FastAPI REST API + static file server
│   ├── database.py          # SQLite schema, CRUD, and student circulation queries
│   ├── dsa_structures.py    # Self-balancing AVL BST, Doubly Linked List, Binary/Jump/Linear Search, MaxHeap
│   ├── recommender.py       # Inverted Index + IDF Jaccard + MaxHeap Recommendation Engine
│   └── seed_books.py        # Open Library API fetcher & database seeder (306+ items)
├── database/
│   ├── books_seed.json      # Portable JSON seed snapshot of 306+ real books & papers
│   └── library.db           # Pre-populated SQLite relational database
├── frontend/
│   ├── index.html           # Main Single-Page Web Application
│   ├── assets/              # Custom Athena SVG crest logo & spotlight banners
│   ├── css/styles.css       # Light/Dark design system, animations & benchmark drawer styles
│   └── js/app.js            # Interactive UI logic, shelves, timing benchmark & autocomplete
├── scripts/
│   └── benchmark_search.py  # Reproducible CLI search benchmark (N=306 & N=5,000)
├── tests/
│   ├── test_bst_avl.py                # AVL rotations, adversarial sorted inserts, deletes & duplicate titles
│   ├── test_linked_list_and_search.py # DLL pointer invariants, boundary & empty-catalog searches
│   ├── test_heap_and_recommender.py   # MaxHeap ordering, tie-breaking & recommendation filtering
│   └── test_circulation_and_api.py    # Double-issue/double-return edge cases & FastAPI integration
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

## Running Automated Tests

```bash
python -m unittest discover -s tests -v
```

---

## License

Distributed under the [MIT License](LICENSE).
