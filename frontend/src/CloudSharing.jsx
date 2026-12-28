import { useEffect, useRef, useState } from "react";
import { windowCollector } from "./laptopWindow";

const dashboard = import.meta.env.VITE_DASHBOARD_ORIGIN || "https://the-third-eye-soc.vercel.app";

export function CloudSharing({ sample }) {
  const link = useRef(null);
  const [message, setMessage] = useState("");
  const [extended, setExtended] = useState(false);
  const [active, setActive] = useState(false);

  function stop(reason = "Sharing stopped.") {
    const current = link.current;
    link.current = null;
    current?.port.postMessage("stop");
    current?.port.close();
    setActive(false);
    setMessage(reason);
  }

  useEffect(() => {
    const leave = () => stop();
    const timer = setInterval(() => {
      if (link.current && window.opener?.closed !== false) stop("Dashboard closed.");
    }, 2000);
    window.addEventListener("pagehide", leave);
    return () => { clearInterval(timer); window.removeEventListener("pagehide", leave); leave(); };
  }, []);

  useEffect(() => {
    const current = link.current;
    if (!sample || !current?.ready) return;
    if (window.opener?.closed !== false) return;
    const totals = current.collect(sample);
    if (totals) current.port.postMessage(totals);
  }, [sample]);

  function start() {
    const {port1, port2} = new MessageChannel();
    const current = {port: port1, collect: windowCollector({extended}), ready: false};
    link.current = current;
    setActive(true);
    setMessage("Connecting to dashboard…");
    port1.onmessage = ({data}) => {
      if (current !== link.current) return;
      if (data === "ready") {
        current.ready = true;
        setMessage("Sharing active. Waiting for a 30-second window with traffic.");
      } else if (data === "queued") setMessage("Sharing active · Last queued " + new Date().toLocaleTimeString());
      else if (data === "limited") setMessage("Sharing active · Rate limit reached. Skipped one window.");
      else stop("Sharing stopped. Check your dashboard.");
    };
    window.opener.postMessage("soc-laptop-pair", dashboard, [port2]);
    setTimeout(() => {
      if (link.current === current && !current.ready) stop("Pairing failed. Reopen from the authorized dashboard.");
    }, 10000);
  }

  if (!window.opener || location.hash !== "#pair") return null;
  return <section className="rounded-xl border border-cyan-800 p-4 text-sm space-y-2">
    <h2 className="font-semibold">Optional cloud monitoring</h2>
    <p>Share TCP byte and segment totals every 30 seconds with {dashboard}. The SOC stores active windows and analysis. Peer addresses, ports and locations stay here.</p>
    <label className="flex gap-2 items-start">
      <input type="checkbox" className="mt-1" checked={extended} disabled={active}
        onChange={event => setExtended(event.target.checked)} />
      Include socket and peer counts, observed duration, segment rate variation and sample coverage.
      System counters always stay local.
    </label>
    <button className="rounded-lg bg-cyan-800 px-4 py-2" onClick={() => active ? stop() : start()}>
      {active ? "Stop sharing" : "Start sharing"}
    </button>
    <p role="status">{message || "Off"}</p>
  </section>;
}
