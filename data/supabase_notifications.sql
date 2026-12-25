-- Apply once after supabase_schema.sql. Only the backend manages notifications.
BEGIN;

CREATE TABLE public.notification_preferences (
    id varchar PRIMARY KEY,
    email varchar(255) NOT NULL UNIQUE,
    name varchar(128),
    is_enabled boolean NOT NULL DEFAULT true,
    min_severity varchar(20) NOT NULL DEFAULT 'MEDIUM',
    notify_critical boolean NOT NULL DEFAULT true,
    notify_high boolean NOT NULL DEFAULT true,
    notify_medium boolean NOT NULL DEFAULT true,
    notify_low boolean NOT NULL DEFAULT false,
    quiet_hours_enabled boolean NOT NULL DEFAULT false,
    quiet_hours_start_utc integer NOT NULL DEFAULT 22,
    quiet_hours_end_utc integer NOT NULL DEFAULT 6,
    rate_limit_per_hour integer NOT NULL DEFAULT 20,
    created_at timestamptz DEFAULT now(),
    updated_at timestamptz DEFAULT now()
);

CREATE TABLE public.notification_logs (
    id varchar PRIMARY KEY,
    alert_id varchar(64),
    recipient varchar(255) NOT NULL,
    channel varchar(32) NOT NULL DEFAULT 'email',
    provider varchar(32) NOT NULL DEFAULT 'smtp',
    status varchar(32) NOT NULL,
    subject varchar(255),
    error_message varchar,
    retry_count integer NOT NULL DEFAULT 0,
    sent_at timestamptz DEFAULT now()
);

ALTER TABLE public.notification_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notification_logs ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.notification_preferences, public.notification_logs
FROM PUBLIC, anon, authenticated;
COMMIT;
