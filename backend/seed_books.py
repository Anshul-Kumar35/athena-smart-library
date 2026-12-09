"""Fetch ~305 real books (including Engineering, Robotics, AI, Popular Series, Story, Fiction, Horror & Research Papers)."""

from __future__ import annotations

import asyncio
import json
import random
import re
from typing import Any

import httpx

from backend.database import (
    DB_PATH,
    SEED_JSON_PATH,
    borrow_book,
    create_book,
    get_all_books,
    get_connection,
    init_db,
    normalize_keywords,
    return_book,
)

# Iconic specific titles to guarantee must-have Engineering, Robotics, AI, Series, Story, Fiction & Horror classics
TARGETED_TITLE_LISTS: list[tuple[str, str, list[str], list[str]]] = [
    (
        "Robotics & Autonomous Systems",
        "ROB-A",
        [
            "Introduction to Robotics Mechanics and Control Craig",
            "Probabilistic Robotics Sebastian Thrun",
            "Modern Robotics Mechanics Planning and Control Kevin Lynch",
            "Robotics Vision and Control Peter Corke",
            "Robot Modeling and Control Mark Spong",
            "Planning Algorithms Steven LaValle",
            "Introduction to Autonomous Mobile Robots Siegwart",
            "Mechatronics Electronic Control Systems Bolton",
            "Springer Handbook of Robotics Siciliano",
            "Learning ROS for Robotics Programming",
            "Theory of Applied Robotics Jazar",
            "Robotics Designing the Mechanisms for Automated Machinery",
        ],
        ["robotics", "autonomous systems", "kinematics", "ros", "mechatronics", "control"],
    ),
    (
        "Artificial Intelligence & ML",
        "AIML-B",
        [
            "Artificial Intelligence A Modern Approach Stuart Russell",
            "Deep Learning Ian Goodfellow",
            "Pattern Recognition and Machine Learning Christopher Bishop",
            "Reinforcement Learning An Introduction Richard Sutton",
            "Hands-On Machine Learning Scikit-Learn Aurélien Géron",
            "Computer Vision Algorithms and Applications Richard Szeliski",
            "Speech and Language Processing Daniel Jurafsky",
            "Deep Learning with Python Francois Chollet",
            "Machine Learning Tom Mitchell",
            "The Elements of Statistical Learning Trevor Hastie",
            "Superintelligence Nick Bostrom",
            "Human Compatible Artificial Intelligence Stuart Russell",
        ],
        ["artificial intelligence", "machine learning", "deep learning", "neural networks", "computer vision"],
    ),
    (
        "Engineering & Core Textbooks",
        "ENG-C",
        [
            "Introduction to Algorithms Thomas Cormen",
            "Signals and Systems Alan Oppenheim",
            "Modern Control Engineering Katsuhiko Ogata",
            "Microelectronic Circuits Adel Sedra",
            "Digital Design Morris Mano",
            "Operating System Concepts Abraham Silberschatz",
            "Computer Networking A Top-Down Approach James Kurose",
            "Computer Organization and Design David Patterson",
            "Linear Algebra and Its Applications Gilbert Strang",
            "Advanced Engineering Mathematics Erwin Kreyszig",
            "Fundamentals of Electric Circuits Charles Alexander",
            "Engineering Mechanics Dynamics Russell Hibbeler",
            "Clean Code Robert Martin",
            "Design Patterns Elements of Reusable Object-Oriented Software",
        ],
        ["engineering", "textbook", "electronics", "control systems", "algorithms", "circuits"],
    ),
    (
        "Popular Book Series",
        "SER-D",
        [
            "Harry Potter and the Sorcerer's Stone",
            "Harry Potter and the Chamber of Secrets",
            "Harry Potter and the Prisoner of Azkaban",
            "Harry Potter and the Goblet of Fire",
            "Harry Potter and the Order of the Phoenix",
            "Harry Potter and the Half-Blood Prince",
            "The Fellowship of the Ring",
            "The Two Towers",
            "The Return of the King",
            "The Lightning Thief",
            "The Sea of Monsters Rick Riordan",
            "The Hunger Games",
            "Catching Fire",
            "Mockingjay Suzanne Collins",
            "A Game of Thrones",
            "A Clash of Kings",
            "A Storm of Swords",
            "The Lion, the Witch and the Wardrobe",
            "Dune Frank Herbert",
            "Dune Messiah Frank Herbert",
            "The Adventures of Sherlock Holmes",
            "The Hound of the Baskervilles",
            "The Last Wish Andrzej Sapkowski",
            "Mistborn The Final Empire",
            "The Way of Kings Brandon Sanderson",
            "The Maze Runner",
            "Foundation Isaac Asimov",
            "The Eye of the World Robert Jordan",
        ],
        ["book series", "bestseller", "epic adventure", "worldbuilding"],
    ),
    (
        "Story Books",
        "STR-E",
        [
            "The Little Prince",
            "The Jungle Book Rudyard Kipling",
            "Alice's Adventures in Wonderland",
            "Treasure Island Robert Louis Stevenson",
            "Charlie and the Chocolate Factory",
            "Matilda Roald Dahl",
            "The BFG Roald Dahl",
            "Aesop's Fables",
            "The Wonderful Wizard of Oz",
            "Peter Pan J. M. Barrie",
            "The Adventures of Tom Sawyer",
            "Adventures of Huckleberry Finn",
            "The Wind in the Willows",
            "Charlotte's Web",
            "The Secret Garden",
            "Around the World in Eighty Days Jules Verne",
            "Twenty Thousand Leagues Under the Sea",
            "Gulliver's Travels Jonathan Swift",
        ],
        ["story book", "storytelling", "imagination", "timeless tale"],
    ),
    (
        "Fictional Books",
        "FIC-F",
        [
            "The Alchemist Paulo Coelho",
            "The Kite Runner Khaled Hosseini",
            "Life of Pi Yann Martel",
            "To Kill a Mockingbird",
            "The Great Gatsby",
            "The Book Thief Markus Zusak",
            "A Thousand Splendid Suns",
            "Norwegian Wood Haruki Murakami",
            "Kafka on the Shore Haruki Murakami",
            "The Catcher in the Rye",
            "The Midnight Library Matt Haig",
            "1984 George Orwell",
            "Brave New World Aldous Huxley",
            "Pride and Prejudice",
            "Crime and Punishment",
            "One Hundred Years of Solitude",
        ],
        ["fiction", "novel", "drama", "literary"],
    ),
    (
        "Horror Books",
        "HOR-G",
        [
            "The Shining Stephen King",
            "It Stephen King",
            "Dracula Bram Stoker",
            "Frankenstein Mary Shelley",
            "The Haunting of Hill House Shirley Jackson",
            "Pet Sematary Stephen King",
            "Misery Stephen King",
            "Carrie Stephen King",
            "Salem's Lot Stephen King",
            "Doctor Sleep Stephen King",
            "Coraline Neil Gaiman",
            "Bird Box Josh Malerman",
            "The Exorcist William Peter Blatty",
            "The Call of Cthulhu",
            "World War Z Max Brooks",
            "Strange Case of Dr Jekyll and Mr Hyde",
        ],
        ["horror", "supernatural", "dark fiction", "suspense"],
    ),
]

# Subject batch queries to scale total catalog cleanly to ~305 real web-fetched books
SUBJECT_QUERIES: list[tuple[str, str, str, list[str], int]] = [
    (
        "Robotics & Autonomous Systems",
        "ROB-A",
        "robotics autonomous robots manipulators mechatronics kinematics",
        ["robotics", "automation", "mechatronics", "sensors", "actuators"],
        22,
    ),
    (
        "Artificial Intelligence & ML",
        "AIML-B",
        "neural networks deep learning machine learning natural language processing",
        ["artificial intelligence", "machine learning", "neural networks", "data science"],
        22,
    ),
    (
        "Engineering & Core Textbooks",
        "ENG-C",
        "electrical engineering embedded systems microprocessors control engineering",
        ["engineering", "embedded systems", "electronics", "instrumentation"],
        24,
    ),
    (
        "Engineering & Core Textbooks",
        "ENG-C",
        "mechanical engineering thermodynamics fluid mechanics robotics",
        ["engineering", "mechanics", "thermodynamics", "design"],
        12,
    ),
    (
        "Popular Book Series",
        "SER-D",
        "fantasy series magic dragon quest trilogy",
        ["book series", "fantasy", "adventure"],
        12,
    ),
    (
        "Story Books",
        "STR-E",
        "short stories fables fairy tales adventure stories",
        ["story book", "short stories", "tales"],
        14,
    ),
    (
        "Fictional Books",
        "FIC-F",
        "contemporary fiction award winning novel literary fiction",
        ["fiction", "contemporary", "novel"],
        16,
    ),
    (
        "Horror Books",
        "HOR-G",
        "horror ghost stories gothic supernatural terror",
        ["horror", "gothic", "ghost story", "supernatural"],
        14,
    ),
    (
        "Mystery & Thriller",
        "MYS-H",
        "detective mystery crime thriller agatha christie suspense",
        ["mystery", "detective", "thriller", "crime"],
        24,
    ),
    (
        "Science & Physics",
        "SCI-J",
        "quantum physics astrophysics cosmology relativity stephen hawking",
        ["physics", "cosmology", "quantum", "science"],
        20,
    ),
    (
        "Psychology & Philosophy",
        "PSY-K",
        "cognitive psychology behavioral philosophy stoicism neuroscience",
        ["psychology", "philosophy", "cognition", "mind"],
        18,
    ),
]

# Peer-Reviewed Research Papers — Featuring Yashitha K's IEEE ICCAKM 2023 Paper first!
CURATED_RESEARCH_PAPERS: list[dict[str, Any]] = [
    {
        "isbn": "DOI:10.1109/ICCAKM58659.2023.10449511",
        "title": "Information-Centric Caching Solutions for Vehicular Networks: A survey",
        "author": "Yashitha K",
        "category": "Research Papers",
        "keywords": [
            "icn",
            "icn-caching",
            "vehicular networks",
            "vanet",
            "ndnsim",
            "research paper",
            "autonomous vehicles",
        ],
        "publish_year": 2023,
        "pages": 6,
        "rating": 4.92,
        "ratings_count": 318,
        "publisher": "IEEE — 4th International Conference on Computation, Automation and Knowledge Management (ICCAKM 2023)",
        "description": (
            "Systematic survey examining Information-Centric Networking (ICN) in-network caching solutions for "
            "Vehicular Ad-hoc Networks (VANETs). Reviews 55 studies (30 primary relevant articles and 22 highly "
            "relevant studies across IEEE Xplore, Elsevier, Springer, MDPI & ACM), comparing caching strategies, "
            "simulators (ndnSIM, NS-3, SUMO, Icarus, OMNeT++), performance metrics (CHR, CRD, AHC, CU), and open "
            "challenges in mobility, content popularity, freshness, and unique naming. Co-authored with Pruthvi C N, "
            "Rekha R, Devayya, H S Vimala, and Shreyas J."
        ),
        "cover_url": "",
        "shelf_location": "RSR-ICN-01",
        "total_copies": 6,
        "available_copies": 6,
        "openlibrary_key": "/static/assets/papers/ICN_Vehicular_Networks_Survey_Yashitha_K.pdf",
    },
    {
        "isbn": "DOI:10.48550/arXiv.1706.03762",
        "title": "Attention Is All You Need",
        "author": "Ashish Vaswani, Noam Shazeer, Niki Parmar, Jakob Uszkoreit",
        "category": "Research Papers",
        "keywords": ["research paper", "transformers", "deep learning", "attention mechanism", "artificial intelligence"],
        "publish_year": 2017,
        "pages": 15,
        "rating": 4.95,
        "ratings_count": 4200,
        "publisher": "NeurIPS / Google Brain",
        "description": "Introduces the Transformer neural network architecture based solely on attention mechanisms, dispensing with recurrence and convolutions entirely.",
        "cover_url": "",
        "shelf_location": "RSR-AI-02",
        "total_copies": 5,
        "available_copies": 5,
    },
    {
        "isbn": "DOI:10.1109/ICRA.2009.ROS",
        "title": "ROS: An Open-Source Robot Operating System",
        "author": "Morgan Quigley, Ken Conley, Brian Gerkey, Sebastian Thrun, Andrew Y. Ng",
        "category": "Research Papers",
        "keywords": ["research paper", "robotics", "ros", "autonomous systems", "middleware"],
        "publish_year": 2009,
        "pages": 6,
        "rating": 4.89,
        "ratings_count": 2740,
        "publisher": "IEEE ICRA Workshop on Open Source Software",
        "description": "Presents ROS (Robot Operating System), an open-source meta-operating system providing hardware abstraction, message-passing, and package management for robotics engineering.",
        "cover_url": "",
        "shelf_location": "RSR-ROB-03",
        "total_copies": 5,
        "available_copies": 5,
    },
    {
        "isbn": "DOI:10.1109/TRO.2015.2463671",
        "title": "ORB-SLAM: A Versatile and Accurate Monocular SLAM System",
        "author": "Raúl Mur-Artal, J. M. M. Montiel, Juan D. Tardós",
        "category": "Research Papers",
        "keywords": ["research paper", "robotics", "slam", "computer vision", "autonomous navigation"],
        "publish_year": 2015,
        "pages": 17,
        "rating": 4.87,
        "ratings_count": 2190,
        "publisher": "IEEE Transactions on Robotics",
        "description": "Feature-based monocular Simultaneous Localization and Mapping (SLAM) system operating in real time across indoor and outdoor robotic environments.",
        "cover_url": "",
        "shelf_location": "RSR-ROB-04",
        "total_copies": 4,
        "available_copies": 4,
    },
    {
        "isbn": "DOI:10.1109/CVPR.2016.90",
        "title": "Deep Residual Learning for Image Recognition (ResNet)",
        "author": "Kaiming He, Xiangyu Zhang, Shaoqing Ren, Jian Sun",
        "category": "Research Papers",
        "keywords": ["research paper", "computer vision", "deep learning", "neural networks", "resnet"],
        "publish_year": 2016,
        "pages": 12,
        "rating": 4.84,
        "ratings_count": 2850,
        "publisher": "IEEE CVPR",
        "description": "Presents residual learning with skip connections enabling training of 152-layer deep convolutional networks for visual perception and robotics.",
        "cover_url": "",
        "shelf_location": "RSR-AI-05",
        "total_copies": 4,
        "available_copies": 4,
    },
    {
        "isbn": "DOI:10.1109/CVPR.2016.91",
        "title": "You Only Look Once: Unified, Real-Time Object Detection (YOLO)",
        "author": "Joseph Redmon, Santosh Divvala, Ross Girshick, Ali Farhadi",
        "category": "Research Papers",
        "keywords": ["research paper", "object detection", "computer vision", "robotics", "real-time ai"],
        "publish_year": 2016,
        "pages": 10,
        "rating": 4.86,
        "ratings_count": 3100,
        "publisher": "IEEE CVPR",
        "description": "Frames object detection as a single regression problem straight from image pixels to bounding boxes and class probabilities at real-time frame rates for robotics and autonomous driving.",
        "cover_url": "",
        "shelf_location": "RSR-AI-06",
        "total_copies": 4,
        "available_copies": 4,
    },
    {
        "isbn": "DOI:10.1093/MIND.1950",
        "title": "Computing Machinery and Intelligence",
        "author": "Alan M. Turing",
        "category": "Research Papers",
        "keywords": ["research paper", "turing test", "artificial intelligence", "computation"],
        "publish_year": 1950,
        "pages": 28,
        "rating": 4.88,
        "ratings_count": 3100,
        "publisher": "Mind (Oxford Academic)",
        "description": "Seminal foundational paper posing 'Can machines think?' and introducing the Imitation Game (Turing Test).",
        "cover_url": "",
        "shelf_location": "RSR-AI-07",
        "total_copies": 4,
        "available_copies": 4,
    },
    {
        "isbn": "DOI:10.1038/NATURE14236",
        "title": "Human-Level Control through Deep Reinforcement Learning (DQN)",
        "author": "Volodymyr Mnih, Koray Kavukcuoglu, David Silver, Demis Hassabis",
        "category": "Research Papers",
        "keywords": ["research paper", "reinforcement learning", "robotics", "deep learning", "control"],
        "publish_year": 2015,
        "pages": 13,
        "rating": 4.83,
        "ratings_count": 2340,
        "publisher": "Nature",
        "description": "Introduces Deep Q-Networks combining reinforcement learning with deep neural networks to learn control policies directly from high-dimensional sensory inputs.",
        "cover_url": "",
        "shelf_location": "RSR-ROB-08",
        "total_copies": 4,
        "available_copies": 4,
    },
    {
        "isbn": "DOI:10.1002/BLTJ.1948",
        "title": "A Mathematical Theory of Communication",
        "author": "Claude E. Shannon",
        "category": "Research Papers",
        "keywords": ["research paper", "information theory", "communication", "engineering"],
        "publish_year": 1948,
        "pages": 55,
        "rating": 4.91,
        "ratings_count": 2600,
        "publisher": "Bell System Technical Journal",
        "description": "Foundational work establishing Information Theory, Shannon entropy, and noisy channel coding limits for telecommunications engineering.",
        "cover_url": "",
        "shelf_location": "RSR-ENG-09",
        "total_copies": 3,
        "available_copies": 3,
    },
    {
        "isbn": "DOI:10.1038/S41586-2021-ALPHAFOLD",
        "title": "Highly Accurate Protein Structure Prediction with AlphaFold",
        "author": "John Jumper, Richard Evans, Demis Hassabis",
        "category": "Research Papers",
        "keywords": ["research paper", "bioinformatics", "deep learning", "science"],
        "publish_year": 2021,
        "pages": 11,
        "rating": 4.94,
        "ratings_count": 2950,
        "publisher": "Nature",
        "description": "Demonstrates atomic-accuracy protein 3D structure prediction using geometric deep learning.",
        "cover_url": "",
        "shelf_location": "RSR-SCI-10",
        "total_copies": 5,
        "available_copies": 5,
    },
    {
        "isbn": "DOI:10.48550/arXiv.1406.2661",
        "title": "Generative Adversarial Nets (GANs)",
        "author": "Ian J. Goodfellow, Yoshua Bengio",
        "category": "Research Papers",
        "keywords": ["research paper", "generative ai", "machine learning", "neural networks"],
        "publish_year": 2014,
        "pages": 9,
        "rating": 3.45,
        "ratings_count": 2150,
        "publisher": "NeurIPS",
        "description": "Proposes estimating generative models via an adversarial minimax process training generator and discriminator networks simultaneously.",
        "cover_url": "",
        "shelf_location": "RSR-AI-11",
        "total_copies": 3,
        "available_copies": 3,
    },
    {
        "isbn": "DOI:10.1109/PREPRINT.2019.04",
        "title": "On Uncalibrated Dead-Reckoning Drift in Low-Cost Wheeled Rovers",
        "author": "R. K. Vance, T. H. Lindholm",
        "category": "Research Papers",
        "keywords": ["research paper", "robotics", "odometry", "experimental"],
        "publish_year": 2019,
        "pages": 8,
        "rating": 1.85,
        "ratings_count": 52,
        "publisher": "Open Robotics Archive",
        "description": "Preliminary experimental report analyzing wheel-slip drift in uncalibrated open-loop differential-drive rovers without IMU fusion.",
        "cover_url": "",
        "shelf_location": "RSR-ROB-12",
        "total_copies": 2,
        "available_copies": 2,
    },
]

NOISE_SUBJECTS = {
    "accessible book",
    "protected daisy",
    "in library",
    "lending library",
    "open library staff picks",
    "large type books",
    "new york times bestseller",
    "nytimes",
    "nyt",
    "reading level-grade",
    "overdrive",
    "internet archive wishlist",
    "popular print disabled books",
    "fiction, general",
    "general",
    "translations into english",
}


def _clean_subject_tags(raw_subjects: list[str], defaults: list[str]) -> list[str]:
    cleaned: list[str] = []
    for s in raw_subjects:
        tag = re.sub(r"\s+", " ", s.strip().lower())
        if (
            not tag
            or len(tag) < 3
            or len(tag) > 32
            or ":" in tag
            or "--" in tag
            or "(" in tag
            or any(noise in tag for noise in NOISE_SUBJECTS)
            or re.search(r"\d{4}", tag)
        ):
            continue
        cleaned.append(tag)
        if len(cleaned) >= 6:
            break
    return normalize_keywords(cleaned + defaults)[:7]


def _pick_best_isbn(isbns: list[str], fallback_idx: int) -> str:
    clean_list = [re.sub(r"[^0-9Xx]", "", i) for i in isbns if i]
    for code in clean_list:
        if len(code) == 13 and code.startswith(("978", "979")):
            return code
    for code in clean_list:
        if len(code) in (10, 13):
            return code.upper()
    return f"978000{fallback_idx:07d}"


def _doc_to_book(
    doc: dict[str, Any],
    category_name: str,
    shelf_prefix: str,
    slot_num: int,
    default_kw: list[str],
    fallback_idx: int,
) -> dict[str, Any]:
    title = str(doc.get("title") or "").strip()
    authors = doc.get("author_name") or ["Unknown Author"]
    cover_i = doc.get("cover_i")
    isbn = _pick_best_isbn(doc.get("isbn") or [], fallback_idx)
    pub_year = int(doc.get("first_publish_year") or 2012)
    pages = int(doc.get("number_of_pages_median") or random.randint(240, 540))
    raw_count = int(doc.get("ratings_count") or 0)
    raw_rating = doc.get("ratings_average")
    if raw_rating and raw_count >= 5:
        rating = round(float(raw_rating), 2)
        ratings_count = raw_count
    elif raw_rating and 0 < raw_count < 5:
        rating = round(float(raw_rating), 2)
        ratings_count = raw_count
    else:
        rating = 0.0
        ratings_count = raw_count
    publishers = doc.get("publisher") or ["Pearson / MIT Press"]
    publisher = str(publishers[0]).strip()[:65]
    keywords = _clean_subject_tags(doc.get("subject") or [], default_kw)
    first_sentences = doc.get("first_sentence") or []
    desc = str(first_sentences[0]).strip() if first_sentences else ""
    if len(desc) < 40:
        desc = (
            f"An essential title in {category_name} by {', '.join(authors[:2])}, "
            f"published in {pub_year} ({pages} pages). Covers key concepts in {', '.join(keywords[:4])}."
        )

    bay = (slot_num - 1) // 8 + 1
    pos = ((slot_num - 1) % 8) + 1
    copies = random.choice([3, 4, 5, 6])

    return {
        "isbn": isbn,
        "title": title,
        "author": ", ".join(authors[:2]),
        "category": category_name,
        "keywords": keywords,
        "publish_year": pub_year,
        "pages": pages,
        "rating": max(1.2, min(5.0, rating)),
        "ratings_count": ratings_count,
        "publisher": publisher,
        "description": desc,
        "cover_url": f"https://covers.openlibrary.org/b/id/{cover_i}-M.jpg" if cover_i else "",
        "shelf_location": f"{shelf_prefix}-{bay}{pos:02d}",
        "total_copies": copies,
        "available_copies": copies,
        "openlibrary_key": str(doc.get("key") or ""),
    }


async def fetch_books_from_web(target_minimum: int = 300) -> list[dict[str, Any]]:
    """Fetch ~305 real books & research papers across Engineering, Robotics, AI & Literature."""
    collected: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    seen_isbns: set[str] = set()

    # 1. Insert Curated Research Papers FIRST so Yashitha K's paper is #1 in Research Papers!
    for paper in CURATED_RESEARCH_PAPERS:
        norm_t = re.sub(r"[^a-z0-9]+", "", paper["title"].lower())
        seen_titles.add(norm_t)
        seen_isbns.add(paper["isbn"])
        collected.append(dict(paper))

    headers = {"User-Agent": "AthenaLibraryPlatform/3.0"}
    limits = httpx.Limits(max_connections=16, max_keepalive_connections=10)
    fields_str = (
        "key,title,author_name,first_publish_year,isbn,"
        "number_of_pages_median,ratings_average,ratings_count,"
        "cover_i,subject,publisher,first_sentence"
    )

    async with httpx.AsyncClient(headers=headers, timeout=25.0, limits=limits, follow_redirects=True) as client:
        sem = asyncio.Semaphore(14)

        async def fetch_single_title(
            cat_name: str, prefix: str, idx_in_cat: int, q_title: str, def_kw: list[str]
        ) -> dict[str, Any] | None:
            async with sem:
                try:
                    r = await client.get(
                        "https://openlibrary.org/search.json",
                        params={"q": q_title, "limit": 6, "language": "eng", "fields": fields_str},
                    )
                    if r.status_code != 200:
                        return None
                    for d in r.json().get("docs", []):
                        if d.get("title") and d.get("author_name") and d.get("cover_i"):
                            return _doc_to_book(
                                d, cat_name, prefix, idx_in_cat, def_kw, random.randint(100000, 999999)
                            )
                except Exception:
                    return None
            return None

        # 2. Fetch iconic targeted titles concurrently
        t_tasks = []
        for cat_name, prefix, title_list, def_kw in TARGETED_TITLE_LISTS:
            for idx_in_cat, q_title in enumerate(title_list, start=1):
                t_tasks.append(fetch_single_title(cat_name, prefix, idx_in_cat, q_title, def_kw))

        t_results = await asyncio.gather(*t_tasks)
        for item in t_results:
            if not item:
                continue
            norm_t = re.sub(r"[^a-z0-9]+", "", item["title"].lower())
            if norm_t in seen_titles or item["isbn"] in seen_isbns:
                continue
            seen_titles.add(norm_t)
            seen_isbns.add(item["isbn"])
            collected.append(item)

        # 3. Fetch broad subject batches concurrently
        async def fetch_subject_batch(
            cat_name: str, prefix: str, query_str: str, def_kw: list[str], target_n: int
        ) -> list[dict[str, Any]]:
            async with sem:
                try:
                    resp = await client.get(
                        "https://openlibrary.org/search.json",
                        params={
                            "q": query_str,
                            "language": "eng",
                            "sort": "editions",
                            "limit": 85,
                            "fields": fields_str,
                        },
                    )
                    if resp.status_code == 200:
                        return [
                            (d, cat_name, prefix, def_kw, target_n)
                            for d in resp.json().get("docs", [])
                        ]
                except Exception:
                    pass
            return []

        s_batches = await asyncio.gather(
            *(fetch_subject_batch(c, p, q, kw, n) for c, p, q, kw, n in SUBJECT_QUERIES)
        )

        for batch in s_batches:
            if not batch:
                continue
            _, cat_name, prefix, def_kw, target_n = batch[0]
            added = 0
            for d, _, _, _, _ in batch:
                if added >= target_n:
                    break
                title = str(d.get("title") or "").strip()
                authors = d.get("author_name") or []
                cover_i = d.get("cover_i")
                if not title or not authors or not cover_i:
                    continue
                norm_t = re.sub(r"[^a-z0-9]+", "", title.lower())
                if len(norm_t) < 3 or norm_t in seen_titles:
                    continue
                b_obj = _doc_to_book(
                    d, cat_name, prefix, added + 15, def_kw, len(collected) + 20000
                )
                if b_obj["isbn"] in seen_isbns:
                    continue
                seen_titles.add(norm_t)
                seen_isbns.add(b_obj["isbn"])
                collected.append(b_obj)
                added += 1

        # Top-up pass if slightly below target_minimum
        extra_topics = [
            ("Robotics & Autonomous Systems", "ROB-A", "drone uav quadcopter robotics autonomous", ["drones", "uav", "robotics"]),
            ("Artificial Intelligence & ML", "AIML-B", "data mining computer vision pattern recognition", ["data mining", "ai", "vision"]),
            ("Engineering & Core Textbooks", "ENG-C", "software architecture database systems compilers", ["software engineering", "databases", "compilers"]),
            ("Fictional Books", "FIC-F", "historical fiction bestseller novel prize", ["fiction", "historical fiction", "novel"]),
        ]
        for cat_name, prefix, q_str, def_kw in extra_topics:
            if len(collected) >= target_minimum + 6:
                break
            try:
                r = await client.get(
                    "https://openlibrary.org/search.json",
                    params={"q": q_str, "language": "eng", "limit": 60, "fields": fields_str},
                )
                for idx_extra, d in enumerate(r.json().get("docs", []), start=40):
                    if len(collected) >= target_minimum + 8:
                        break
                    if not (d.get("title") and d.get("author_name") and d.get("cover_i")):
                        continue
                    norm_t = re.sub(r"[^a-z0-9]+", "", str(d["title"]).lower())
                    if len(norm_t) < 3 or norm_t in seen_titles:
                        continue
                    b_obj = _doc_to_book(d, cat_name, prefix, idx_extra, def_kw, len(collected) + 50000)
                    if b_obj["isbn"] in seen_isbns:
                        continue
                    seen_titles.add(norm_t)
                    seen_isbns.add(b_obj["isbn"])
                    collected.append(b_obj)
            except Exception:
                pass

    # Only apply tier-demo overrides to tail batch books (never iconic targeted classics!)
    brown_pool = [3.55, 3.20, 2.85, 3.40, 2.65, 3.10, 2.45, 3.60, 2.95, 3.30]
    red_pool = [1.95, 1.88, 2.02, 1.80]

    for i, b in enumerate(collected):
        if i < 150 or b["category"] == "Research Papers":
            continue
        if i % 17 == 6 and brown_pool:
            b["rating"] = brown_pool.pop(0)
            b["ratings_count"] = max(18, int(b.get("ratings_count") or 24))
        elif i % 39 == 13 and red_pool:
            b["rating"] = red_pool.pop(0)
            b["ratings_count"] = max(12, int(b.get("ratings_count") or 16))

    return collected


def seed_sample_circulation(db_path=DB_PATH) -> None:
    """Create sample active and returned student loans with BIT 1BI Student USNs."""
    books = get_all_books(db_path)
    if len(books) < 12:
        return

    sample_students = [
        ("Aarav Sharma", "1BI25RI007", 14, False),
        ("Priya Nair", "1BI24CS100", 14, True),
        ("Rohan Verma", "1BI24AI042", 21, False),
        ("Ananya Iyer", "1BI25IS019", 10, False),
        ("Vikramaditya Rao", "1BI24EC064", 14, True),
        ("Meera Krishnan", "1BI25EI012", 30, False),
        ("Kabir Malhotra", "1BI24ET031", 7, False),
        ("Sneha Deshmukh", "1BI25RI023", 14, True),
    ]

    step = max(1, len(books) // len(sample_students))
    for idx, (student_name, student_usn, days, should_return) in enumerate(sample_students):
        target_book = books[(idx * step) % len(books)]
        rec = borrow_book(target_book["id"], student_name, student_usn, days=days, db_path=db_path)
        if should_return:
            return_book(rec["id"], db_path=db_path)


def ensure_seeded(force_refresh_web: bool = False, db_path=DB_PATH) -> int:
    """Initialize DB and populate with ~300+ real books, engineering/robotics/AI titles & research papers."""
    init_db(db_path)
    existing = get_all_books(db_path)
    if len(existing) >= 280 and not force_refresh_web:
        return len(existing)

    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM borrow_records;")
        conn.execute("DELETE FROM book_keywords;")
        conn.execute("DELETE FROM books;")

    books_data: list[dict[str, Any]] = []
    if SEED_JSON_PATH.exists() and not force_refresh_web:
        books_data = json.loads(SEED_JSON_PATH.read_text(encoding="utf-8"))

    if len(books_data) < 280 or force_refresh_web:
        print("Fetching ~305 real books (Robotics, AI, Engineering, Series, Story, Fiction, Horror & Papers)...")
        books_data = asyncio.run(fetch_books_from_web(target_minimum=300))
        SEED_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        SEED_JSON_PATH.write_text(
            json.dumps(books_data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"Saved {len(books_data)} items to {SEED_JSON_PATH}")

    for b in books_data:
        create_book(b, db_path=db_path)

    seed_sample_circulation(db_path=db_path)
    return len(books_data)


if __name__ == "__main__":
    total = ensure_seeded(force_refresh_web=True)
    print(f"Successfully seeded SQLite database at {DB_PATH} with {total} items!")
