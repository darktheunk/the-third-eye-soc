-- Run after the schema and seed scripts for a private, invite-only dashboard.
-- The existing RLS policies allow all signed-in users to read granted tables.
BEGIN;

REVOKE ALL PRIVILEGES ON TABLE
  public.network_flows, public.threat_alerts, public.bot_metrics,
  public.blockchain_logs, public.dga_domains, public.dns_queries
FROM PUBLIC, anon, authenticated;

GRANT SELECT ON TABLE public.threat_alerts, public.bot_metrics TO authenticated;

-- Check dashboard access with the same database role as signed-in users.
SET LOCAL ROLE authenticated;
SELECT
  (SELECT count(*) FROM public.bot_metrics) AS bots,
  (SELECT count(*) FROM public.threat_alerts) AS alerts,
  has_table_privilege('anon', 'public.threat_alerts', 'SELECT') AS anon_reads_alerts,
  has_table_privilege('authenticated', 'public.threat_alerts', 'INSERT') AS user_inserts_alerts;
COMMIT;
