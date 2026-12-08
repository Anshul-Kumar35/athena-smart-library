/**
 * Athena — Archival Catalog & Discovery Press
 * Interactive Frontend Controller with Dynamic Motion, 3D Fanned Deck & Live Chronograph
 */

const SHELF_PREVIEW_COUNT = 4;

const PREFERRED_CATEGORY_ORDER = [
  'Robotics & Autonomous Systems',
  'Artificial Intelligence & ML',
  'Engineering & Core Textbooks',
  'Research Papers',
  'Popular Book Series',
  'Story Books',
  'Fictional Books',
  'Horror Books',
  'Mystery & Thriller',
  'Science & Physics',
  'Psychology & Philosophy',
];

const REDUCED_MOTION = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches ?? false;

const state = {
  stats: null,
  allBooks: [],
  activeCategory: 'all',
  recMode: 'preferences',
  selectedRecCategories: new Set(['Robotics & Autonomous Systems', 'Artificial Intelligence & ML']),
  selectedRecKeywords: new Set(['robotics', 'artificial intelligence']),
  circulationFilter: 'borrowed',
  shelfObserver: null,
  shelfPages: new Map(),
  heroDeckBooks: [],
  heroDeckIndex: 0,
  heroDeckTimer: null,
  heroDeckPaused: false,
  searchDebounceTimer: null,
  recDebounceTimer: null,
};

/* ==========================================================================
   Theme, Scroll Progress, Gliding Nav Indicator & Rating Badge Helpers
   ========================================================================== */

function initTheme() {
  const saved = localStorage.getItem('athena-theme') || 'light';
  applyTheme(saved);
}

function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  localStorage.setItem('athena-theme', theme);
  const label = document.getElementById('themeToggleLabel');
  if (label) {
    label.textContent = theme === 'dark' ? 'Light' : 'Dark';
  }
}

function updateScrollProgress() {
  const bar = document.getElementById('scrollProgressBar');
  const header = document.getElementById('topNavHeader');
  const scrollTop = window.scrollY || document.documentElement.scrollTop;
  const docHeight = document.documentElement.scrollHeight - window.innerHeight;
  const ratio = docHeight > 0 ? Math.min(1, Math.max(0, scrollTop / docHeight)) : 0;
  if (bar) {
    bar.style.transform = `scaleX(${ratio.toFixed(4)})`;
  }
  if (header) {
    header.classList.toggle('is-scrolled', scrollTop > 14);
  }
}

function positionNavGlider() {
  const nav = document.getElementById('primaryNavTabs');
  const glider = document.getElementById('navGlider');
  const activeBtn = nav?.querySelector('.nav-tab.active');
  if (!nav || !glider || !activeBtn) return;

  const left = activeBtn.offsetLeft;
  const width = activeBtn.offsetWidth;
  glider.style.width = `${width}px`;
  glider.style.transform = `translateX(${left - 4}px)`;
}

function animateNumber(el, targetValue, durationMs = 620) {
  if (!el) return;
  const target = Number(targetValue) || 0;
  const start = Number(String(el.textContent).replace(/[^0-9]/g, '')) || 0;
  if (start === target || REDUCED_MOTION) {
    el.textContent = target;
    return;
  }
  const t0 = performance.now();
  function tick(now) {
    const p = Math.min(1, (now - t0) / durationMs);
    const eased = 1 - Math.pow(1 - p, 3);
    el.textContent = Math.round(start + (target - start) * eased);
    if (p < 1) requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
}

function getRatingBadgeClass(rating) {
  const r = Number(rating);
  if (r > 3.7) return 'rating-green';
  if (r < 2.1) return 'rating-red';
  return 'rating-brown';
}

function renderRatingBadge(rating) {
  if (rating === null || rating === undefined || rating === '' || Number(rating) <= 0) {
    return `<span class="rating-badge rating-brown" title="Unrated archival item">Unrated</span>`;
  }
  const val = Number(rating);
  const cls = getRatingBadgeClass(val);
  return `<span class="rating-badge ${cls}">★ ${val.toFixed(2)}</span>`;
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function showToast(message, isError = false) {
  const container = document.getElementById('toastContainer');
  const el = document.createElement('div');
  el.className = `toast ${isError ? 'error' : ''}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    el.style.transform = 'translateY(8px)';
    el.style.transition = 'all 0.25s ease';
    setTimeout(() => el.remove(), 260);
  }, 3400);
}

async function apiFetch(url, options = {}, retries = 5) {
  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      const res = await fetch(url, {
        headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
        ...options,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `Request failed (${res.status})`);
      }
      return data;
    } catch (err) {
      const isNetworkWarmup = err instanceof TypeError && attempt < retries;
      if (isNetworkWarmup) {
        await new Promise((r) => setTimeout(r, 500));
        continue;
      }
      throw err;
    }
  }
}

function renderCoverHtml(book) {
  const safeTitle = escapeHtml(book.title);
  const safeAuthor = escapeHtml(book.author);
  const isPaper = String(book.category || '').toLowerCase().includes('research');

  if (book.cover_url) {
    return `
      <div class="fallback-cover ${isPaper ? 'paper-cover' : ''}">
        ${isPaper ? '<span class="paper-tag-mini">JOURNAL / PAPER</span>' : '<span class="paper-tag-mini">MONOGRAPH</span>'}
        <strong>${safeTitle.slice(0, 44)}</strong>
        <span>${safeAuthor.slice(0, 24)}</span>
      </div>
      <img
        src="${escapeHtml(book.cover_url)}"
        alt="${safeTitle}"
        loading="lazy"
        onload="if(this.naturalWidth>2){this.style.opacity='1';}else{this.remove();}"
        onerror="this.remove();"
      />
    `;
  }

  return `
    <div class="fallback-cover ${isPaper ? 'paper-cover' : ''}">
      ${isPaper ? '<span class="paper-tag-mini">RESEARCH PAPER</span>' : '<span class="paper-tag-mini">ARCHIVE VOL.</span>'}
      <strong>${safeTitle.slice(0, 44)}</strong>
      <span>${safeAuthor.slice(0, 24)}</span>
    </div>
  `;
}

/* ==========================================================================
   Scroll-Reveal IntersectionObserver & Tactile 3D Card Tilt
   ========================================================================== */

function observeShelves() {
  if (state.shelfObserver) {
    state.shelfObserver.disconnect();
  }
  state.shelfObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          state.shelfObserver.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.06, rootMargin: '0px 0px -24px 0px' }
  );

  document.querySelectorAll('.category-shelf').forEach((el) => {
    state.shelfObserver.observe(el);
  });
}

function attachTactileCardMotion(card) {
  if (REDUCED_MOTION) return;
  card.addEventListener('pointermove', (e) => {
    if (e.pointerType === 'touch') return;
    const rect = card.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    const nx = x / rect.width - 0.5;
    const ny = y / rect.height - 0.5;
    card.style.setProperty('--mx', `${Math.round((x / rect.width) * 100)}%`);
    card.style.setProperty('--my', `${Math.round((y / rect.height) * 100)}%`);
    card.style.setProperty('--rx', `${(-ny * 4.2).toFixed(2)}deg`);
    card.style.setProperty('--ry', `${(nx * 5.0).toFixed(2)}deg`);
  });

  card.addEventListener('pointerleave', () => {
    card.style.setProperty('--rx', '0deg');
    card.style.setProperty('--ry', '0deg');
  });
}

/* ==========================================================================
   Navigation & Modals
   ========================================================================== */

function switchTab(tabId) {
  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.tab === tabId);
  });
  positionNavGlider();

  document.querySelectorAll('.tab-panel').forEach((panel) => {
    panel.classList.toggle('active', panel.id === `panel-${tabId}`);
  });

  if (tabId === 'recommendations') {
    if (!document.getElementById('recResultsGrid').children.length) {
      runPreferenceRecommendations();
    }
  } else if (tabId === 'management') {
    loadCirculation();
    renderManagementInventory();
  }
  updateScrollProgress();
}

function openModal(id) {
  document.getElementById(id).classList.remove('hidden');
}

function closeModal(id) {
  document.getElementById(id).classList.add('hidden');
}

/* ==========================================================================
   Global State Sync & Interactive 3D Fanned Hero Deck
   ========================================================================== */

async function refreshSystemState() {
  const [stats, catalogData] = await Promise.all([
    apiFetch('/api/stats'),
    apiFetch('/api/books?sort_by=recent'),
  ]);

  state.stats = stats;
  state.allBooks = catalogData.books || [];

  animateNumber(document.getElementById('statTotalTitles'), stats.total_titles);
  animateNumber(document.getElementById('statAvailableCopies'), stats.available_copies);
  animateNumber(
    document.getElementById('statCategoriesCount'),
    (stats.categories || []).length
  );
  document.getElementById('navActiveLoansPill').textContent = stats.active_loans;

  const sortedCategories = sortCategoryObjects(stats.categories || []);
  buildHeroCuratorDeck();
  renderCategoryPills(sortedCategories);
  populateCategoryDatalist(sortedCategories);
  renderRecBuilderOptions(sortedCategories, stats.top_keywords || []);
  populateSeedBookDropdown();
  requestAnimationFrame(positionNavGlider);
}

function buildHeroCuratorDeck() {
  const stageEl = document.getElementById('heroFloatingCards');
  if (!stageEl || !state.allBooks.length) return;

  const withCovers = state.allBooks.filter((b) => b.cover_url);
  const pool = withCovers.length >= 5 ? withCovers : state.allBooks;
  const picks = [];
  const wantedCats = [
    'Robotics & Autonomous Systems',
    'Artificial Intelligence & ML',
    'Popular Book Series',
    'Engineering & Core Textbooks',
    'Fictional Books',
  ];

  for (const cat of wantedCats) {
    const found = pool.find((b) => b.category === cat && !picks.includes(b));
    if (found) picks.push(found);
  }
  for (const b of pool) {
    if (picks.length >= 5) break;
    if (!picks.includes(b)) picks.push(b);
  }

  state.heroDeckBooks = picks;
  if (state.heroDeckIndex >= picks.length) {
    state.heroDeckIndex = 0;
  }

  stageEl.innerHTML = picks
    .map(
      (b, idx) => `
      <div class="deck-book-item" data-deck-idx="${idx}" data-book-id="${b.id}" data-slot="hidden"
           title="${escapeHtml(b.title)}">
        ${renderCoverHtml(b)}
      </div>
    `
    )
    .join('');

  stageEl.querySelectorAll('.deck-book-item').forEach((el) => {
    el.addEventListener('click', () => {
      const clickedIdx = Number(el.dataset.deckIdx);
      if (clickedIdx === state.heroDeckIndex) {
        openBookDetailModal(Number(el.dataset.bookId));
      } else {
        setHeroDeckIndex(clickedIdx);
      }
    });
  });

  updateHeroDeckPositions();
  startHeroDeckAutoCycle();
}

function setHeroDeckIndex(nextIdx) {
  const n = state.heroDeckBooks.length;
  if (!n) return;
  state.heroDeckIndex = ((nextIdx % n) + n) % n;
  updateHeroDeckPositions();
}

function updateHeroDeckPositions() {
  const stageEl = document.getElementById('heroFloatingCards');
  const metaEl = document.getElementById('heroSpotlightMeta');
  const counterEl = document.getElementById('heroDeckCounter');
  const books = state.heroDeckBooks;
  const n = books.length;
  if (!stageEl || !n) return;

  const activeIdx = state.heroDeckIndex;
  if (counterEl) {
    counterEl.textContent = `${String(activeIdx + 1).padStart(2, '0')} / ${String(n).padStart(2, '0')}`;
  }

  stageEl.querySelectorAll('.deck-book-item').forEach((el) => {
    const idx = Number(el.dataset.deckIdx);
    let diff = idx - activeIdx;
    if (diff > n / 2) diff -= n;
    if (diff < -n / 2) diff += n;

    let slot = 'hidden';
    if (diff === 0) slot = '0';
    else if (diff === -1) slot = '-1';
    else if (diff === 1) slot = '1';
    else if (diff === -2) slot = '-2';
    else if (diff === 2) slot = '2';

    el.setAttribute('data-slot', slot);
  });

  const activeBook = books[activeIdx];
  if (metaEl && activeBook) {
    const inStock = activeBook.available_copies > 0;
    metaEl.innerHTML = `
      <div class="curator-meta-info">
        <span class="curator-meta-cat">${escapeHtml(activeBook.category)} • ${escapeHtml(activeBook.shelf_location)}</span>
        <div class="curator-meta-title" title="${escapeHtml(activeBook.title)}">${escapeHtml(activeBook.title)}</div>
        <div class="curator-meta-sub">${escapeHtml(activeBook.author)} (${activeBook.publish_year || 'Archive'})</div>
      </div>
      <div style="display:flex; gap:0.4rem; flex-shrink:0;">
        <button type="button" class="btn btn-ghost btn-xs" id="heroInspectActiveBtn">Folio</button>
        <button type="button" class="btn btn-primary btn-xs" id="heroBorrowActiveBtn" ${!inStock ? 'disabled' : ''}>
          ${inStock ? 'Borrow' : 'Out'}
        </button>
      </div>
    `;
    metaEl.querySelector('#heroInspectActiveBtn')?.addEventListener('click', () => {
      openBookDetailModal(activeBook.id);
    });
    metaEl.querySelector('#heroBorrowActiveBtn')?.addEventListener('click', () => {
      openBorrowModal(activeBook.id);
    });
  }
}

function startHeroDeckAutoCycle() {
  if (state.heroDeckTimer) clearInterval(state.heroDeckTimer);
  if (REDUCED_MOTION) return;
  state.heroDeckTimer = setInterval(() => {
    if (!state.heroDeckPaused && !document.hidden && state.heroDeckBooks.length > 1) {
      setHeroDeckIndex(state.heroDeckIndex + 1);
    }
  }, 5400);
}

function sortCategoryObjects(categories) {
  return [...categories].sort((a, b) => {
    const ia = PREFERRED_CATEGORY_ORDER.indexOf(a.category);
    const ib = PREFERRED_CATEGORY_ORDER.indexOf(b.category);
    const rankA = ia === -1 ? 999 : ia;
    const rankB = ib === -1 ? 999 : ib;
    if (rankA !== rankB) return rankA - rankB;
    return a.category.localeCompare(b.category);
  });
}

function renderCategoryPills(categories) {
  const wrap = document.getElementById('catalogCategoryPills');
  const allBtn = `
    <button class="cat-pill ${state.activeCategory === 'all' ? 'active' : ''}" data-cat="all">
      All Wings
    </button>
  `;
  const pills = categories
    .map(
      (c) => `
      <button class="cat-pill ${state.activeCategory === c.category ? 'active' : ''}" data-cat="${escapeHtml(c.category)}">
        ${escapeHtml(c.category)}
      </button>`
    )
    .join('');

  wrap.innerHTML = allBtn + pills;

  wrap.querySelectorAll('.cat-pill').forEach((btn) => {
    btn.addEventListener('click', () => {
      setCategoryView(btn.dataset.cat);
    });
  });
}

function setCategoryView(categoryName, scrollToAnchor = false) {
  state.activeCategory = categoryName;
  document.querySelectorAll('#catalogCategoryPills .cat-pill').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.cat === categoryName);
  });
  loadCatalogView();
  if (scrollToAnchor) {
    document.getElementById('browseBarAnchor').scrollIntoView({
      behavior: 'smooth',
      block: 'start',
    });
  }
}

function populateCategoryDatalist(categories) {
  const dl = document.getElementById('categoryDatalist');
  dl.innerHTML = categories
    .map((c) => `<option value="${escapeHtml(c.category)}"></option>`)
    .join('');
}

/* ==========================================================================
   VIEW 1: Homepage Curated Shelves (Inline Pager + "See More") & Search
   ========================================================================== */

const ALGO_LABELS = {
  bst: 'AVL Tree (BST)',
  binary: 'Binary Search',
  jump: 'Jump Search (√n)',
  linked_list: 'Linked List',
  linear: 'Linear Scan',
  python_builtin: 'Python Built-in',
};

async function loadCatalogView() {
  const query = document.getElementById('catalogSearchInput').value.trim();
  const algo = document.getElementById('catalogSearchAlgo').value;
  const field = document.getElementById('catalogSearchField')?.value || 'all';
  const availOnly = document.getElementById('catalogAvailableOnly').checked;
  const sortBy = document.getElementById('catalogSortSelect').value;

  document.getElementById('catalogClearBtn').classList.toggle('hidden', !query);
  document.getElementById('searchKbdHint')?.classList.toggle('hidden', Boolean(query));

  const focusedBar = document.getElementById('focusedViewBar');
  const timingPill = document.getElementById('searchTimingPill');
  const benchDrawer = document.getElementById('searchBenchmarkDrawer');
  const spotlightStrip = document.getElementById('spotlightStrip');
  const mount = document.getElementById('catalogDynamicMount');

  // Case A: Active Search Query -> Show results + exact query execution time
  if (query) {
    spotlightStrip.classList.add('hidden');
    const res = await apiFetch(
      `/api/search?q=${encodeURIComponent(query)}&method=${encodeURIComponent(algo)}&field=${encodeURIComponent(field)}`
    );
    let books = res.results || [];
    if (state.activeCategory !== 'all') {
      books = books.filter((b) => b.category === state.activeCategory);
    }
    if (availOnly) {
      books = books.filter((b) => b.available_copies > 0);
    }

    const fieldLabel = field === 'all' ? '' : ` [${field}]`;
    focusedBar.classList.remove('hidden');
    timingPill.classList.remove('hidden');
    document.getElementById('focusedViewHeading').textContent = `Results for “${query}”${fieldLabel}`;
    document.getElementById('focusedViewCount').textContent = `${books.length} matched`;
    document.getElementById('timingAlgoLabel').textContent = ALGO_LABELS[algo] || algo;
    document.getElementById('timingElapsedLabel').textContent = `${Number(res.elapsed_us).toFixed(2)} µs`;
    document.getElementById('timingCompLabel').textContent = `(${res.comparisons} steps)`;

    if (!benchDrawer.classList.contains('hidden')) {
      await renderSearchBenchmarkDrawer(query);
    }

    mount.innerHTML = `<div class="books-grid" id="activeFocusedGrid"></div>`;
    renderBookCardsInto(books, document.getElementById('activeFocusedGrid'));
    updateScrollProgress();
    return;
  }

  timingPill.classList.add('hidden');
  benchDrawer.classList.add('hidden');

  // Case B: Specific Category Selected
  if (state.activeCategory !== 'all') {
    spotlightStrip.classList.add('hidden');
    const params = new URLSearchParams({
      category: state.activeCategory,
      sort_by: state.activeCategory === 'Research Papers' ? 'recent' : sortBy,
      available_only: String(availOnly),
    });
    const res = await apiFetch(`/api/books?${params.toString()}`);
    let books = res.books || [];
    if (state.activeCategory === 'Research Papers' && sortBy === 'bst_inorder') {
      books.sort((a, b) => a.id - b.id);
    }

    focusedBar.classList.remove('hidden');
    document.getElementById('focusedViewHeading').textContent = state.activeCategory;
    document.getElementById('focusedViewCount').textContent = `${books.length} volumes`;

    mount.innerHTML = `<div class="books-grid" id="activeFocusedGrid"></div>`;
    renderBookCardsInto(books, document.getElementById('activeFocusedGrid'));
    updateScrollProgress();
    return;
  }

  // Case C: Default Homepage -> Spotlight Wings + Interactive Paginated Shelves ("See More")
  spotlightStrip.classList.remove('hidden');
  focusedBar.classList.add('hidden');

  let pool = [...state.allBooks].sort((a, b) => a.id - b.id);
  if (availOnly) {
    pool = pool.filter((b) => b.available_copies > 0);
  }

  const grouped = new Map();
  for (const book of pool) {
    if (!grouped.has(book.category)) {
      grouped.set(book.category, []);
    }
    grouped.get(book.category).push(book);
  }

  const orderedCatNames = [...grouped.keys()].sort((a, b) => {
    const ia = PREFERRED_CATEGORY_ORDER.indexOf(a);
    const ib = PREFERRED_CATEGORY_ORDER.indexOf(b);
    return (ia === -1 ? 999 : ia) - (ib === -1 ? 999 : ib);
  });

  if (!orderedCatNames.length) {
    mount.innerHTML = `<div class="card empty-state-sm">No available volumes match your filter right now.</div>`;
    return;
  }

  mount.innerHTML = orderedCatNames
    .map((catName, wingIdx) => {
      const catBooks = grouped.get(catName) || [];
      const totalPages = Math.max(1, Math.ceil(catBooks.length / SHELF_PREVIEW_COUNT));
      const curPage = Math.min(state.shelfPages.get(catName) || 0, totalPages - 1);
      const start = curPage * SHELF_PREVIEW_COUNT;
      const previewBooks = catBooks.slice(start, start + SHELF_PREVIEW_COUNT);
      const availCount = catBooks.filter((b) => b.available_copies > 0).length;

      return `
        <section class="category-shelf" data-shelf-cat="${escapeHtml(catName)}">
          <div class="shelf-header">
            <div class="shelf-title-wrap">
              <span class="shelf-index-num">${String(wingIdx + 1).padStart(2, '0')}</span>
              <h2 class="shelf-title">${escapeHtml(catName)}</h2>
              <span class="shelf-count">${catBooks.length} vols • ${availCount} on shelf</span>
            </div>
            <div class="shelf-actions-cluster">
              ${
                totalPages > 1
                  ? `
                    <span class="shelf-page-indicator">${curPage + 1}/${totalPages}</span>
                    <button type="button" class="shelf-pager-btn js-shelf-prev" data-cat="${escapeHtml(catName)}"
                            ${curPage <= 0 ? 'disabled' : ''} aria-label="Previous shelf page">&lsaquo;</button>
                    <button type="button" class="shelf-pager-btn js-shelf-next" data-cat="${escapeHtml(catName)}"
                            ${curPage >= totalPages - 1 ? 'disabled' : ''} aria-label="Next shelf page">&rsaquo;</button>
                  `
                  : ''
              }
              <button class="see-more-btn js-see-more" data-cat="${escapeHtml(catName)}">
                <span>See More (${catBooks.length})</span>
                <span class="arrow">&rarr;</span>
              </button>
            </div>
          </div>
          <div class="shelf-grid">
            ${previewBooks.map((b, idx) => buildCleanBookCardHtml(b, idx)).join('')}
          </div>
        </section>
      `;
    })
    .join('');

  mount.querySelectorAll('.js-see-more').forEach((btn) => {
    btn.addEventListener('click', () => {
      setCategoryView(btn.dataset.cat, true);
    });
  });

  mount.querySelectorAll('.js-shelf-prev').forEach((btn) => {
    btn.addEventListener('click', () => {
      const cat = btn.dataset.cat;
      const cur = state.shelfPages.get(cat) || 0;
      if (cur > 0) {
        state.shelfPages.set(cat, cur - 1);
        refreshSingleShelf(cat, grouped.get(cat) || []);
      }
    });
  });

  mount.querySelectorAll('.js-shelf-next').forEach((btn) => {
    btn.addEventListener('click', () => {
      const cat = btn.dataset.cat;
      const catBooks = grouped.get(cat) || [];
      const totalPages = Math.max(1, Math.ceil(catBooks.length / SHELF_PREVIEW_COUNT));
      const cur = state.shelfPages.get(cat) || 0;
      if (cur < totalPages - 1) {
        state.shelfPages.set(cat, cur + 1);
        refreshSingleShelf(cat, catBooks);
      }
    });
  });

  wireBookCardEvents(mount);
  observeShelves();
  updateScrollProgress();
}

function refreshSingleShelf(catName, catBooks) {
  const shelfEl = Array.from(document.querySelectorAll('.category-shelf')).find(
    (el) => el.dataset.shelfCat === catName
  );
  if (!shelfEl) return;

  const totalPages = Math.max(1, Math.ceil(catBooks.length / SHELF_PREVIEW_COUNT));
  const curPage = Math.min(state.shelfPages.get(catName) || 0, totalPages - 1);
  const start = curPage * SHELF_PREVIEW_COUNT;
  const previewBooks = catBooks.slice(start, start + SHELF_PREVIEW_COUNT);

  const indicator = shelfEl.querySelector('.shelf-page-indicator');
  const prevBtn = shelfEl.querySelector('.js-shelf-prev');
  const nextBtn = shelfEl.querySelector('.js-shelf-next');
  const grid = shelfEl.querySelector('.shelf-grid');

  if (indicator) indicator.textContent = `${curPage + 1}/${totalPages}`;
  if (prevBtn) prevBtn.disabled = curPage <= 0;
  if (nextBtn) nextBtn.disabled = curPage >= totalPages - 1;

  if (grid) {
    grid.innerHTML = previewBooks.map((b, idx) => buildCleanBookCardHtml(b, idx)).join('');
    wireBookCardEvents(grid);
  }
}

function buildCleanBookCardHtml(book, cardIdx = 0) {
  const inStock = book.available_copies > 0;
  return `
    <article class="book-card" data-book-id="${book.id}" style="--card-idx: ${cardIdx % 12};">
      <div class="book-card-top">
        <div class="book-cover-wrap">
          ${renderCoverHtml(book)}
        </div>
        <div class="book-info">
          <div class="book-cat-row">
            <span class="book-category-tag">${escapeHtml(book.category)}</span>
            ${renderRatingBadge(book.rating)}
          </div>
          <h3 class="book-title" title="${escapeHtml(book.title)}">${escapeHtml(book.title)}</h3>
          <p class="book-author">${escapeHtml(book.author)}</p>
          <div class="book-year-subtle">
            <span>${book.publish_year || 'Archive'}</span>
            <span>•</span>
            <span>${escapeHtml(book.shelf_location || 'GEN')}</span>
          </div>
        </div>
      </div>

      <div class="book-card-footer">
        <span class="avail-pill ${inStock ? 'in-stock' : 'out-stock'}">
          ${inStock ? `${book.available_copies} on shelf` : 'Checked Out'}
        </span>
        <button
          class="btn btn-primary btn-xs js-borrow-btn"
          data-id="${book.id}"
          ${!inStock ? 'disabled style="opacity:0.42;cursor:not-allowed;"' : ''}
        >
          Borrow
        </button>
      </div>
    </article>
  `;
}

async function renderSearchBenchmarkDrawer(queryOverride = null) {
  const inputEl = document.getElementById('catalogSearchInput');
  const fieldEl = document.getElementById('catalogSearchField');
  let q = (queryOverride ?? inputEl.value).trim();
  if (!q) {
    q = 'Probabilistic';
    inputEl.value = q;
  }
  const reqField = fieldEl ? fieldEl.value : 'title';
  const benchField = reqField === 'all' ? 'title' : reqField;

  const data = await apiFetch(
    `/api/search/benchmark?q=${encodeURIComponent(q)}&field=${encodeURIComponent(benchField)}`
  );
  const runs = data.benchmarks || [];
  const drawer = document.getElementById('searchBenchmarkDrawer');
  const container = document.getElementById('benchmarkRowsContainer');

  document.getElementById('benchQueryTitle').textContent = `“${q}”`;
  document.getElementById('benchTotalIndexed').textContent = data.total_books_indexed;
  const repEl = document.getElementById('benchRepeatsLabel');
  if (repEl && data.repeats) repEl.textContent = data.repeats;
  const predEl = document.getElementById('benchPredicateBadge');
  if (predEl && data.predicate) predEl.textContent = data.predicate;

  const activeKey = document.getElementById('catalogSearchAlgo').value;
  const minUs = Math.min(...runs.map((r) => Number(r.elapsed_us) || 0.01));
  const maxUs = Math.max(0.01, ...runs.map((r) => Number(r.elapsed_us) || 0.01));

  container.innerHTML = runs
    .map((r) => {
      const us = Number(r.elapsed_us);
      const isFastest = us <= minUs * 1.05;
      const pct = Math.max(6, Math.round((us / maxUs) * 100));
      const speedup = (maxUs / Math.max(0.01, us)).toFixed(1);
      return `
        <div class="bench-row ${r.key === activeKey ? 'active-engine' : ''}" data-bench-key="${escapeHtml(r.key)}"
             title="Click to switch search engine to ${escapeHtml(r.label)}">
          <div class="bench-algo-name">
            <span>${escapeHtml(r.label)}</span>
            ${isFastest ? '<span class="fastest-tag">FASTEST</span>' : ''}
          </div>
          <div><code>${escapeHtml(r.complexity_time)}</code></div>
          <div class="bench-bar-track">
            <div class="bench-bar-fill ${isFastest ? 'fastest' : ''}" data-target-width="${pct}%" style="width:0%"></div>
          </div>
          <div class="bench-time-val">${us.toFixed(2)} µs</div>
          <div class="bench-comp-val">${r.comparisons} steps • ${r.match_count} hit${r.match_count === 1 ? '' : 's'} (${speedup}×)</div>
        </div>
      `;
    })
    .join('');

  drawer.classList.remove('hidden');

  // Animate bar widths from 0 -> target width on next frame
  requestAnimationFrame(() => {
    container.querySelectorAll('.bench-bar-fill').forEach((bar) => {
      bar.style.width = bar.dataset.targetWidth;
    });
  });

  container.querySelectorAll('.bench-row').forEach((row) => {
    row.addEventListener('click', () => {
      document.getElementById('catalogSearchAlgo').value = row.dataset.benchKey;
      loadCatalogView();
    });
  });
}

function renderBookCardsInto(books, container) {
  if (!books.length) {
    container.innerHTML = `
      <div class="card empty-state-sm" style="grid-column: 1 / -1;">
        No volumes matched your query in the selected scope. Try switching Field Scope to “All Fields” or testing another keyword.
      </div>`;
    return;
  }
  container.innerHTML = books.map((b, idx) => buildCleanBookCardHtml(b, idx)).join('');
  wireBookCardEvents(container);
}

function wireBookCardEvents(rootEl) {
  rootEl.querySelectorAll('.book-card').forEach((card) => {
    attachTactileCardMotion(card);
    card.addEventListener('click', (e) => {
      if (e.target.closest('.js-borrow-btn')) {
        e.stopPropagation();
        openBorrowModal(Number(card.dataset.bookId));
        return;
      }
      openBookDetailModal(Number(card.dataset.bookId));
    });
  });
}

/* ==========================================================================
   VIEW 2: Live Reactive Recommendations ("For You")
   ========================================================================== */

function scheduleLiveRecommendationRefresh() {
  if (state.recDebounceTimer) clearTimeout(state.recDebounceTimer);
  state.recDebounceTimer = setTimeout(() => {
    if (state.recMode === 'preferences') {
      runPreferenceRecommendations();
    }
  }, 180);
}

function renderRecBuilderOptions(categories, topKeywords) {
  const catGrid = document.getElementById('recCategorySelector');
  catGrid.innerHTML = categories
    .map((c) => {
      const sel = state.selectedRecCategories.has(c.category);
      return `
        <div class="rec-cat-option ${sel ? 'selected' : ''}" data-cat="${escapeHtml(c.category)}">
          <span>${escapeHtml(c.category)}</span>
          <small>${c.count}</small>
        </div>
      `;
    })
    .join('');

  catGrid.querySelectorAll('.rec-cat-option').forEach((el) => {
    el.addEventListener('click', () => {
      const cat = el.dataset.cat;
      if (state.selectedRecCategories.has(cat)) {
        state.selectedRecCategories.delete(cat);
        el.classList.remove('selected');
      } else {
        state.selectedRecCategories.add(cat);
        el.classList.add('selected');
      }
      scheduleLiveRecommendationRefresh();
    });
  });

  const kwCloud = document.getElementById('recKeywordCloud');
  kwCloud.innerHTML = topKeywords
    .slice(0, 28)
    .map((k) => {
      const sel = state.selectedRecKeywords.has(k.keyword);
      return `
        <button type="button" class="kw-toggle-tag ${sel ? 'selected' : ''}" data-kw="${escapeHtml(k.keyword)}">
          #${escapeHtml(k.keyword)}
        </button>
      `;
    })
    .join('');

  kwCloud.querySelectorAll('.kw-toggle-tag').forEach((btn) => {
    btn.addEventListener('click', () => {
      const kw = btn.dataset.kw;
      if (state.selectedRecKeywords.has(kw)) {
        state.selectedRecKeywords.delete(kw);
        btn.classList.remove('selected');
      } else {
        state.selectedRecKeywords.add(kw);
        btn.classList.add('selected');
      }
      scheduleLiveRecommendationRefresh();
    });
  });
}

function populateSeedBookDropdown() {
  const sel = document.getElementById('recSeedBookSelect');
  const sorted = [...state.allBooks].sort((a, b) => a.title.localeCompare(b.title));
  sel.innerHTML = sorted
    .map(
      (b) =>
        `<option value="${b.id}">${escapeHtml(b.title)} — ${escapeHtml(b.author)} (${escapeHtml(b.category)})</option>`
    )
    .join('');
}

async function runPreferenceRecommendations() {
  const customRaw = document.getElementById('recCustomKeywordsInput').value;
  const customKws = customRaw
    .split(',')
    .map((s) => s.trim().toLowerCase())
    .filter(Boolean);

  const allKws = Array.from(new Set([...state.selectedRecKeywords, ...customKws]));
  const categories = Array.from(state.selectedRecCategories);
  const minRating = parseFloat(document.getElementById('recMinRating').value) || 0;
  const availOnly = document.getElementById('recAvailableOnly').checked;

  const data = await apiFetch('/api/recommend/discover', {
    method: 'POST',
    body: JSON.stringify({
      categories,
      keywords: allKws,
      min_rating: minRating,
      available_only: availOnly,
      limit: 12,
    }),
  });

  renderRecNotice(data.empty_reason, data.fallback_used);
  renderRecommendationCards(data.recommendations);
}

async function runSeedBookRecommendations(seedIdOverride = null) {
  const sel = document.getElementById('recSeedBookSelect');
  if (seedIdOverride) {
    sel.value = String(seedIdOverride);
  }
  const bookId = Number(sel.value);
  if (!bookId) return;

  const data = await apiFetch(`/api/recommend/book/${bookId}?limit=9`);
  const seed = data.seed_book;
  document.getElementById('recSeedBookPreview').innerHTML = `
    Showing volumes sharing subject affinity with <strong>${escapeHtml(seed.title)}</strong> by ${escapeHtml(seed.author)}
    (<code>${escapeHtml(seed.category)}</code>)
  `;

  renderRecNotice(data.empty_reason, false);
  renderRecommendationCards(data.recommendations);
}

function renderRecNotice(emptyReason, fallbackUsed) {
  const banner = document.getElementById('recNoticeBanner');
  if (!banner) return;
  if (emptyReason) {
    banner.innerHTML = `
      <strong>${fallbackUsed ? 'Curator Fallback:' : 'Notice:'}</strong>
      <span>${escapeHtml(emptyReason)}</span>
    `;
    banner.classList.remove('hidden');
  } else {
    banner.classList.add('hidden');
  }
}

function renderRecommendationCards(recItems) {
  const grid = document.getElementById('recResultsGrid');
  if (!recItems.length) {
    grid.innerHTML = `<div class="card empty-state-sm" style="grid-column:1/-1;">No matching recommendations satisfied the active filters. Try lowering the rating floor or resetting filters.</div>`;
    return;
  }

  grid.innerHTML = recItems
    .map(({ book, match_score, reasons }, idx) => {
      const inStock = book.available_copies > 0;
      return `
        <article class="book-card" data-book-id="${book.id}" style="--card-idx: ${idx % 12};">
          <div>
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.7rem;">
              <span class="match-score-pill">${match_score}% Match</span>
              ${renderRatingBadge(book.rating)}
            </div>

            <div class="book-card-top">
              <div class="book-cover-wrap">
                ${renderCoverHtml(book)}
              </div>
              <div class="book-info">
                <span class="book-category-tag">${escapeHtml(book.category)}</span>
                <h3 class="book-title">${escapeHtml(book.title)}</h3>
                <p class="book-author">${escapeHtml(book.author)}</p>
                <div class="book-year-subtle">${book.publish_year || 'Archive'}</div>
              </div>
            </div>

            <div class="reason-box" style="margin-top:0.8rem;">
              ${escapeHtml((reasons || []).join(' • '))}
            </div>
          </div>

          <div class="book-card-footer">
            <span class="avail-pill ${inStock ? 'in-stock' : 'out-stock'}">
              ${inStock ? `${book.available_copies} on shelf` : 'Checked Out'}
            </span>
            <button class="btn btn-primary btn-xs js-borrow-btn" data-id="${book.id}" ${!inStock ? 'disabled' : ''}>
              Borrow
            </button>
          </div>
        </article>
      `;
    })
    .join('');

  wireBookCardEvents(grid);
}

/* ==========================================================================
   Book / Research Paper Detail Modal
   ========================================================================== */

async function openBookDetailModal(bookId) {
  const data = await apiFetch(`/api/books/${bookId}`);
  const b = data.book;
  const recs = data.related_recommendations || [];
  const inStock = b.available_copies > 0;
  const hasPdf = Boolean(b.pdf_available);

  const body = document.getElementById('bookDetailBody');
  body.innerHTML = `
    <div class="detail-hero">
      <div class="detail-cover">
        ${renderCoverHtml(b)}
      </div>
      <div class="detail-meta flex-1">
        <div style="display:flex; align-items:center; gap:0.6rem;">
          <span class="book-category-tag">${escapeHtml(b.category)}</span>
          ${renderRatingBadge(b.rating)}
        </div>
        <h2>${escapeHtml(b.title)}</h2>
        <div style="font-weight:600; color:var(--text-secondary); margin-bottom:0.45rem;">
          By ${escapeHtml(b.author)} • ${b.publish_year} (${escapeHtml(b.publisher)})
        </div>

        <div style="font-size:0.8rem; color:var(--text-muted); margin-bottom:0.65rem;">
          Identifier: <code>${escapeHtml(b.isbn)}</code> • ${b.pages} pages • Shelf <span class="shelf-badge">${escapeHtml(b.shelf_location)}</span>
        </div>

        <p class="detail-synopsis">${escapeHtml(b.description)}</p>

        <div class="kw-strip" style="margin-bottom:1.1rem;">
          ${(b.keywords || []).map((k) => `<span class="kw-chip">#${escapeHtml(k)}</span>`).join('')}
        </div>

        <div style="display:flex; gap:0.6rem; flex-wrap:wrap; align-items:center;">
          <span class="avail-pill ${inStock ? 'in-stock' : 'out-stock'}">
            ${b.available_copies} of ${b.total_copies} copies on shelf
          </span>
          <button class="btn btn-primary btn-sm" id="detailBorrowBtn" ${!inStock ? 'disabled' : ''}>
            Borrow Copy
          </button>
          ${
            hasPdf
              ? `<a href="${escapeHtml(b.openlibrary_key)}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm" style="text-decoration:none;">
                  Open Full Paper (PDF)
                </a>`
              : ''
          }
          <button class="btn btn-secondary btn-sm" id="detailOpenRecStudioBtn">
            Similar Volumes
          </button>
          <button class="btn btn-ghost btn-sm" id="detailEditBookBtn">
            Edit Record
          </button>
        </div>
      </div>
    </div>

    <div style="border-top:1px solid var(--border-light); padding-top:1.05rem;">
      <h3 style="margin:0; font-family:'Newsreader', Georgia, serif; font-size:1.15rem;">Related Volumes in the Archive</h3>
      <div class="detail-related-grid">
        ${recs
          .map(
            (r) => `
            <div class="mini-rec-card" data-rel-id="${r.book.id}">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                <span style="color:var(--accent-primary); font-family:'JetBrains Mono', monospace; font-size:0.71rem; font-weight:600;">${r.match_score}% Match</span>
                ${renderRatingBadge(r.book.rating)}
              </div>
              <div style="font-family:'Newsreader', Georgia, serif; font-weight:600; font-size:0.96rem; margin-bottom:2px;">${escapeHtml(r.book.title)}</div>
              <div style="font-size:0.76rem; color:var(--text-muted);">${escapeHtml(r.book.author)}</div>
            </div>
          `
          )
          .join('')}
      </div>
    </div>
  `;

  body.querySelector('#detailBorrowBtn')?.addEventListener('click', () => {
    closeModal('bookDetailModal');
    openBorrowModal(b.id);
  });

  body.querySelector('#detailEditBookBtn')?.addEventListener('click', () => {
    closeModal('bookDetailModal');
    openEditBookModal(b);
  });

  body.querySelector('#detailOpenRecStudioBtn')?.addEventListener('click', () => {
    closeModal('bookDetailModal');
    switchTab('recommendations');
    setRecMode('book');
    runSeedBookRecommendations(b.id);
  });

  body.querySelectorAll('.mini-rec-card').forEach((el) => {
    el.addEventListener('click', () => openBookDetailModal(Number(el.dataset.relId)));
  });

  openModal('bookDetailModal');
}

/* ==========================================================================
   VIEW 3: Management, Inventory & 1BI USN Circulation
   ========================================================================== */

async function loadCirculation() {
  const statusParam = state.circulationFilter === 'all' ? '' : `?status=${state.circulationFilter}`;
  const data = await apiFetch(`/api/circulation${statusParam}`);
  const tbody = document.getElementById('circulationTbody');
  const records = data.records || [];

  if (!records.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="empty-state-sm">No circulation records in this ledger view.</td></tr>`;
    return;
  }

  tbody.innerHTML = records
    .map((r) => {
      const isBorrowed = r.status === 'borrowed';
      return `
        <tr>
          <td><code>#${r.id}</code></td>
          <td>
            <strong>${escapeHtml(r.book_title)}</strong><br/>
            <small style="color:var(--text-muted); font-family:'JetBrains Mono', monospace;">${escapeHtml(r.book_isbn)}</small>
          </td>
          <td>${escapeHtml(r.borrower_name)}</td>
          <td><code>${escapeHtml(r.borrower_id)}</code></td>
          <td>${escapeHtml(r.borrowed_at.slice(0, 10))}</td>
          <td>${escapeHtml(r.due_date)}</td>
          <td>
            <span class="avail-pill ${isBorrowed ? 'out-stock' : 'in-stock'}">
              ${isBorrowed ? 'Active Loan' : `Returned (${(r.returned_at || '').slice(0, 10)})`}
            </span>
          </td>
          <td>
            ${
              isBorrowed
                ? `<button class="btn btn-primary btn-xs js-return-btn" data-rec="${r.id}">Return Copy</button>`
                : `<span style="color:var(--text-muted); font-size:0.78rem;">Settled</span>`
            }
          </td>
        </tr>
      `;
    })
    .join('');

  tbody.querySelectorAll('.js-return-btn').forEach((btn) => {
    btn.addEventListener('click', async () => {
      try {
        await apiFetch(`/api/circulation/return/${btn.dataset.rec}`, { method: 'POST' });
        showToast('Book copy returned to shelf.');
        await refreshSystemState();
        loadCirculation();
        renderManagementInventory();
        loadCatalogView();
      } catch (err) {
        showToast(err.message, true);
      }
    });
  });
}

function renderManagementInventory() {
  const filterQ = document.getElementById('mgmtFilterInput').value.trim().toLowerCase();
  const sorted = [...state.allBooks].sort((a, b) => a.id - b.id);
  const filtered = sorted.filter((b) => {
    if (!filterQ) return true;
    return (
      b.title.toLowerCase().includes(filterQ) ||
      b.author.toLowerCase().includes(filterQ) ||
      b.isbn.toLowerCase().includes(filterQ) ||
      b.shelf_location.toLowerCase().includes(filterQ) ||
      b.category.toLowerCase().includes(filterQ)
    );
  });

  document.getElementById('mgmtTotalCount').textContent = filtered.length;
  const tbody = document.getElementById('mgmtInventoryTbody');

  tbody.innerHTML = filtered
    .map(
      (b) => `
      <tr>
        <td><code>#${b.id}</code></td>
        <td>
          <strong>${escapeHtml(b.title)}</strong><br/>
          <small style="color:var(--text-muted);">${escapeHtml(b.author)}</small>
        </td>
        <td>${escapeHtml(b.category)}</td>
        <td class="shelf-col-cell">
          <span class="shelf-badge">${escapeHtml(b.shelf_location)}</span>
        </td>
        <td>
          <span class="avail-pill ${b.available_copies > 0 ? 'in-stock' : 'out-stock'}">
            ${b.available_copies} / ${b.total_copies}
          </span>
        </td>
        <td>
          <div style="display:flex; gap:0.38rem;">
            <button class="btn btn-ghost btn-xs js-mgmt-issue" data-id="${b.id}" ${b.available_copies <= 0 ? 'disabled' : ''}>Issue</button>
            <button class="btn btn-ghost btn-xs js-mgmt-edit" data-id="${b.id}">Edit</button>
            <button class="btn btn-danger-ghost btn-xs js-mgmt-del" data-id="${b.id}">Delete</button>
          </div>
        </td>
      </tr>
    `
    )
    .join('');

  tbody.querySelectorAll('.js-mgmt-issue').forEach((btn) => {
    btn.addEventListener('click', () => openBorrowModal(Number(btn.dataset.id)));
  });

  tbody.querySelectorAll('.js-mgmt-edit').forEach((btn) => {
    btn.addEventListener('click', () => {
      const book = state.allBooks.find((x) => x.id === Number(btn.dataset.id));
      if (book) openEditBookModal(book);
    });
  });

  tbody.querySelectorAll('.js-mgmt-del').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = Number(btn.dataset.id);
      const book = state.allBooks.find((x) => x.id === id);
      if (!book || !confirm(`Delete "${book.title}" from the library?`)) return;
      try {
        await apiFetch(`/api/books/${id}`, { method: 'DELETE' });
        showToast(`Removed "${book.title}".`);
        await refreshSystemState();
        renderManagementInventory();
        loadCatalogView();
      } catch (err) {
        showToast(err.message, true);
      }
    });
  });
}

/* ==========================================================================
   New Borrowed Entry Modal (Live Book Autocomplete + Auto-Fill + 1BI USN)
   ========================================================================== */

function openBorrowModal(bookId = null) {
  const searchInput = document.getElementById('borrowBookSearchInput');
  const dropdown = document.getElementById('borrowBookSuggestions');
  dropdown.classList.add('hidden');

  document.getElementById('borrowerName').value = '';
  document.getElementById('borrowerId').value = '1BI';

  if (bookId) {
    const book = state.allBooks.find((b) => b.id === bookId);
    if (book) {
      selectBookForBorrow(book, false);
    }
  } else {
    document.getElementById('borrowBookId').value = '';
    searchInput.value = '';
    document.getElementById('borrowAutoAuthor').value = '';
    document.getElementById('borrowAutoCategory').value = '';
    document.getElementById('borrowAutoIsbn').value = '';
    document.getElementById('borrowAutoShelfStock').value = '';
  }

  openModal('borrowModal');
  setTimeout(() => {
    if (bookId) {
      document.getElementById('borrowerName').focus();
    } else {
      searchInput.focus();
    }
  }, 80);
}

function selectBookForBorrow(book, flash = true) {
  document.getElementById('borrowBookId').value = book.id;
  document.getElementById('borrowBookSearchInput').value = book.title;
  document.getElementById('borrowAutoAuthor').value = book.author;
  document.getElementById('borrowAutoCategory').value = book.category;
  document.getElementById('borrowAutoIsbn').value = book.isbn;
  document.getElementById('borrowAutoShelfStock').value =
    `${book.shelf_location}  •  ${book.available_copies}/${book.total_copies} Available`;

  document.getElementById('borrowBookSuggestions').classList.add('hidden');

  if (flash) {
    const panel = document.getElementById('borrowAutofillPanel');
    panel.classList.add('filled-flash');
    setTimeout(() => panel.classList.remove('filled-flash'), 900);
  }
}

function renderBorrowBookSuggestions(rawQuery) {
  const dropdown = document.getElementById('borrowBookSuggestions');
  const q = rawQuery.trim().toLowerCase();

  const exact = state.allBooks.find((b) => b.title.toLowerCase() === q);
  if (exact) {
    document.getElementById('borrowBookId').value = exact.id;
  } else {
    document.getElementById('borrowBookId').value = '';
  }

  if (!q) {
    dropdown.classList.add('hidden');
    return;
  }

  const matches = state.allBooks
    .filter(
      (b) =>
        b.title.toLowerCase().includes(q) ||
        b.author.toLowerCase().includes(q) ||
        b.isbn.toLowerCase().includes(q) ||
        b.category.toLowerCase().includes(q)
    )
    .slice(0, 8);

  if (!matches.length) {
    dropdown.innerHTML = `<div class="autocomplete-item"><div class="ac-meta">No matching volumes found in catalog.</div></div>`;
    dropdown.classList.remove('hidden');
    return;
  }

  dropdown.innerHTML = matches
    .map((b) => {
      const inStock = b.available_copies > 0;
      return `
        <div class="autocomplete-item" data-ac-id="${b.id}">
          <div class="ac-left">
            <div class="ac-title">${escapeHtml(b.title)}</div>
            <div class="ac-meta">${escapeHtml(b.author)} • ${escapeHtml(b.category)} • Shelf ${escapeHtml(b.shelf_location)}</div>
          </div>
          <span class="avail-pill ${inStock ? 'in-stock' : 'out-stock'}">
            ${inStock ? `${b.available_copies} Avail` : 'Out'}
          </span>
        </div>
      `;
    })
    .join('');

  dropdown.classList.remove('hidden');

  dropdown.querySelectorAll('.autocomplete-item[data-ac-id]').forEach((item) => {
    item.addEventListener('click', () => {
      const picked = state.allBooks.find((x) => x.id === Number(item.dataset.acId));
      if (picked) {
        selectBookForBorrow(picked, true);
        document.getElementById('borrowerName').focus();
      }
    });
  });
}

/* ==========================================================================
   Add / Edit Modals
   ========================================================================== */

function openAddBookModal(prefill = null) {
  document.getElementById('bookFormTitle').textContent = prefill
    ? 'Review Imported Volume'
    : 'Catalog New Title';
  document.getElementById('formBookId').value = '';
  document.getElementById('formTitle').value = prefill?.title || '';
  document.getElementById('formAuthor').value = prefill?.author || '';
  document.getElementById('formIsbn').value = prefill?.isbn || '';
  document.getElementById('formCategory').value = prefill?.category || 'Robotics & Autonomous Systems';
  document.getElementById('formYear').value = prefill?.publish_year || 2024;
  document.getElementById('formPages').value = prefill?.pages || 320;
  document.getElementById('formRating').value = prefill?.rating || 4.4;
  document.getElementById('formShelf').value = prefill?.shelf_location || 'ROB-A-105';
  document.getElementById('formTotalCopies').value = 4;
  document.getElementById('formAvailCopies').value = 4;
  document.getElementById('formPublisher').value = prefill?.publisher || 'MIT Press';
  document.getElementById('formCoverUrl').value = prefill?.cover_url || '';
  document.getElementById('formKeywords').value = (prefill?.keywords || ['robotics', 'artificial intelligence']).join(', ');
  document.getElementById('formDescription').value =
    prefill?.description ||
    (prefill ? `${prefill.title} by ${prefill.author}, imported from Open Library.` : '');
  openModal('bookFormModal');
}

function openEditBookModal(book) {
  document.getElementById('bookFormTitle').textContent = `Edit "${book.title}"`;
  document.getElementById('formBookId').value = book.id;
  document.getElementById('formTitle').value = book.title;
  document.getElementById('formAuthor').value = book.author;
  document.getElementById('formIsbn').value = book.isbn;
  document.getElementById('formCategory').value = book.category;
  document.getElementById('formYear').value = book.publish_year;
  document.getElementById('formPages').value = book.pages;
  document.getElementById('formRating').value = book.rating;
  document.getElementById('formShelf').value = book.shelf_location;
  document.getElementById('formTotalCopies').value = book.total_copies;
  document.getElementById('formAvailCopies').value = book.available_copies;
  document.getElementById('formPublisher').value = book.publisher;
  document.getElementById('formCoverUrl').value = book.cover_url || '';
  document.getElementById('formKeywords').value = (book.keywords || []).join(', ');
  document.getElementById('formDescription').value = book.description || '';
  openModal('bookFormModal');
}

function setRecMode(mode) {
  state.recMode = mode;
  document.querySelectorAll('.rec-mode-btn').forEach((b) => {
    b.classList.toggle('active', b.dataset.recmode === mode);
  });
  document.getElementById('recPreferencesBuilder').classList.toggle('hidden', mode !== 'preferences');
  document.getElementById('recBookBuilder').classList.toggle('hidden', mode !== 'book');
}

/* ==========================================================================
   Event Wiring & Initialization
   ========================================================================== */

document.addEventListener('DOMContentLoaded', async () => {
  initTheme();
  positionNavGlider();
  window.addEventListener('resize', positionNavGlider);

  // Dark / Light mode toggle
  document.getElementById('themeToggleBtn').addEventListener('click', () => {
    const current = document.documentElement.getAttribute('data-theme') || 'light';
    applyTheme(current === 'dark' ? 'light' : 'dark');
  });

  // Surprise Me Serendipity Roll
  const surpriseBtn = document.getElementById('surpriseMeBtn');
  surpriseBtn?.addEventListener('click', () => {
    if (!state.allBooks.length) return;
    surpriseBtn.classList.add('is-rolling');
    setTimeout(() => surpriseBtn.classList.remove('is-rolling'), 460);
    const pick = state.allBooks[Math.floor(Math.random() * state.allBooks.length)];
    openBookDetailModal(pick.id);
  });

  // Scroll Progress + Scroll-to-Top FAB
  const scrollFab = document.getElementById('scrollTopFab');
  window.addEventListener(
    'scroll',
    () => {
      updateScrollProgress();
      scrollFab.classList.toggle('hidden', window.scrollY < 380);
    },
    { passive: true }
  );
  scrollFab.addEventListener('click', () => {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });

  // Global keyboard shortcuts: `/` focuses search, `Escape` closes active modal
  document.addEventListener('keydown', (e) => {
    const tag = document.activeElement?.tagName;
    const inField = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
    if (e.key === '/' && !inField && !e.ctrlKey && !e.metaKey) {
      e.preventDefault();
      switchTab('catalog');
      document.getElementById('catalogSearchInput')?.focus();
    } else if (e.key === 'Escape') {
      document.querySelectorAll('.modal-backdrop:not(.hidden)').forEach((m) => m.classList.add('hidden'));
    }
  });

  // Hero Curator Deck controls & hover pause
  document.getElementById('heroDeckPrevBtn')?.addEventListener('click', () => {
    setHeroDeckIndex(state.heroDeckIndex - 1);
  });
  document.getElementById('heroDeckNextBtn')?.addEventListener('click', () => {
    setHeroDeckIndex(state.heroDeckIndex + 1);
  });
  const curatorStage = document.getElementById('heroCuratorStage');
  curatorStage?.addEventListener('mouseenter', () => {
    state.heroDeckPaused = true;
  });
  curatorStage?.addEventListener('mouseleave', () => {
    state.heroDeckPaused = false;
  });

  // Primary nav tabs
  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });

  document.getElementById('brandHomeBtn').addEventListener('click', () => {
    switchTab('catalog');
    document.getElementById('catalogSearchInput').value = '';
    setCategoryView('all');
  });

  // Quick-Query Prompt Chips
  document.querySelectorAll('.prompt-chip').forEach((chip) => {
    chip.addEventListener('click', () => {
      const inputEl = document.getElementById('catalogSearchInput');
      const fieldEl = document.getElementById('catalogSearchField');
      inputEl.value = chip.dataset.q || '';
      if (fieldEl && chip.dataset.field) {
        fieldEl.value = chip.dataset.field;
      }
      loadCatalogView();
    });
  });

  // Spotlight Wing Cards click -> Jump directly to that category
  document.querySelectorAll('.spotlight-card').forEach((card) => {
    card.addEventListener('click', () => {
      setCategoryView(card.dataset.jumpCat, true);
    });
  });

  // Back to All Wings button
  document.getElementById('backToShelvesBtn').addEventListener('click', () => {
    document.getElementById('catalogSearchInput').value = '';
    setCategoryView('all');
  });

  // Modal close buttons & backdrop click
  document.querySelectorAll('[data-close]').forEach((btn) => {
    btn.addEventListener('click', () => closeModal(btn.dataset.close));
  });
  document.querySelectorAll('.modal-backdrop').forEach((backdrop) => {
    backdrop.addEventListener('click', (e) => {
      if (e.target === backdrop) backdrop.classList.add('hidden');
    });
  });

  // Catalog search (live debounced + explicit submit) & benchmark controls
  const searchInputEl = document.getElementById('catalogSearchInput');
  document.getElementById('catalogSearchBtn').addEventListener('click', loadCatalogView);
  searchInputEl.addEventListener('input', () => {
    if (state.searchDebounceTimer) clearTimeout(state.searchDebounceTimer);
    state.searchDebounceTimer = setTimeout(() => {
      loadCatalogView();
    }, 210);
  });
  searchInputEl.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      if (state.searchDebounceTimer) clearTimeout(state.searchDebounceTimer);
      loadCatalogView();
    }
  });

  document.getElementById('compareSearchTimesHeroBtn').addEventListener('click', async () => {
    if (!searchInputEl.value.trim()) {
      searchInputEl.value = 'Probabilistic';
    }
    document.getElementById('searchBenchmarkDrawer').classList.remove('hidden');
    await loadCatalogView();
    document.getElementById('focusedViewBar').scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  document.getElementById('toggleBenchmarkDrawerBtn').addEventListener('click', async () => {
    const drawer = document.getElementById('searchBenchmarkDrawer');
    if (drawer.classList.contains('hidden')) {
      await renderSearchBenchmarkDrawer();
    } else {
      drawer.classList.add('hidden');
    }
  });
  document.getElementById('closeBenchmarkDrawerBtn').addEventListener('click', () => {
    document.getElementById('searchBenchmarkDrawer').classList.add('hidden');
  });
  document.getElementById('catalogClearBtn').addEventListener('click', () => {
    searchInputEl.value = '';
    loadCatalogView();
  });
  document.getElementById('catalogSearchAlgo').addEventListener('change', () => {
    if (searchInputEl.value.trim()) loadCatalogView();
  });
  document.getElementById('catalogSearchField')?.addEventListener('change', () => {
    if (searchInputEl.value.trim()) loadCatalogView();
  });
  document.getElementById('catalogAvailableOnly').addEventListener('change', loadCatalogView);
  document.getElementById('catalogSortSelect').addEventListener('change', loadCatalogView);

  // Recommendations Studio
  document.querySelectorAll('.rec-mode-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      setRecMode(btn.dataset.recmode);
      if (btn.dataset.recmode === 'book') {
        runSeedBookRecommendations();
      } else {
        runPreferenceRecommendations();
      }
    });
  });
  document.getElementById('recGenerateBtn').addEventListener('click', runPreferenceRecommendations);
  document.getElementById('recMinRating').addEventListener('change', scheduleLiveRecommendationRefresh);
  document.getElementById('recAvailableOnly').addEventListener('change', scheduleLiveRecommendationRefresh);
  document.getElementById('recCustomKeywordsInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') runPreferenceRecommendations();
  });
  document.getElementById('recResetBtn').addEventListener('click', () => {
    state.selectedRecCategories.clear();
    state.selectedRecKeywords.clear();
    document.getElementById('recCustomKeywordsInput').value = '';
    document.getElementById('recMinRating').value = '0';
    document.getElementById('recAvailableOnly').checked = false;
    renderRecBuilderOptions(sortCategoryObjects(state.stats.categories), state.stats.top_keywords);
    runPreferenceRecommendations();
  });
  document.getElementById('recRunSeedBookBtn').addEventListener('click', () =>
    runSeedBookRecommendations()
  );
  document.getElementById('recSeedBookSelect').addEventListener('change', () =>
    runSeedBookRecommendations()
  );

  // Management & Circulation Buttons
  document.getElementById('openAddBookHeaderBtn').addEventListener('click', () => openAddBookModal());
  document.getElementById('openAddBookMgmtBtn').addEventListener('click', () => openAddBookModal());
  document.getElementById('openNewBorrowEntryBtn').addEventListener('click', () => openBorrowModal(null));
  document.getElementById('openBorrowDeskBtn').addEventListener('click', () => openBorrowModal(null));
  document.getElementById('mgmtFilterInput').addEventListener('input', renderManagementInventory);

  // Live Autocomplete in Borrow Modal
  const borrowSearchInput = document.getElementById('borrowBookSearchInput');
  borrowSearchInput.addEventListener('input', (e) => {
    renderBorrowBookSuggestions(e.target.value);
  });
  borrowSearchInput.addEventListener('focus', (e) => {
    if (e.target.value.trim() && !document.getElementById('borrowBookId').value) {
      renderBorrowBookSuggestions(e.target.value);
    }
  });
  document.addEventListener('click', (e) => {
    if (!e.target.closest('.autocomplete-container')) {
      document.getElementById('borrowBookSuggestions')?.classList.add('hidden');
    }
  });

  // 1BI Prefilled Standard USN Guard & Quick Branch Chips
  const usnInput = document.getElementById('borrowerId');
  usnInput.addEventListener('input', () => {
    let val = usnInput.value.toUpperCase().replace(/[^A-Z0-9]/g, '');
    if (!val.startsWith('1BI')) {
      val = '1BI' + val.replace(/^1?B?I?/, '');
    }
    usnInput.value = val;
  });

  document.querySelectorAll('.usn-chip').forEach((chip) => {
    chip.addEventListener('click', () => {
      const branchCode = chip.dataset.branch;
      const current = usnInput.value.toUpperCase();
      const trailingDigits = current.match(/(\d{1,3})$/);
      const suffix = trailingDigits && current.length > 7 ? trailingDigits[1] : '';
      usnInput.value = `1BI${branchCode}${suffix}`;
      usnInput.focus();
    });
  });

  document.querySelectorAll('#circulationFilterTabs .seg-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.circulationFilter = btn.dataset.status;
      document.querySelectorAll('#circulationFilterTabs .seg-btn').forEach((b) =>
        b.classList.remove('active')
      );
      btn.classList.add('active');
      loadCirculation();
    });
  });

  // Add/Edit Book Form submit
  document.getElementById('bookForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const editId = document.getElementById('formBookId').value;
    const payload = {
      title: document.getElementById('formTitle').value.trim(),
      author: document.getElementById('formAuthor').value.trim(),
      isbn: document.getElementById('formIsbn').value.trim(),
      category: document.getElementById('formCategory').value.trim(),
      publish_year: Number(document.getElementById('formYear').value),
      pages: Number(document.getElementById('formPages').value),
      rating: Number(document.getElementById('formRating').value),
      shelf_location: document.getElementById('formShelf').value.trim(),
      total_copies: Number(document.getElementById('formTotalCopies').value),
      available_copies: Number(document.getElementById('formAvailCopies').value),
      publisher: document.getElementById('formPublisher').value.trim(),
      cover_url: document.getElementById('formCoverUrl').value.trim(),
      keywords: document.getElementById('formKeywords').value,
      description: document.getElementById('formDescription').value.trim(),
    };

    try {
      if (editId) {
        await apiFetch(`/api/books/${editId}`, { method: 'PUT', body: JSON.stringify(payload) });
        showToast('Catalog record updated.');
      } else {
        await apiFetch('/api/books', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Volume cataloged into archive.');
      }
      closeModal('bookFormModal');
      await refreshSystemState();
      loadCatalogView();
      renderManagementInventory();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Borrow Form submit (validates selected book + 1BI USN format)
  document.getElementById('borrowForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const bookId = Number(document.getElementById('borrowBookId').value);
    if (!bookId) {
      showToast('Please select a suggested book from the dropdown first.', true);
      document.getElementById('borrowBookSearchInput').focus();
      return;
    }

    const usn = document.getElementById('borrowerId').value.trim().toUpperCase();
    if (!/^1BI\d{2}[A-Z]{2,3}\d{3}$/.test(usn)) {
      showToast('Please enter a valid Student USN like 1BI25RI007 or 1BI24CS100.', true);
      document.getElementById('borrowerId').focus();
      return;
    }

    const payload = {
      book_id: bookId,
      borrower_name: document.getElementById('borrowerName').value.trim(),
      borrower_id: usn,
      days: Number(document.getElementById('borrowDays').value),
    };
    try {
      await apiFetch('/api/circulation/borrow', { method: 'POST', body: JSON.stringify(payload) });
      closeModal('borrowModal');
      showToast(`Issued to ${payload.borrower_name} (${payload.borrower_id}).`);
      await refreshSystemState();
      loadCatalogView();
      loadCirculation();
      renderManagementInventory();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Live Open Library Web Importer
  document.getElementById('openWebImportModalBtn').addEventListener('click', () => {
    openModal('webImportModal');
  });
  document.getElementById('webLookupBtn').addEventListener('click', runWebLookup);
  document.getElementById('webLookupInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') runWebLookup();
  });

  // Initial load
  try {
    await refreshSystemState();
    await loadCatalogView();
  } catch (err) {
    showToast(`Failed to load library: ${err.message}`, true);
  }
});

async function runWebLookup() {
  const q = document.getElementById('webLookupInput').value.trim();
  if (q.length < 2) return;
  const listEl = document.getElementById('webLookupResults');
  listEl.innerHTML = `<div class="empty-state-sm">Querying Open Library for “${escapeHtml(q)}”…</div>`;

  try {
    const data = await apiFetch(`/api/openlibrary/lookup?q=${encodeURIComponent(q)}`);
    const items = data.results || [];
    if (!items.length) {
      listEl.innerHTML = `<div class="empty-state-sm">No bibliographic records found.</div>`;
      return;
    }
    listEl.innerHTML = items
      .map(
        (item, idx) => `
        <div class="web-item">
          <div>
            <strong>${escapeHtml(item.title)}</strong>
            <div style="font-size:0.8rem; color:var(--text-secondary);">
              ${escapeHtml(item.author)} • ${item.publish_year} • ISBN ${escapeHtml(item.isbn)}
            </div>
            <div style="font-size:0.74rem; color:var(--text-muted);">
              Subjects: ${(item.keywords || []).map(escapeHtml).join(', ')}
            </div>
          </div>
          <button type="button" class="btn btn-primary btn-sm js-import-web-item" data-idx="${idx}">
            Import
          </button>
        </div>
      `
      )
      .join('');

    listEl.querySelectorAll('.js-import-web-item').forEach((btn) => {
      btn.addEventListener('click', () => {
        const picked = items[Number(btn.dataset.idx)];
        closeModal('webImportModal');
        openAddBookModal(picked);
      });
    });
  } catch (err) {
    listEl.innerHTML = `<div class="empty-state-sm" style="color:var(--rose);">${escapeHtml(err.message)}</div>`;
  }
}
