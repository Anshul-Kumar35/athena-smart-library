"""FastAPI Server for the Smart Library Management & Book Recommendation System."""

from __future__ import annotations

import re
import sqlite3
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from backend.database import (
    borrow_book,
    create_book,
    delete_book,
    get_all_books,
    get_book_by_id,
    get_borrow_records,
    get_library_stats,
    normalize_keywords,
    return_book,
    update_book,
)
from backend.dsa_structures import LibraryDSAEngine, normalize_text
from backend.recommender import BookRecommendationEngine
from backend.seed_books import ensure_seeded

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

engine_lock = threading.RLock()
dsa_engine = LibraryDSAEngine()
rec_engine = BookRecommendationEngine()


def sync_in_memory_engines() -> None:
    """Reload books from SQLite and atomically synchronize DSA and Recommender engines."""
    books = get_all_books()
    with engine_lock:
        dsa_engine.rebuild(books)
        rec_engine.rebuild(books)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_seeded(force_refresh_web=False)
    sync_in_memory_engines()
    yield


app = FastAPI(
    title="Athena Smart Library & DSA Book Recommendation API",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================================
# Pydantic Schemas
# ============================================================================


class BookCreatePayload(BaseModel):
    isbn: str = Field(..., min_length=4)
    title: str = Field(..., min_length=1)
    author: str = Field(..., min_length=1)
    category: str = Field(..., min_length=2)
    keywords: list[str] | str = Field(default_factory=list)
    publish_year: int = 2022
    pages: int = 320
    rating: float = 4.2
    publisher: str = "University Press"
    description: str = ""
    cover_url: str = ""
    shelf_location: str = "GEN-101"
    total_copies: int = 3
    available_copies: Optional[int] = None


class BookUpdatePayload(BaseModel):
    isbn: Optional[str] = None
    title: Optional[str] = None
    author: Optional[str] = None
    category: Optional[str] = None
    keywords: Optional[list[str] | str] = None
    publish_year: Optional[int] = None
    pages: Optional[int] = None
    rating: Optional[float] = None
    publisher: Optional[str] = None
    description: Optional[str] = None
    cover_url: Optional[str] = None
    shelf_location: Optional[str] = None
    total_copies: Optional[int] = None
    available_copies: Optional[int] = None


USN_REGEX = re.compile(r"^1BI\d{2}[A-Z]{2,3}\d{3}$")


class BorrowPayload(BaseModel):
    book_id: int
    borrower_name: str = Field(..., min_length=2)
    borrower_id: str = Field(..., min_length=9, max_length=12)
    days: int = Field(default=14, ge=1, le=90)

    @field_validator("borrower_id")
    @classmethod
    def validate_student_usn(cls, value: str) -> str:
        cleaned = str(value or "").strip().upper()
        if not USN_REGEX.fullmatch(cleaned):
            raise ValueError(
                "Invalid Student USN. Must match '1BI' + 2-digit year + 2-3 letter branch + 3-digit roll (e.g. 1BI25RI007 or 1BI24CS100)."
            )
        return cleaned


class DiscoverRecommendPayload(BaseModel):
    categories: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    min_rating: float = 0.0
    available_only: bool = False
    limit: int = Field(default=12, ge=1, le=36)


# ============================================================================
# System & Catalog Endpoints
# ============================================================================


@app.get("/api/stats")
def api_get_stats() -> dict[str, Any]:
    stats = get_library_stats()
    with engine_lock:
        stats["dsa_metrics"] = {
            "bst_nodes": dsa_engine.bst.size,
            "bst_height": dsa_engine.bst.height(),
            "bst_avl_balanced": dsa_engine.bst.is_avl_balanced(),
            "bst_rotations": dsa_engine.bst.rotations,
            "linked_list_nodes": dsa_engine.linked_list.size,
            "sorted_array_length": len(dsa_engine.sorted_title_books),
            "indexed_unique_keywords": len(rec_engine.keyword_index),
            "indexed_tokens": len(rec_engine.title_token_index),
            "indexed_categories": len(rec_engine.category_index),
        }
    return stats


@app.get("/api/books")
def api_list_books(
    category: Optional[str] = None,
    available_only: bool = False,
    sort_by: str = "bst_inorder",
) -> dict[str, Any]:
    with engine_lock:
        if sort_by == "bst_inorder":
            books = dsa_engine.bst.inorder_traversal(limit=10000)
        else:
            books = list(dsa_engine.raw_books)

    if category and category.lower() != "all":
        cat_norm = normalize_text(category)
        books = [b for b in books if normalize_text(b["category"]) == cat_norm]

    if available_only:
        books = [b for b in books if int(b.get("available_copies", 0)) > 0]

    if sort_by == "rating_desc":
        books = sorted(books, key=lambda b: (-float(b.get("rating") or 0.0), b["title"]))
    elif sort_by == "year_desc":
        books = sorted(books, key=lambda b: (-int(b.get("publish_year") or 0), b["title"]))
    elif sort_by == "recent":
        books = sorted(books, key=lambda b: -int(b["id"]))

    return {"count": len(books), "books": books}


@app.get("/api/books/{book_id}")
def api_get_book_detail(book_id: int) -> dict[str, Any]:
    book = get_book_by_id(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")
    ol_key = str(book.get("openlibrary_key") or "")
    pdf_available = False
    if ol_key.startswith("/static/") and ol_key.endswith(".pdf"):
        rel = ol_key.removeprefix("/static/").lstrip("/")
        pdf_available = (FRONTEND_DIR / rel).exists()
    book["pdf_available"] = pdf_available

    related = rec_engine.recommend_for_book(book_id, limit=6)
    return {
        "book": book,
        "related_recommendations": related["recommendations"],
        "recommendation_meta": {
            "engine": related["engine"],
            "elapsed_us": related["elapsed_us"],
            "candidates_evaluated": related["candidates_evaluated"],
        },
    }


@app.post("/api/books")
def api_create_book(payload: BookCreatePayload) -> dict[str, Any]:
    data = payload.model_dump()
    if data["available_copies"] is None:
        data["available_copies"] = data["total_copies"]
    try:
        created = create_book(data)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=400, detail=f"A book with ISBN '{payload.isbn}' already exists."
        ) from exc
    with engine_lock:
        dsa_engine.insert_book(created)
        rec_engine.upsert_book(created)
    return {
        "message": "Book added to SQLite & incrementally indexed across AVL BST and Inverted Indexes.",
        "book": created,
    }


@app.put("/api/books/{book_id}")
def api_update_book(book_id: int, payload: BookUpdatePayload) -> dict[str, Any]:
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    try:
        updated = update_book(book_id, updates)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=400, detail="ISBN conflict with another existing book."
        ) from exc
    if not updated:
        raise HTTPException(status_code=404, detail="Book not found.")
    with engine_lock:
        dsa_engine.update_book(updated)
        rec_engine.upsert_book(updated)
    return {
        "message": "Book updated and all in-memory DSA structures upserted cleanly.",
        "book": updated,
    }


@app.delete("/api/books/{book_id}")
def api_delete_book(book_id: int) -> dict[str, Any]:
    existing = get_book_by_id(book_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Book not found.")
    ok = delete_book(book_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Book not found.")
    with engine_lock:
        dsa_engine.remove_book(book_id)
        rec_engine.remove_book(book_id)
    return {"message": "Book removed from SQLite, AVL BST, Doubly Linked List, and Inverted Indexes."}


# ============================================================================
# DSA Search, Benchmark & Debug Verification Endpoints
# ============================================================================


@app.get("/api/search")
def api_search_books(
    q: str = Query(default=""),
    method: str = Query(default="bst"),
    field: str = Query(default="all"),
) -> dict[str, Any]:
    return dsa_engine.execute_search(query=q, method=method, field=field)


@app.get("/api/search/benchmark")
def api_benchmark_search(
    q: str = Query(default=""),
    field: str = Query(default="title"),
) -> dict[str, Any]:
    return dsa_engine.benchmark_all(query=q, field=field)


@app.get("/api/dsa/overview")
def api_dsa_overview(q: str = Query(default="")) -> dict[str, Any]:
    with engine_lock:
        highlight_tree: set[int] = set()
        highlight_dll: set[int] = set()
        probe_summary: Optional[dict[str, Any]] = None

        if q.strip():
            bst_probe = dsa_engine.bst.search(q.strip(), field="title", capture_trace=True)
            matched_ids = {int(b["id"]) for b in bst_probe["results"]}
            visited_ids = {
                int(step["book_id"])
                for step in bst_probe.get("trace", [])
                if "book_id" in step
            }
            highlight_tree = visited_ids | matched_ids
            highlight_dll = matched_ids
            probe_summary = {
                "query": q.strip(),
                "mode": bst_probe.get("mode", ""),
                "comparisons": bst_probe["comparisons"],
                "nodes_visited": bst_probe["nodes_visited"],
                "elapsed_us": bst_probe["elapsed_us"],
                "match_count": len(bst_probe["results"]),
                "trace": bst_probe.get("trace", [])[:12],
            }

        return {
            "bst_height": dsa_engine.bst.height(),
            "bst_size": dsa_engine.bst.size,
            "bst_rotations": dsa_engine.bst.rotations,
            "bst_avl_balanced": dsa_engine.bst.is_avl_balanced(),
            "sorted_array_length": len(dsa_engine.sorted_title_books),
            "indexed_keywords": len(rec_engine.keyword_index),
            "indexed_tokens": len(rec_engine.title_token_index),
            "bst_tree": dsa_engine.bst.get_tree_snapshot(
                max_depth=3, highlight_ids=highlight_tree
            ),
            "bst_inorder_preview": [
                {"id": b["id"], "title": b["title"], "author": b["author"], "isbn": b["isbn"]}
                for b in dsa_engine.bst.inorder_traversal(limit=16)
            ],
            "linked_list_chain": dsa_engine.linked_list.get_chain_snapshot(
                limit=10, highlight_ids=highlight_dll
            ),
            "probe_summary": probe_summary,
        }


@app.get("/api/dsa/verify")
def api_dsa_debug_verify() -> dict[str, Any]:
    """Dedicated O(n) structural invariant & AVL balance verification debug endpoint."""
    with engine_lock:
        n_by_id = len(dsa_engine.by_id)
        avl_ok = dsa_engine.bst.is_avl_balanced()
        sizes_synced = (
            dsa_engine.bst.size
            == dsa_engine.linked_list.size
            == len(dsa_engine.raw_books)
            == len(dsa_engine.sorted_title_books)
            == len(dsa_engine.sorted_title_keys)
            == len(rec_engine.books_by_id)
            == n_by_id
        )
        return {
            "avl_balanced": avl_ok,
            "sizes_synchronized": sizes_synced,
            "counts": {
                "by_id": n_by_id,
                "bst": dsa_engine.bst.size,
                "linked_list": dsa_engine.linked_list.size,
                "raw_books": len(dsa_engine.raw_books),
                "sorted_title_books": len(dsa_engine.sorted_title_books),
                "sorted_title_keys": len(dsa_engine.sorted_title_keys),
                "recommender_docs": len(rec_engine.books_by_id),
            },
            "bst_height": dsa_engine.bst.height(),
            "bst_rotations": dsa_engine.bst.rotations,
        }


# ============================================================================
# Smart Recommendation Endpoints
# ============================================================================


@app.get("/api/recommend/book/{book_id}")
def api_recommend_for_book(
    book_id: int, limit: int = Query(default=8, ge=1, le=24), available_only: bool = False
) -> dict[str, Any]:
    if book_id not in rec_engine.books_by_id:
        raise HTTPException(status_code=404, detail="Book not found.")
    return rec_engine.recommend_for_book(
        book_id=book_id, limit=limit, available_only=available_only
    )


@app.post("/api/recommend/discover")
def api_recommend_discover(payload: DiscoverRecommendPayload) -> dict[str, Any]:
    cleaned_kws = normalize_keywords(payload.keywords)
    return rec_engine.recommend_by_preferences(
        categories=payload.categories,
        keywords=cleaned_kws,
        min_rating=payload.min_rating,
        available_only=payload.available_only,
        limit=payload.limit,
    )


# ============================================================================
# Circulation (Borrow / Return) & Live Web Lookup Endpoints
# ============================================================================


@app.get("/api/circulation")
def api_get_circulation(status: Optional[str] = None) -> dict[str, Any]:
    records = get_borrow_records(status=status, limit=150)
    return {"count": len(records), "records": records}


@app.post("/api/circulation/borrow")
def api_borrow_book(payload: BorrowPayload) -> dict[str, Any]:
    try:
        record = borrow_book(
            book_id=payload.book_id,
            borrower_name=payload.borrower_name,
            borrower_id=payload.borrower_id,
            days=payload.days,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    updated_book = get_book_by_id(payload.book_id)
    if updated_book:
        with engine_lock:
            dsa_engine.update_book(updated_book)
            rec_engine.upsert_book(updated_book)
    return {"message": "Book issued successfully.", "record": record}


@app.post("/api/circulation/return/{record_id}")
def api_return_book(record_id: int) -> dict[str, Any]:
    try:
        record = return_book(record_id=record_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    updated_book = get_book_by_id(int(record["book_id"]))
    if updated_book:
        with engine_lock:
            dsa_engine.update_book(updated_book)
            rec_engine.upsert_book(updated_book)
    return {"message": "Book returned successfully.", "record": record}


@app.get("/api/openlibrary/lookup")
async def api_openlibrary_lookup(q: str = Query(..., min_length=2)) -> dict[str, Any]:
    """Search Open Library API live so librarians can import real books from the web."""
    params = {
        "q": q,
        "limit": 8,
        "fields": (
            "key,title,author_name,first_publish_year,isbn,"
            "number_of_pages_median,ratings_average,cover_i,subject,publisher"
        ),
    }
    headers = {"User-Agent": "AthenaSmartLibraryDSA/1.1"}
    try:
        async with httpx.AsyncClient(headers=headers, timeout=12.0) as client:
            resp = await client.get("https://openlibrary.org/search.json", params=params)
            resp.raise_for_status()
            docs = resp.json().get("docs", [])
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Unable to reach Open Library API: {exc}"
        ) from exc

    results: list[dict[str, Any]] = []
    for idx, doc in enumerate(docs):
        title = str(doc.get("title") or "").strip()
        authors = doc.get("author_name") or []
        if not title or not authors:
            continue
        isbns = [re.sub(r"[^0-9Xx]", "", i) for i in (doc.get("isbn") or []) if i]
        isbn = next(
            (c for c in isbns if len(c) == 13 and c.startswith(("978", "979"))),
            isbns[0] if isbns else f"978999000{idx:04d}",
        )
        cover_i = doc.get("cover_i")
        subjects = [
            s.strip().lower()
            for s in (doc.get("subject") or [])[:12]
            if 3 <= len(s.strip()) <= 30 and ":" not in s
        ][:6]
        results.append(
            {
                "title": title,
                "author": ", ".join(authors[:2]),
                "isbn": isbn,
                "publish_year": int(doc.get("first_publish_year") or 2020),
                "pages": int(doc.get("number_of_pages_median") or 320),
                "rating": round(float(doc.get("ratings_average") or 4.2), 2),
                "publisher": str((doc.get("publisher") or ["Open Library Press"])[0])[:60],
                "cover_url": (
                    f"https://covers.openlibrary.org/b/id/{cover_i}-M.jpg"
                    if cover_i
                    else ""
                ),
                "keywords": subjects or ["literature", "reference"],
            }
        )
    return {"results": results}


# ============================================================================
# Static Frontend Hosting
# ============================================================================

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/favicon.ico", include_in_schema=False)
def serve_favicon():
    logo_path = FRONTEND_DIR / "assets" / "athena-logo.svg"
    if logo_path.exists():
        return FileResponse(str(logo_path), media_type="image/svg+xml")
    raise HTTPException(status_code=404)


@app.get("/")
def serve_index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))
