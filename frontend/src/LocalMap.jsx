import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { WorldMapWidget } from "./components/dashboard/WorldMapWidget";
import "./index.css";

const bytes = n => n >= 1048576 ? (n / 1048576).toFixed(1) + " MiB"
  : n >= 1024 ? (n / 1024).toFixed(1) + " KiB" : n + " B";

export function LocalMap() {
  const [running, setRunning] = useState(true);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!running) return;
    const controller = new AbortController();
    let timer;
    async function poll() {
      try {
        const response = await fetch("/connections", {
          headers: { "X-Local-Map": "1" }, signal: controller.signal,
        });
        if (!response.ok) throw new Error("Socket statistics unavailable. Check the local collector.");
        const sample = await response.json();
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
  const time = data && new Date(data.time * 1000).toLocaleTimeString();
  const routes = rows.filter(row => row.received > 0).map(row => ({
    id: row.id, source: row.peer, destination: data.site.name, attackType: "TCP",
    status: "ESTABLISHED", timestamp: time, title: bytes(row.received) + " received",
    raw: { evidence: { source_geo: row.location, target_geo: data.site } },
  }));
  return (
    <main className="max-w-6xl mx-auto p-3 sm:p-6 space-y-4">
      <header className="flex items-center justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-widest text-cyan-300">The Third Eye · Local only</p>
          <h1 className="text-2xl font-semibold mt-1">Laptop connections</h1>
          <p className="text-sm text-slate-400 mt-1">{running ? "Sampling every 3 seconds" : "Paused"}{data && ` · ${time} · ${data.total} TCP connections`}</p>
        </div>
        <button className="rounded-lg px-4 py-2 border border-slate-600" onClick={() => setRunning(!running)}>{running ? "Pause" : "Resume"}</button>
      </header>
      {error && <p role="alert" className="text-amber-300">{error} {data && "Showing the last sample."}</p>}
      <p className="text-sm text-slate-300">Lines show peers that sent data to {data?.site.name ?? "this laptop"} during established connections. They do not indicate attacks. Locations are approximate.</p>
      <WorldMapWidget alerts={routes} isLoading={!data && !error} connections />
      <p className="text-xs text-slate-400">IP data by <a className="underline" href="https://db-ip.com/" rel="noreferrer">DB-IP</a> · City Lite · CC BY 4.0. Private and unknown addresses appear without coordinates.</p>
      <div className="overflow-auto rounded-xl border border-slate-800">
        <table className="w-full text-sm text-left">
          <caption className="text-left p-3 text-slate-400">Up to 100 established sockets for your Linux account · Totals since each connection opened</caption>
          <thead><tr>{["Peer", "Port", "Received", "Sent"].map(title => <th className="p-3" key={title}>{title}</th>)}</tr></thead>
          <tbody>{rows.map(row => <tr key={row.id} className="border-t border-slate-800 font-mono">
            <td className="p-3">{row.peer}</td><td className="p-3">{row.port}</td>
            <td className="p-3">{bytes(row.received)}</td><td className="p-3">{bytes(row.sent)}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<LocalMap />);
