export function updateReviews(state, sample) {
  const active = new Set();
  const fresh = [];
  for (const row of sample.connections) {
    for (const check of ["review", "rate_review"]) {
      if (row[check] !== "review") continue;
      const key = row.id + "/" + check;
      active.add(key);
      if (!state.active.has(key)) {
        const detail = check === "review"
          ? "Outbound volume · " + (row.sent / row.received).toFixed(1) + "× sent vs received"
          : "TCP burst · " + Math.round(row.rate).toLocaleString() + " segments/s";
        fresh.push({ key: key + "/" + sample.time, time: sample.time, peer: row.peer, port: row.port, detail });
      }
    }
  }
  return { active, events: [...fresh, ...state.events].slice(0, 25) };
}
