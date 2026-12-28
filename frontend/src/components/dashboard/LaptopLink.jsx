import { useEffect, useRef, useState } from "react";
import { backendFetch } from "../../api/backend";
import { validWindow } from "../../laptopWindow";

const origin = "http://127.0.0.1:8765";

export function LaptopLink() {
  const current = useRef(null);
  const [status, setStatus] = useState("");
  const [paired, setPaired] = useState(false);

  function disconnect(reason = "") {
    const session = current.current;
    current.current = null;
    session?.controller.abort();
    session?.port?.postMessage("stop");
    session?.port?.close();
    setPaired(false);
    setStatus(reason);
  }

  useEffect(() => {
    function pair(event) {
      const session = current.current;
      if (!session || event.origin !== origin || event.source !== session.popup ||
          event.data !== "soc-laptop-pair" || !event.ports[0]) return;
      const port = event.ports[0];
      session.port?.close();
      session.port = port;
      setStatus("Monitoring · Waiting for activity");
      port.onmessage = async ({data}) => {
        if (session !== current.current || port !== session.port) return;
        if (data === "stop") {
          session.port = null;
          port.close();
          setStatus("Sharing off · Start again in the monitor");
          return;
        }
        if (!validWindow(data)) return disconnect("Invalid sample. Sharing stopped.");
        if (session.busy || performance.now() - session.last < 29000) return port.postMessage("limited");
        session.busy = true;
        session.last = performance.now();
        try {
          const response = await backendFetch("/flows/laptop", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify(data), signal: AbortSignal.any([session.controller.signal, AbortSignal.timeout(60000)]),
          });
          if (current.current !== session || session.port !== port) return;
          if (response.status === 429) return port.postMessage("limited");
          if (response.status !== 202) return disconnect("Sharing stopped · Backend HTTP " + response.status);
          port.postMessage("queued");
          setStatus("Monitoring · Queued " + new Date().toLocaleTimeString());
        } catch {
          if (current.current === session && session.port === port) disconnect("Sharing stopped · Check login and backend");
        } finally {
          session.busy = false;
        }
      };
      port.postMessage("ready");
    }
    const leave = () => disconnect();
    const timer = setInterval(() => {
      if (current.current?.popup.closed) disconnect("Monitor closed");
    }, 2000);
    window.addEventListener("message", pair);
    window.addEventListener("pagehide", leave);
    return () => {
      clearInterval(timer);
      window.removeEventListener("message", pair);
      window.removeEventListener("pagehide", leave);
      leave();
    };
  }, []);

  function open() {
    const popup = window.open(origin + "/#pair", "_blank");
    if (!popup) return setStatus("Allow popups to open the monitor");
    current.current = {popup, controller: new AbortController(), last: -Infinity};
    setPaired(true);
    setStatus("Choose Start sharing in the monitor");
  }

  return <>
    <span role="status">{status}</span>
    <button className="rounded-lg border border-cyan-600 px-3 py-2 font-semibold"
      onClick={() => paired ? disconnect("Sharing off") : open()}>
      {paired ? "Disconnect laptop" : "Connect laptop ↗"}
    </button>
  </>;
}
