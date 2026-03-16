CREATE DATABASE engagement_db;
\c engagement_db;

CREATE SCHEMA IF NOT EXISTS event_platform;

CREATE TABLE event_platform.events (
    id                SERIAL PRIMARY KEY,
    name              VARCHAR(200) NOT NULL,
    slug              VARCHAR(100) UNIQUE NOT NULL,
    required_hashtags TEXT[],
    required_mentions TEXT[],
    allowed_platforms TEXT[],
    post_start        TIMESTAMPTZ NOT NULL,
    post_end          TIMESTAMPTZ NOT NULL,
    is_active         BOOLEAN DEFAULT TRUE,
    created_at        TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE event_platform.participants (
    id                 SERIAL PRIMARY KEY,
    event_id           INT NOT NULL REFERENCES event_platform.events(id),
    full_name          VARCHAR(200) NOT NULL,
    email              VARCHAR(200) NOT NULL,
    twitter_username   VARCHAR(100),
    instagram_username VARCHAR(100),
    tiktok_username    VARCHAR(100),
    facebook_username  VARCHAR(100),
    registered_at      TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (event_id, email)
);

CREATE TABLE event_platform.submissions (
    id                         SERIAL PRIMARY KEY,
    event_id                   INT NOT NULL REFERENCES event_platform.events(id),
    participant_id             INT NOT NULL REFERENCES event_platform.participants(id),
    platform                   VARCHAR(20) NOT NULL,
    post_url                   TEXT NOT NULL,
    post_id                    VARCHAR(200),
    post_author                VARCHAR(100),
    status                     VARCHAR(20) DEFAULT 'pending',
    verified_at                TIMESTAMPTZ,
    rejection_reason           TEXT,
    has_required_hashtag       BOOLEAN DEFAULT FALSE,
    has_required_mention       BOOLEAN DEFAULT FALSE,
    posted_after_start         BOOLEAN DEFAULT FALSE,
    is_from_registered_account BOOLEAN DEFAULT FALSE,
    submitted_at               TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (event_id, participant_id, platform)
);

CREATE TABLE event_platform.engagement_snapshots (
    id            BIGSERIAL PRIMARY KEY,
    submission_id INT NOT NULL REFERENCES event_platform.submissions(id),
    like_count    INT DEFAULT 0,
    comment_count INT DEFAULT 0,
    share_count   INT DEFAULT 0,
    view_count    BIGINT DEFAULT 0,
    save_count    INT DEFAULT 0,
    snapshot_at   TIMESTAMPTZ NOT NULL,
    snapshot_hour TIMESTAMPTZ NOT NULL,
    UNIQUE (submission_id, snapshot_hour)
);

CREATE INDEX idx_submissions_event_status
    ON event_platform.submissions(event_id, status);

CREATE INDEX idx_engagement_submission_time
    ON event_platform.engagement_snapshots(submission_id, snapshot_at DESC);

INSERT INTO event_platform.events
    (name, slug, required_hashtags, required_mentions, allowed_platforms, post_start, post_end)
VALUES (
    'Demo Campaign 2026', 'demo-campaign-2026',
    ARRAY['#DemoCampaign2026'], ARRAY['@brandofficial'],
    ARRAY['twitter','instagram','tiktok','facebook'],
    NOW() - INTERVAL '1 day', NOW() + INTERVAL '7 days'
);
