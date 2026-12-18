CREATE EXTENSION IF NOT EXISTS postgis
-- statement
CREATE EXTENSION IF NOT EXISTS pg_trgm
-- statement
CREATE TABLE videos (
 id text PRIMARY KEY, title text NOT NULL, service_id text, category text NOT NULL,
 city text, lat double precision, lon double precision,
 location geography(Point,4326) GENERATED ALWAYS AS
 (CASE WHEN lat IS NOT NULL AND lon IS NOT NULL THEN ST_SetSRID(ST_MakePoint(lon,lat),4326)::geography END) STORED,
 status text NOT NULL DEFAULT 'queued', local_path text, sha256 text, duration_ms integer,
 published_at timestamptz NOT NULL DEFAULT now(), analysis jsonb NOT NULL DEFAULT '{}',
 semantic jsonb, features jsonb, versions jsonb NOT NULL DEFAULT '{}',
 exact_terms text[] NOT NULL DEFAULT '{}', normalized_name text NOT NULL DEFAULT '',
 search_document tsvector, stats jsonb NOT NULL DEFAULT '{}',
 CHECK (lat IS NULL OR lat BETWEEN -90 AND 90), CHECK (lon IS NULL OR lon BETWEEN -180 AND 180)
)
-- statement
CREATE INDEX videos_geo ON videos USING gist(location)
-- statement
CREATE INDEX videos_fts ON videos USING gin(search_document)
-- statement
CREATE INDEX videos_terms ON videos USING gin(exact_terms)
-- statement
CREATE INDEX videos_name ON videos(normalized_name)
-- statement
CREATE INDEX videos_name_trgm ON videos USING gin(normalized_name gin_trgm_ops)
-- statement
CREATE INDEX videos_status_category ON videos(status,category)
-- statement
CREATE TABLE users (id text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(), preferences jsonb NOT NULL DEFAULT '{}')
-- statement
CREATE TABLE profiles (user_id text PRIMARY KEY REFERENCES users(id), version integer NOT NULL DEFAULT 0, data jsonb NOT NULL DEFAULT '{}', updated_at timestamptz NOT NULL DEFAULT now())
-- statement
CREATE TABLE events (
 id uuid PRIMARY KEY, user_id text NOT NULL REFERENCES users(id), video_id text NOT NULL REFERENCES videos(id),
 impression_id text, session_id text, event_type text NOT NULL, event_ts timestamptz NOT NULL,
 received_at timestamptz NOT NULL DEFAULT now(), properties jsonb NOT NULL DEFAULT '{}'
)
-- statement
CREATE INDEX events_user_time ON events(user_id,event_ts)
-- statement
CREATE INDEX events_video_type ON events(video_id,event_type)
-- statement
CREATE TABLE impressions (
 id text PRIMARY KEY, user_id text NOT NULL REFERENCES users(id), video_id text NOT NULL REFERENCES videos(id),
 request_id text NOT NULL, position integer NOT NULL, strategy text NOT NULL,
 profile_version integer NOT NULL, score_version text NOT NULL, shown_at timestamptz NOT NULL DEFAULT now()
)
-- statement
CREATE TABLE jobs (
 id text PRIMARY KEY, video_id text NOT NULL REFERENCES videos(id), status text NOT NULL DEFAULT 'queued',
 stage text, attempts integer NOT NULL DEFAULT 0, error_code text, updated_at timestamptz NOT NULL DEFAULT now(),
 created_at timestamptz NOT NULL DEFAULT now()
)
-- statement
CREATE INDEX jobs_queue ON jobs(status,created_at)
-- statement
CREATE TABLE stage_cache (key text PRIMARY KEY, result jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now())
-- statement
CREATE TABLE attempts (
 id bigserial PRIMARY KEY, job_id text, stage text NOT NULL, provider text NOT NULL, model text NOT NULL,
 usage jsonb NOT NULL DEFAULT '{}', cost double precision NOT NULL DEFAULT 0, duration_ms integer,
 error_code text, created_at timestamptz NOT NULL DEFAULT now()
)

