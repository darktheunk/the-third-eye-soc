import { ActivityRecorder } from "./ActivityRecorder";
import { windowCollector } from "./laptopWindow";
import { TrafficStats } from "./TrafficStats";
import { CloudSharing } from "./CloudSharing";
import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { WorldMapWidget } from "./components/dashboard/WorldMapWidget";
import { updateReviews } from "./localReviews";
import "./index.css";

const bytes = n => n >= 1048576 ? (n / 1048576).toFixed(1) + " MiB"
  : n >= 1024 ? (n / 1024).toFixed(1) + " KiB" : n + " B";

const labels = { limited: "Limited data", review: "Review", unflagged: "No flag" };

export function LocalMap() {
  const recorder = React.useRef(null);
  const [running, setRunning] = useState(true);
  const [data, setData] = useState(null);
  const [feed, setFeed] = useState({ active: new Set(), events: [] });
  const [windowStats, setWindowStats] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!running) return;
    const controller = new AbortController();
    const collect = windowCollector({extended: true});
    let timer;
    async function poll() {
      try {
        const response = await fetch("/connections", {
          headers: { "X-Local-Map": "1" }, signal: controller.signal,
        });
        if (!response.ok) throw new Error("Socket statistics unavailable. Check the local collector.");
        const sample = await response.json();
        if (controller.signal.aborted) return;
        recorder.current?.sample(sample);
        const completed = collect(sample);
        if (completed) setWindowStats({...completed, end: sample.time});
        setFeed(state => updateReviews(state, sample));
        setData(sample);
        setError("");
      } catch (err) {
        if (!controller.signal.aborted) setError(err.message);
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(poll, 3000);
      }
    }
    poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [running]);

  const rows = data?.connections ?? [];
  const flagged = rows.filter(row => row.review === "review");
  const assessed = rows.filter(row => row.review === "unflagged").length + flagged.length;
  const time = data && new Date(data.time * 1000).toLocaleTimeString();
  const routes = rows.filter(row => row.received > 0).map(row => ({
    id: row.id, source: row.peer, destination: data.site.name, attackType: "TCP",
    status: "ESTABLISHED", timestamp: time, title: bytes(row.received) + " received",
    review: row.rate_review === "review" ? "review" : row.review,
    severity: row.rate_review === "review" ? "Review TCP burst" : row.review === "review" ? "Review outbound volume" : undefined,
    raw: { evidence: { source_geo: row.location, target_geo: data.site } },
  }));
  return (
    <main className="max-w-6xl mx-auto p-3 sm:p-6 space-y-4">
      <header className="flex items-center justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-widest text-cyan-300">The Third Eye · Local monitor</p>
          <h1 className="text-2xl font-semibold mt-1">Laptop connections</h1>
          <p className="text-sm text-slate-400 mt-1">{running ? "Sampling every 3 seconds" : "Paused"}{data && ` · ${time} · ${data.total} TCP connections`}</p>
        </div>
        <button className="rounded-lg px-4 py-2 border border-slate-600" onClick={() => { recorder.current?.stop(); setRunning(!running); }}>{running ? "Pause" : "Resume"}</button>
      </header>
      <ActivityRecorder ref={recorder} running={running} />
      {running && <CloudSharing sample={data} />}
      {error && <p role="alert" className="text-amber-300">{error} {data && "Showing the last sample."}</p>}
      <p className="text-sm text-slate-300">Lines show peers that sent data to {data?.site.name ?? "this laptop"} during established connections. They do not indicate attacks. Locations are approximate.</p>
      {data && <TrafficStats stats={windowStats} system={data.system} />}
      {data && <section aria-label="Local outbound analysis" className="rounded-xl border border-slate-800 p-4 space-y-2">
        <div className="flex flex-wrap gap-3 items-center text-sm">
          <h2 className="font-semibold">Outbound volume</h2>
          {data.model ? <>
            <span className="text-slate-300">{assessed} assessed</span>
            <span className={flagged.length ? "text-amber-300" : "text-slate-300"}>{flagged.length} for review</span>
            <span className="text-slate-400">{rows.length - assessed} with limited data</span>
          </> : <span>Model unavailable</span>}
        </div>
        <p className="text-xs leading-5 text-slate-400">Local model using byte totals only. This check flags unusually upload-heavy connections. Backups and file transfers can also trigger a review. Small or one-way samples are skipped.</p>
      </section>}
      {data && <section className="rounded-xl border border-slate-800 p-4 space-y-2">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <h2 className="font-semibold">TCP segment rate</h2>
          <span>{data.rate_model ? `${rows.filter(row => row.rate > 0).length} assessed · ${rows.filter(row => row.rate_review === "review").length} for review` : "Model unavailable"}</span>
        </div>
        <p className="text-xs text-slate-400">Requires two samples with traffic. High rates can occur during normal transfers. Amber indicates a review from either check.</p>
      </section>}
      <section className="rounded-xl border border-slate-800 p-4 text-sm">
        <div className="flex justify-between items-center mb-2">
          <h2 className="font-semibold">Live reviews · This tab</h2>
          {feed.events.length > 0 && <button onClick={() => setFeed(state => ({ ...state, events: [] }))}>Clear history</button>}
        </div>
        <div aria-live="polite" className="max-h-40 overflow-auto">
          {!feed.events.length && <p className="text-slate-400">No reviews recorded in this tab.</p>}
          {feed.events.map(event => <div key={event.key} className="flex flex-wrap gap-x-4 py-1">
            <time>{new Date(event.time * 1000).toLocaleTimeString()}</time>
            <span className="font-mono break-all">{event.peer} · port {event.port}</span>
            <span className="text-amber-300">{event.detail}</span>
          </div>)}
        </div>
      </section>
      <WorldMapWidget alerts={routes} isLoading={!data && !error} connections />
      <p className="text-xs text-slate-400">IP data by <a className="underline" href="https://db-ip.com/" rel="noreferrer">DB-IP</a> · City Lite · CC BY 4.0. Private and unknown addresses appear without coordinates.</p>
      <div className="overflow-auto rounded-xl border border-slate-800">
        <table className="w-full text-sm text-left">
          <caption className="text-left p-3 text-slate-400">Up to 100 established sockets for your Linux account · Totals since each connection opened</caption>
          <thead><tr>{["Peer", "Port", "Received", "Sent", "Outbound check", "TCP segments/s"].map(title => <th className="p-3" key={title}>{title}</th>)}</tr></thead>
          <tbody>{rows.map(row => <tr key={row.id} className="border-t border-slate-800 font-mono">
            <td className="p-3">{row.peer}</td><td className="p-3">{row.port}</td>
            <td className="p-3">{bytes(row.received)}</td><td className="p-3">{bytes(row.sent)}</td>
            <td className={row.review === "review" ? "p-3 text-amber-300" : "p-3 text-slate-400"}>
              {labels[row.review] ?? "Unavailable"}
              {row.review === "review" && <div className="text-xs">{(row.sent / row.received).toFixed(1)}× sent vs received</div>}
            </td>
            <td className={row.rate_review === "review" ? "p-3 text-amber-300" : "p-3 text-slate-400"}>
              {row.rate == null ? "—" : row.rate.toFixed(1)} {row.rate_review === "review" && "Review"}
            </td>
          </tr>)}</tbody>
        </table>
      </div>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<LocalMap />);
