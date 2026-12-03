-- PostgreSQL 14+ schema for the short-drama backend.  psql -f sql/schema.sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE users (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  device_id VARCHAR(128) NOT NULL UNIQUE,
  platform VARCHAR(16) NOT NULL CHECK (platform IN ('android','ios')),
  device_model VARCHAR(128),
  app_version VARCHAR(32),
  nickname VARCHAR(32) NOT NULL,
  avatar_url VARCHAR(512),
  gender VARCHAR(8) CHECK (gender IN ('male','female','other')),
  bio VARCHAR(200),
  points_balance BIGINT NOT NULL DEFAULT 0,
  total_earned BIGINT NOT NULL DEFAULT 0,
  total_spent BIGINT NOT NULL DEFAULT 0,
  vip_until TIMESTAMPTZ,
  token_version INT NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_login_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_users_balance_nonneg CHECK (points_balance >= 0)
);

CREATE TABLE point_transactions (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  amount INT NOT NULL CHECK (amount <> 0),
  type VARCHAR(24) NOT NULL CHECK (type IN ('DAILY_CHECKIN','WATCH_AD','UNLOCK_EPISODE','ADMIN_ADJUST')),
  reference_id VARCHAR(64),
  description VARCHAR(255),
  balance_after BIGINT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_point_tx_user_created ON point_transactions (user_id, created_at DESC, id DESC);

CREATE TABLE checkin_rewards (
  day INT PRIMARY KEY CHECK (day BETWEEN 1 AND 7),
  points INT NOT NULL CHECK (points > 0)
);

CREATE TABLE checkins (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  checkin_date DATE NOT NULL,            -- local date (UTC+7)
  streak_day INT NOT NULL CHECK (streak_day BETWEEN 1 AND 7),
  points INT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT uq_checkin_user_date UNIQUE (user_id, checkin_date)
);

CREATE TABLE ad_rewards (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  ad_network VARCHAR(32) NOT NULL,
  ad_unit_id VARCHAR(128) NOT NULL,
  transaction_id VARCHAR(128) NOT NULL,
  points INT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT uq_ad_network_txn UNIQUE (ad_network, transaction_id)
);
CREATE INDEX ix_ad_rewards_user_created ON ad_rewards (user_id, created_at DESC);

CREATE TABLE categories (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name VARCHAR(64) NOT NULL,
  slug VARCHAR(64) NOT NULL UNIQUE,
  sort_order INT NOT NULL DEFAULT 0
);

CREATE TABLE tags (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name VARCHAR(64) NOT NULL,
  slug VARCHAR(64) NOT NULL UNIQUE
);

CREATE TABLE dramas (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  title VARCHAR(200) NOT NULL,
  slug VARCHAR(220) NOT NULL UNIQUE,
  description TEXT,
  cover_vertical_url VARCHAR(512),      -- 9:16 poster
  cover_horizontal_url VARCHAR(512),
  release_year INT,
  status VARCHAR(12) NOT NULL DEFAULT 'ONGOING' CHECK (status IN ('ONGOING','COMPLETED')),
  total_episodes INT NOT NULL DEFAULT 0,
  views_count BIGINT NOT NULL DEFAULT 0,
  likes_count BIGINT NOT NULL DEFAULT 0,
  rating NUMERIC(3,1) NOT NULL DEFAULT 0,
  is_hot BOOLEAN NOT NULL DEFAULT false,
  is_recommended BOOLEAN NOT NULL DEFAULT false,
  banner_rank INT,                      -- NOT NULL => appears in the discover slider
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_dramas_views ON dramas (views_count DESC);
CREATE INDEX ix_dramas_created ON dramas (created_at DESC);
CREATE INDEX ix_dramas_status ON dramas (status);
CREATE INDEX ix_dramas_banner ON dramas (banner_rank) WHERE banner_rank IS NOT NULL;
CREATE INDEX ix_dramas_title_trgm ON dramas USING gin (lower(title) gin_trgm_ops);

CREATE TABLE drama_categories (
  drama_id BIGINT NOT NULL REFERENCES dramas(id) ON DELETE CASCADE,
  category_id BIGINT NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
  PRIMARY KEY (drama_id, category_id)
);
CREATE INDEX ix_drama_categories_cat ON drama_categories (category_id, drama_id);

CREATE TABLE drama_tags (
  drama_id BIGINT NOT NULL REFERENCES dramas(id) ON DELETE CASCADE,
  tag_id BIGINT NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
  PRIMARY KEY (drama_id, tag_id)
);
CREATE INDEX ix_drama_tags_tag ON drama_tags (tag_id, drama_id);

CREATE TABLE drama_people (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  drama_id BIGINT NOT NULL REFERENCES dramas(id) ON DELETE CASCADE,
  name VARCHAR(128) NOT NULL,
  role VARCHAR(16) NOT NULL CHECK (role IN ('ACTOR','DIRECTOR'))
);
CREATE INDEX ix_drama_people_drama ON drama_people (drama_id);

CREATE TABLE episodes (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  drama_id BIGINT NOT NULL REFERENCES dramas(id) ON DELETE CASCADE,
  episode_number INT NOT NULL,
  title VARCHAR(200),
  video_url VARCHAR(1024) NOT NULL,     -- HLS .m3u8 or MP4
  duration_seconds INT NOT NULL DEFAULT 0,
  thumbnail_url VARCHAR(512),
  is_free BOOLEAN NOT NULL DEFAULT false,
  unlock_points INT NOT NULL DEFAULT 0,
  views_count BIGINT NOT NULL DEFAULT 0,
  CONSTRAINT uq_episode_drama_number UNIQUE (drama_id, episode_number)
);

CREATE TABLE user_unlocked_episodes (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  episode_id BIGINT NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
  drama_id BIGINT NOT NULL REFERENCES dramas(id) ON DELETE CASCADE,
  points_spent INT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT uq_unlock_user_episode UNIQUE (user_id, episode_id)
);
CREATE INDEX ix_unlock_user_drama ON user_unlocked_episodes (user_id, drama_id);

CREATE TABLE favorites (
  user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  drama_id BIGINT NOT NULL REFERENCES dramas(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, drama_id)
);
CREATE INDEX ix_favorites_user_created ON favorites (user_id, created_at DESC);

CREATE TABLE watch_histories (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  drama_id BIGINT NOT NULL REFERENCES dramas(id) ON DELETE CASCADE,
  episode_id BIGINT NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
  watched_seconds INT NOT NULL DEFAULT 0,
  total_seconds INT NOT NULL DEFAULT 0,
  view_counted_episode_id BIGINT,       -- last episode whose view was already counted
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT uq_history_user_drama UNIQUE (user_id, drama_id)
);
CREATE INDEX ix_history_user_updated ON watch_histories (user_id, updated_at DESC);
