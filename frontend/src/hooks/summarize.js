const titleCase = (value = "Unknown") => value.charAt(0) + value.slice(1).toLowerCase();
const iconFor = (attackType = "") => {
  const type = attackType.toLowerCase();
  if (type.includes("phish")) return "mail";
  if (type.includes("ransom") || type.includes("malware")) return "lock";
  if (type.includes("scan")) return "file";
  return "hammer";
};

export const toFeedItem = (alert) => ({
  id: alert.alert_id || alert.id,
  title: alert.title,
  source: alert.evidence?.source === "laptop_totals" ? "Laptop TCP" : alert.source_ip,
  destination: alert.evidence?.source === "laptop_totals" ? "Peers hidden" : `${alert.target_ip}${alert.target_port != null ? `:${alert.target_port}` : ""}`,
  severity: titleCase(alert.severity),
  timestamp: new Date(alert.created_at).toLocaleString(),
  iconType: iconFor(alert.attack_type),
  attackType: alert.attack_type,
  status: alert.status,
  raw: alert,
});

const makeTrend = (alerts, now) => {
  return Array.from({ length: 24 }, (_, offset) => {
    const start = new Date(now);
    start.setHours(now.getHours() - 23 + offset, 0, 0, 0);
    const end = new Date(start);
    end.setHours(end.getHours() + 1);
    const bucket = alerts.filter((alert) => {
      const created = new Date(alert.created_at);
      return created >= start && created < end;
    });
    const active = bucket.filter(alert => ["NEW", "INVESTIGATING"].includes(alert.status));
    return {
      active: active.length,
      critical: active.filter(alert => alert.severity === "CRITICAL").length,
      time: start.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      threats: bucket.length,
      resolved: bucket.filter((alert) => alert.status === "RESOLVED").length,
      incidents: bucket.filter((alert) => ["HIGH", "CRITICAL"].includes(alert.severity)).length,
    };
  });
};

const makeDistribution = (alerts) => {
  const colors = ["#3B82F6", "#EF4444", "#F97316", "#10B981", "#8B5CF6", "#EAB308"];
  const counts = alerts.reduce((result, alert) => {
    const key = alert.attack_type || "Unknown";
    result[key] = (result[key] || 0) + 1;
    return result;
  }, Object.create(null));
  const total = alerts.length;
  return Object.entries(counts)
    .sort(([, a], [, b]) => b - a)

    .map(([name, value], index) => ({
      name,
      value,
      percentage: total ? Math.round((value / total) * 100) : 0,
      color: colors[index % colors.length],
      description: `${value} alert${value === 1 ? "" : "s"} reported by deployed detectors.`,
    }));
};


export function summarize(alerts, bots, now) {
  const feed = alerts.map(toFeedItem);
  const open = feed.filter(item => ["NEW", "INVESTIGATING"].includes(item.status));
  const critical = open.filter(item => item.severity === "Critical").length;
  const resolved = feed.filter(item => item.status === "RESOLVED").length;
  const healthyBots = bots?.filter(bot => ["HEALTHY", "ONLINE"].includes(bot.status?.toUpperCase())).length;
  const metric = (id, label, value, trendLabel) => ({
    id, label, value, displayValue: value == null ? "—" : value.toLocaleString(), trendLabel,
  });
  return {
    feed, open,
    stats: [
      metric("alerts", "Alerts", feed.length, "Loaded records"),
      metric("active_threats", "Active threats", open.length, "New or investigating"),
      metric("critical_incidents", "Critical incidents", critical, "Open critical alerts"),
      metric("resolved", "Resolved", resolved, "In loaded records"),
      metric("healthy_bots", "Healthy bots", bots?.length ? healthyBots : null,
        bots?.length ? "Of " + bots.length + " last reported" : "No metrics available"),
    ],
    insight: { active: open.length, critical, resolved, healthyBots, totalBots: bots?.length },
    trend: makeTrend(alerts, now),
    distribution: makeDistribution(alerts),
  };
}
