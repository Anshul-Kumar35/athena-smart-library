"""SQLite Database Layer for the Smart Library Management System."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DB_DIR = BASE_DIR / "database"
DB_PATH = DB_DIR / "library.db"
SEED_JSON_PATH = DB_DIR / "books_seed.json"


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Create a configured SQLite connection with row factory and foreign keys enabled."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    """Initialize relational tables and indexes for books, keywords, and circulation."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                isbn TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                author TEXT NOT NULL,
                category TEXT NOT NULL,
                keywords_json TEXT NOT NULL DEFAULT '[]',
                publish_year INTEGER,
                pages INTEGER,
                rating REAL DEFAULT 4.0,
                ratings_count INTEGER DEFAULT 0,
                publisher TEXT DEFAULT 'Unknown Publisher',
                description TEXT DEFAULT '',
                cover_url TEXT DEFAULT '',
                shelf_location TEXT DEFAULT 'GEN-A1',
                total_copies INTEGER NOT NULL DEFAULT 3,
                available_copies INTEGER NOT NULL DEFAULT 3,
                openlibrary_key TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS book_keywords (
                book_id INTEGER NOT NULL,
                keyword TEXT NOT NULL,
                PRIMARY KEY (book_id, keyword),
                FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS borrow_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                borrower_name TEXT NOT NULL,
                borrower_id TEXT NOT NULL,
                borrowed_at TEXT NOT NULL,
                due_date TEXT NOT NULL,
                returned_at TEXT,
                status TEXT NOT NULL CHECK (status IN ('borrowed', 'returned')),
                FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_books_category ON books(category);
            CREATE INDEX IF NOT EXISTS idx_books_title ON books(title);
            CREATE INDEX IF NOT EXISTS idx_book_keywords_kw ON book_keywords(keyword);
            CREATE INDEX IF NOT EXISTS idx_borrow_status ON borrow_records(status);
            """
        )


def _row_to_book_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite Row from the books table into a structured dictionary."""
    data = dict(row)
    raw_kw = data.pop("keywords_json", "[]")
    try:
        keywords = json.loads(raw_kw) if isinstance(raw_kw, str) else list(raw_kw)
    except json.JSONDecodeError:
        keywords = [k.strip() for k in raw_kw.split(",") if k.strip()]
    data["keywords"] = keywords
    return data


def normalize_keywords(keywords: list[str] | str) -> list[str]:
    """Clean, deduplicate, and lowercase keyword tags while preserving readability."""
    if isinstance(keywords, str):
        raw_list = [k.strip() for k in keywords.split(",")]
    else:
        raw_list = [str(k).strip() for k in keywords]

    seen: set[str] = set()
    cleaned: list[str] = []
    for kw in raw_list:
        norm = kw.lower().strip()
        if norm and len(norm) <= 45 and norm not in seen:
            seen.add(norm)
            cleaned.append(norm)
    return cleaned


def get_all_books(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    """Fetch all books from the SQLite database."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM books ORDER BY id ASC").fetchall()
        return [_row_to_book_dict(r) for r in rows]


def get_book_by_id(book_id: int, db_path: Path = DB_PATH) -> Optional[dict[str, Any]]:
    """Fetch a single book by its primary key ID."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        return _row_to_book_dict(row) if row else None


def create_book(book_data: dict[str, Any], db_path: Path = DB_PATH) -> dict[str, Any]:
    """Insert a new book and sync its normalized keywords table."""
    keywords = normalize_keywords(book_data.get("keywords", []))
    total_copies = max(1, int(book_data.get("total_copies", 3)))
    available_copies = min(
        total_copies, max(0, int(book_data.get("available_copies", total_copies)))
    )
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO books (
                isbn, title, author, category, keywords_json,
                publish_year, pages, rating, ratings_count,
                publisher, description, cover_url, shelf_location,
                total_copies, available_copies, openlibrary_key, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(book_data["isbn"]).strip(),
                str(book_data["title"]).strip(),
                str(book_data["author"]).strip(),
                str(book_data["category"]).strip(),
                json.dumps(keywords),
                int(book_data.get("publish_year") or 2020),
                int(book_data.get("pages") or 320),
                round(float(book_data.get("rating") or 4.1), 2),
                int(book_data.get("ratings_count") or 25),
                str(book_data.get("publisher") or "Academic Press").strip(),
                str(book_data.get("description") or "").strip(),
                str(book_data.get("cover_url") or "").strip(),
                str(book_data.get("shelf_location") or "GEN-A1").strip(),
                total_copies,
                available_copies,
                str(book_data.get("openlibrary_key") or "").strip(),
                now_iso,
            ),
        )
        book_id = cursor.lastrowid
        conn.executemany(
            "INSERT OR IGNORE INTO book_keywords (book_id, keyword) VALUES (?, ?)",
            [(book_id, kw) for kw in keywords],
        )
        row = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        return _row_to_book_dict(row)


def update_book(
    book_id: int, updates: dict[str, Any], db_path: Path = DB_PATH
) -> Optional[dict[str, Any]]:
    """Update an existing book and refresh its relational keyword mappings."""
    existing = get_book_by_id(book_id, db_path)
    if not existing:
        return None

    merged = {**existing, **updates}
    keywords = normalize_keywords(merged.get("keywords", existing["keywords"]))
    total_copies = max(1, int(merged.get("total_copies", existing["total_copies"])))
    available_copies = min(
        total_copies, max(0, int(merged.get("available_copies", existing["available_copies"])))
    )

    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE books
            SET isbn = ?, title = ?, author = ?, category = ?, keywords_json = ?,
                publish_year = ?, pages = ?, rating = ?, publisher = ?,
                description = ?, cover_url = ?, shelf_location = ?,
                total_copies = ?, available_copies = ?
            WHERE id = ?
            """,
            (
                str(merged["isbn"]).strip(),
                str(merged["title"]).strip(),
                str(merged["author"]).strip(),
                str(merged["category"]).strip(),
                json.dumps(keywords),
                int(merged.get("publish_year") or 2020),
                int(merged.get("pages") or 300),
                round(float(merged.get("rating") or 4.0), 2),
                str(merged.get("publisher") or "Unknown Publisher").strip(),
                str(merged.get("description") or "").strip(),
                str(merged.get("cover_url") or "").strip(),
                str(merged.get("shelf_location") or "GEN-A1").strip(),
                total_copies,
                available_copies,
                book_id,
            ),
        )
        conn.execute("DELETE FROM book_keywords WHERE book_id = ?", (book_id,))
        conn.executemany(
            "INSERT OR IGNORE INTO book_keywords (book_id, keyword) VALUES (?, ?)",
            [(book_id, kw) for kw in keywords],
        )
        row = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        return _row_to_book_dict(row)


def delete_book(book_id: int, db_path: Path = DB_PATH) -> bool:
    """Delete a book by ID (cascades to keywords and borrow records)."""
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
        return cur.rowcount > 0


def borrow_book(
    book_id: int,
    borrower_name: str,
    borrower_id: str,
    days: int = 14,
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    """Issue a book copy to a library member and record the transaction."""
    with get_connection(db_path) as conn:
        book_row = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        if not book_row:
            raise ValueError("Book not found.")
        if book_row["available_copies"] <= 0:
            raise ValueError("No available copies left for this book right now.")

        now = datetime.now()
        due = now + timedelta(days=max(1, days))
        borrowed_at = now.strftime("%Y-%m-%d %H:%M:%S")
        due_date = due.strftime("%Y-%m-%d")

        conn.execute(
            "UPDATE books SET available_copies = available_copies - 1 WHERE id = ?",
            (book_id,),
        )
        cur = conn.execute(
            """
            INSERT INTO borrow_records (
                book_id, borrower_name, borrower_id, borrowed_at, due_date, status
            ) VALUES (?, ?, ?, ?, ?, 'borrowed')
            """,
            (book_id, borrower_name.strip(), borrower_id.strip(), borrowed_at, due_date),
        )
        rec_id = cur.lastrowid
        record = conn.execute(
            """
            SELECT br.*, b.title AS book_title, b.author AS book_author, b.isbn AS book_isbn, b.cover_url
            FROM borrow_records br
            JOIN books b ON b.id = br.book_id
            WHERE br.id = ?
            """,
            (rec_id,),
        ).fetchone()
        return dict(record)


def return_book(record_id: int, db_path: Path = DB_PATH) -> dict[str, Any]:
    """Mark an active borrow record as returned and increment available_copies."""
    with get_connection(db_path) as conn:
        rec = conn.execute(
            "SELECT * FROM borrow_records WHERE id = ?", (record_id,)
        ).fetchone()
        if not rec:
            raise ValueError("Borrow record not found.")
        if rec["status"] == "returned":
            raise ValueError("This book copy has already been returned.")

        returned_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "UPDATE borrow_records SET status = 'returned', returned_at = ? WHERE id = ?",
            (returned_at, record_id),
        )
        conn.execute(
            """
            UPDATE books
            SET available_copies = MIN(total_copies, available_copies + 1)
            WHERE id = ?
            """,
            (rec["book_id"],),
        )
        updated = conn.execute(
            """
            SELECT br.*, b.title AS book_title, b.author AS book_author, b.isbn AS book_isbn, b.cover_url
            FROM borrow_records br
            JOIN books b ON b.id = br.book_id
            WHERE br.id = ?
            """,
            (record_id,),
        ).fetchone()
        return dict(updated)


def get_borrow_records(
    status: Optional[str] = None, limit: int = 100, db_path: Path = DB_PATH
) -> list[dict[str, Any]]:
    """List circulation history joined with book details."""
    with get_connection(db_path) as conn:
        if status in ("borrowed", "returned"):
            rows = conn.execute(
                """
                SELECT br.*, b.title AS book_title, b.author AS book_author,
                       b.isbn AS book_isbn, b.cover_url, b.category
                FROM borrow_records br
                JOIN books b ON b.id = br.book_id
                WHERE br.status = ?
                ORDER BY br.id DESC
                LIMIT ?
                """,
                (status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT br.*, b.title AS book_title, b.author AS book_author,
                       b.isbn AS book_isbn, b.cover_url, b.category
                FROM borrow_records br
                JOIN books b ON b.id = br.book_id
                ORDER BY br.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


def get_library_stats(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Compute aggregate library statistics across books, copies, categories, and loans."""
    with get_connection(db_path) as conn:
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS total_titles,
                COALESCE(SUM(total_copies), 0) AS total_copies,
                COALESCE(SUM(available_copies), 0) AS available_copies,
                ROUND(AVG(rating), 2) AS avg_rating
            FROM books
            """
        ).fetchone()

        active_loans = conn.execute(
            "SELECT COUNT(*) AS cnt FROM borrow_records WHERE status = 'borrowed'"
        ).fetchone()["cnt"]

        returned_loans = conn.execute(
            "SELECT COUNT(*) AS cnt FROM borrow_records WHERE status = 'returned'"
        ).fetchone()["cnt"]

        categories = conn.execute(
            """
            SELECT category, COUNT(*) AS count
            FROM books
            GROUP BY category
            ORDER BY count DESC, category ASC
            """
        ).fetchall()

        top_keywords = conn.execute(
            """
            SELECT keyword, COUNT(*) AS count
            FROM book_keywords
            GROUP BY keyword
            ORDER BY count DESC, keyword ASC
            LIMIT 40
            """
        ).fetchall()

        return {
            "total_titles": totals["total_titles"],
            "total_copies": totals["total_copies"],
            "available_copies": totals["available_copies"],
            "checked_out_copies": totals["total_copies"] - totals["available_copies"],
            "avg_rating": totals["avg_rating"] or 0.0,
            "active_loans": active_loans,
            "returned_loans": returned_loans,
            "categories": [dict(c) for c in categories],
            "top_keywords": [dict(k) for k in top_keywords],
        }
