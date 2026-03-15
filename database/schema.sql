-- Fashion Report — SQLite schema (PostgreSQL-portable via SQLAlchemy)
-- Source of truth for all tables. Run via: database/db.py create_all()

-- ── TRENDS ───────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS trends (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    slug            TEXT UNIQUE NOT NULL,
    display_name    TEXT NOT NULL,
    category        TEXT NOT NULL CHECK (category IN (
                        'Colors', 'Fabrics', 'Silhouettes', 'Patterns',
                        'Aesthetics', 'Brands', 'Accessories'
                    )),
    gender_segment  TEXT NOT NULL CHECK (gender_segment IN (
                        'Womenswear', 'Menswear', 'Unisex', 'Accessories'
                    )),
    first_seen_date DATE NOT NULL,
    last_updated    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_active       BOOLEAN DEFAULT 1
);

-- ── TREND SCORES (one row per trend per day) ─────────────────────────────────

CREATE TABLE IF NOT EXISTS trend_scores (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    trend_id         INTEGER NOT NULL REFERENCES trends(id) ON DELETE CASCADE,
    score_date       DATE NOT NULL,
    raw_score        REAL NOT NULL DEFAULT 0.0,
    frequency_score  REAL DEFAULT 0.0,
    engagement_score REAL DEFAULT 0.0,
    velocity_score   REAL DEFAULT 0.0,
    authority_score  REAL DEFAULT 0.0,
    lifecycle_stage  TEXT NOT NULL DEFAULT 'Emerging' CHECK (lifecycle_stage IN (
                         'Emerging', 'Rising', 'Peak', 'Declining'
                     )),
    mention_count    INTEGER DEFAULT 0,
    ai_description   TEXT,
    UNIQUE (trend_id, score_date)
);

-- ── RAW DATA POINTS ───────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS raw_data_points (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    trend_id         INTEGER REFERENCES trends(id) ON DELETE SET NULL,
    source_name      TEXT NOT NULL,
    source_url       TEXT,
    scraped_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    raw_keyword      TEXT NOT NULL,
    context_text     TEXT,
    engagement_value INTEGER DEFAULT 0,
    source_authority REAL DEFAULT 0.5
);

-- ── IMAGES ───────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS images (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    trend_id         INTEGER REFERENCES trends(id) ON DELETE SET NULL,
    source_url       TEXT NOT NULL,
    source_domain    TEXT NOT NULL DEFAULT 'unknown',
    local_path       TEXT NOT NULL,
    file_hash        TEXT UNIQUE NOT NULL,
    phash            TEXT,
    width            INTEGER,
    height           INTEGER,
    dominant_colors  TEXT,          -- JSON array: [{hex, name, weight}]
    image_type       TEXT DEFAULT 'unknown' CHECK (image_type IN (
                         'street_style', 'editorial', 'model_shot',
                         'lookbook', 'thumbnail', 'unknown'
                     )),
    is_real_photo    BOOLEAN DEFAULT 1,
    cached_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_used_date   DATE
);

-- ── IMAGE SELECTION LOG ───────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS image_selection_log (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id        INTEGER REFERENCES reports(id) ON DELETE CASCADE,
    trend_id         INTEGER REFERENCES trends(id) ON DELETE CASCADE,
    image_id         INTEGER REFERENCES images(id) ON DELETE CASCADE,
    res_score        REAL DEFAULT 0.0,
    comp_score       REAL DEFAULT 0.0,
    auth_score       REAL DEFAULT 0.0,
    aesthetic_score  REAL DEFAULT 0.0,
    diversity_bonus  REAL DEFAULT 0.0,
    final_score      REAL DEFAULT 0.0,
    selected         BOOLEAN DEFAULT 0,
    grid_position    INTEGER,        -- 0-8, NULL if not selected
    rejection_reason TEXT,
    logged_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ── REPORTS ──────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS reports (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    issue_number     INTEGER NOT NULL,
    report_date      DATE NOT NULL,
    season_label     TEXT NOT NULL,
    pdf_path         TEXT,
    html_path        TEXT,
    trend_count      INTEGER DEFAULT 0,
    generated_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    sent_at          TIMESTAMP
);

-- ── REPORT TRENDS ─────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS report_trends (
    report_id        INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    trend_id         INTEGER NOT NULL REFERENCES trends(id) ON DELETE CASCADE,
    section_order    INTEGER NOT NULL,
    score_at_publish REAL,
    lifecycle_at_pub TEXT,
    PRIMARY KEY (report_id, trend_id)
);

-- ── COLOR PALETTES ────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS color_palettes (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id        INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    hex_code         TEXT NOT NULL,
    color_name       TEXT,
    palette_category TEXT DEFAULT 'neutral' CHECK (palette_category IN (
                         'neutral', 'bold', 'pastel', 'earth'
                     )),
    palette_rank     INTEGER NOT NULL,
    trend_ids        TEXT,           -- JSON array of trend IDs
    ai_pairing_note  TEXT
);

-- ── SKIN TYPE COLOR ASSIGNMENTS ───────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS skin_type_colors (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id        INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    skin_type        TEXT NOT NULL CHECK (skin_type IN (
                         'fair_cool', 'fair_warm',
                         'medium_cool', 'medium_warm', 'medium_olive',
                         'deep_cool', 'deep_warm', 'deep_neutral'
                     )),
    hex_code         TEXT NOT NULL,
    color_name       TEXT,
    trend_id         INTEGER REFERENCES trends(id),
    affinity_score   REAL,
    rank_in_type     INTEGER,
    ai_styling_line  TEXT
);

-- ── SUBSCRIBERS ──────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS subscribers (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    email               TEXT UNIQUE NOT NULL,
    name                TEXT,
    gender_pref         TEXT DEFAULT 'All' CHECK (gender_pref IN (
                             'Womenswear', 'Menswear', 'Unisex', 'All'
                         )),
    skin_type           TEXT CHECK (skin_type IN (
                             'fair_cool', 'fair_warm',
                             'medium_cool', 'medium_warm', 'medium_olive',
                             'deep_cool', 'deep_warm', 'deep_neutral', NULL
                         )),
    subscribed_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    unsubscribe_token   TEXT UNIQUE NOT NULL,
    is_active           BOOLEAN DEFAULT 1,
    last_email_sent     TIMESTAMP
);

-- ── EMAIL LOG ────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS email_log (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    subscriber_id    INTEGER REFERENCES subscribers(id) ON DELETE SET NULL,
    report_id        INTEGER REFERENCES reports(id) ON DELETE SET NULL,
    email_type       TEXT NOT NULL CHECK (email_type IN ('welcome', 'monthly', 'alert')),
    sent_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status           TEXT DEFAULT 'sent' CHECK (status IN ('sent', 'failed', 'bounced')),
    error_message    TEXT
);

-- ── ALERTS ───────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS alerts (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    trend_id         INTEGER REFERENCES trends(id) ON DELETE CASCADE,
    alert_type       TEXT NOT NULL CHECK (alert_type IN (
                         'score_jump', 'new_keyword', 'lifecycle_change', 'weekly_summary'
                     )),
    alert_message    TEXT NOT NULL,
    triggered_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    sent_at          TIMESTAMP,
    delta_value      REAL
);

-- ── INDEXES ──────────────────────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_trend_scores_date     ON trend_scores(score_date);
CREATE INDEX IF NOT EXISTS idx_trend_scores_trend    ON trend_scores(trend_id);
CREATE INDEX IF NOT EXISTS idx_raw_data_source       ON raw_data_points(source_name, scraped_at);
CREATE INDEX IF NOT EXISTS idx_raw_data_trend        ON raw_data_points(trend_id);
CREATE INDEX IF NOT EXISTS idx_images_trend          ON images(trend_id);
CREATE INDEX IF NOT EXISTS idx_images_hash           ON images(file_hash);
CREATE INDEX IF NOT EXISTS idx_subscribers_active    ON subscribers(is_active);
CREATE INDEX IF NOT EXISTS idx_alerts_pending        ON alerts(sent_at) WHERE sent_at IS NULL;
