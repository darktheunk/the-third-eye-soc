function Metrics({items}) {
  return <dl className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
    {items.map(([label, value]) => <div key={label}>
      <dt className="text-xs text-slate-400">{label}</dt>
      <dd className="mt-1 tabular-nums text-base font-medium">{value}</dd>
    </div>)}
  </dl>;
}

export function TrafficStats({stats, system}) {
  const s = stats?.summary;
  return <section className="rounded-xl border border-slate-800 p-4 space-y-3 text-sm">
    <h2 className="font-semibold">Account activity
      {s && <span className="text-xs font-normal text-slate-400"> · Last active {stats.duration.toFixed(1)} s ending {new Date(stats.end * 1000).toLocaleTimeString()}</span>}
    </h2>
    {s ? <>
      <Metrics items={[
        ["Distinct peers", s.unique_peers], ["Sockets seen", s.sockets_seen],
        ["New sockets/min", (s.new_sockets * 60 / stats.duration).toFixed(1)],
        ["Mean time observed", s.mean_observed_seconds.toFixed(1) + " s"],
        ["Peak segments/s", s.peak_segments_per_second.toFixed(1)],
        ["Std. dev. segments/s", s.segment_rate_stddev.toFixed(1)],
      ]} />
      <p className="text-xs text-slate-400">{s.samples} snapshots of established TCP sockets.
        Durations cover consecutive observations only. {s.truncated && "Limited to the 100 busiest sockets per sample."}</p>
    </> : <p className="text-slate-400">Waiting for 30 seconds of TCP observations with activity.</p>}
    <details className="border-t border-slate-800 pt-3">
      <summary className="cursor-pointer text-cyan-300">System network counters · Local only</summary>
      {system ? <div className="space-y-3 mt-3">
        <Metrics items={[
          ["TCP segments", system.InSegs + system.OutSegs],
          ["UDP datagrams", system.InDatagrams + system.OutDatagrams],
          ["Failed TCP attempts", system.AttemptFails],
          ["Established resets", system.EstabResets],
          ["RSTs sent", system.OutRsts], ["Retransmissions", system.RetransSegs],
        ]} />
        <p className="text-xs text-slate-400">Last {system.seconds} s across this Linux network namespace, including other users and loopback.
          Active opens {system.ActiveOpens} · Passive opens {system.PassiveOpens}.</p>
      </div> : <p className="text-slate-400 mt-2">Waiting for two readable system samples.</p>}
    </details>
  </section>;
}
