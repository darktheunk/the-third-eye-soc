import { useEffect, useRef, useState } from "react";
import { Copy, X } from "lucide-react";

export function AlertDrawer({ item, close }) {
  const dialog = useRef(null);
  const [message, setMessage] = useState("");
  useEffect(() => {
    dialog.current.showModal();
  }, []);
  async function copySource() {
    try {
      await navigator.clipboard.writeText(item.source);
      setMessage("Source copied");
    } catch {
      setMessage("Clipboard unavailable. Select the source above to copy it.");
    }
  }
  const fields = {
    Severity: item.severity, Status: item.status, Source: item.source,
    Destination: item.destination, "Attack type": item.attackType, Detected: item.timestamp,
  };
  return (
    <dialog ref={dialog} onClose={close} aria-labelledby="alert-title"
      className="ml-auto mr-0 my-0 h-dvh max-h-none w-full max-w-md bg-white dark:bg-[#121216] text-inherit p-6 backdrop:bg-black/60 shadow-xl break-words">
      <div className="flex justify-between items-center text-xs font-mono">
        <span>ALERT / {item.id}</span>
        <button aria-label="Close alert" onClick={() => dialog.current.close()}><X size={20} /></button>
      </div>
      <h2 id="alert-title" className="text-xl font-semibold my-6">{item.title}</h2>
      <dl className="divide-y divide-zinc-200 dark:divide-zinc-800">
        {Object.entries(fields).map(([label, value]) => (
          <div key={label} className="grid grid-cols-[7rem_minmax(0,1fr)] py-4 text-sm">
            <dt className="text-zinc-600 dark:text-zinc-400">{label}</dt>
            <dd className="font-mono">{value || "—"}</dd>
          </div>
        ))}
      </dl>
      <button onClick={copySource} disabled={!item.source} className="flex items-center gap-2 rounded-lg bg-cyan-300 text-zinc-950 text-sm font-medium px-4 py-2 mt-4">
        <Copy size={15} /> Copy source IP
      </button>
      <p role="status" className="mt-2 text-sm">{message}</p>
    </dialog>
  );
}
