CREATE TABLE IF NOT EXISTS users (
    id          BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    username    VARCHAR(128) DEFAULT '',
    full_name   VARCHAR(255) NOT NULL,
    role        VARCHAR(32) NOT NULL DEFAULT 'team'
                CHECK (role IN ('boss', 'team', 'peer', 'partner')),
    department  VARCHAR(128) DEFAULT 'Онлайн-продажи',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);

CREATE TABLE IF NOT EXISTS messages (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    direction       VARCHAR(8) NOT NULL CHECK (direction IN ('in', 'out')),
    input_type      VARCHAR(16) NOT NULL DEFAULT 'text' CHECK (input_type IN ('text', 'voice')),
    text            TEXT NOT NULL,
    action_type     VARCHAR(32) CHECK (action_type IN ('auto_reply', 'need_approval', 'escalate', 'manual')),
    risk_level      VARCHAR(16) DEFAULT 'low',
    confidence      DOUBLE PRECISION,
    sources         JSONB NOT NULL DEFAULT '[]'::jsonb,
    time_saved_sec  INTEGER NOT NULL DEFAULT 0,
    latency_ms      INTEGER NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_messages_user_time ON messages(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS approval_queue (
    id                BIGSERIAL PRIMARY KEY,
    message_id        BIGINT NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    recipient_tg_id   BIGINT NOT NULL,
    target_role       VARCHAR(32) NOT NULL,
    draft_text        TEXT NOT NULL,
    risk_level        VARCHAR(16) NOT NULL DEFAULT 'medium',
    summary_for_boss  TEXT NOT NULL,
    status            VARCHAR(32) NOT NULL DEFAULT 'pending'
                      CHECK (status IN ('pending', 'snoozed', 'approved', 'approved_voice', 'edited', 'rejected')),
    boss_tg_msg_id    BIGINT,
    remind_at         TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at       TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_approval_status ON approval_queue(status);

CREATE TABLE IF NOT EXISTS tov_examples (
    id           BIGSERIAL PRIMARY KEY,
    target_role  VARCHAR(32) NOT NULL CHECK (target_role IN ('team', 'peer', 'partner')),
    ai_draft     TEXT NOT NULL,
    boss_final   TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS weekly_campaigns (
    id                BIGSERIAL PRIMARY KEY,
    campaign_type     VARCHAR(32) NOT NULL DEFAULT 'weekly' CHECK (campaign_type IN ('weekly', 'broadcast', 'nudge')),
    week_label        VARCHAR(128) NOT NULL,
    target_role       VARCHAR(32) NOT NULL,
    generated_text    TEXT NOT NULL,
    is_voice          BOOLEAN NOT NULL DEFAULT FALSE,
    status            VARCHAR(32) NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved', 'sent')),
    recipients_count  INTEGER NOT NULL DEFAULT 0,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS pulse_responses (
    id           BIGSERIAL PRIMARY KEY,
    campaign_id  BIGINT REFERENCES weekly_campaigns(id) ON DELETE CASCADE,
    user_id      BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reaction     VARCHAR(32) NOT NULL CHECK (reaction IN ('charged', 'clear', 'question', 'blocker')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS kb_documents (
    id           BIGSERIAL PRIMARY KEY,
    filename     VARCHAR(255) NOT NULL,
    acl_role     VARCHAR(32) NOT NULL CHECK (acl_role IN ('team', 'peer', 'partner')),
    chunks_count INTEGER NOT NULL DEFAULT 0,
    uploaded_by  BIGINT REFERENCES users(id),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS boss_settings (
    id                    INTEGER PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    boss_name             VARCHAR(255) NOT NULL DEFAULT 'Алексей Морозов',
    style_prompt          TEXT NOT NULL,
    auto_reply_threshold  DOUBLE PRECISION NOT NULL DEFAULT 0.78 CHECK (auto_reply_threshold BETWEEN 0.50 AND 0.95),
    voice_enabled         BOOLEAN NOT NULL DEFAULT TRUE,
    dnd_enabled           BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
