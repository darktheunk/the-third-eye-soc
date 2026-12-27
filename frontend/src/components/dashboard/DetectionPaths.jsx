import { ArrowRight } from "lucide-react";

export function DetectionPaths({ alerts, fullscreen, connections = false }) {
  return (
    <div className={`flex-1 overflow-auto custom-scrollbar ${fullscreen ? "min-h-0" : "max-h-[500px]"}`}>
      <div className="sticky top-0 z-10 flex justify-between px-5 py-3 bg-slate-50 dark:bg-slate-900 text-xs font-medium">
        <span>Source IP</span><span>Destination</span>
      </div>
      {alerts.map(item => (
        <details key={item.id} className="border-t border-slate-200 dark:border-slate-700">
          <summary className="cursor-pointer list-none px-5 py-3 hover:bg-slate-50 dark:hover:bg-slate-800">
            <div className="flex justify-between gap-2 text-xs text-slate-600 dark:text-slate-400">
              <span>{item.attackType}</span><time>{item.timestamp}</time>
            </div>
            <div className="mt-2 flex items-center gap-3 font-mono text-xs sm:text-sm">
              <span className="max-w-[40%] break-all">{item.source}</span>
              <svg className="flex-1 min-w-5 h-4 text-blue-500" aria-hidden="true">
                <line x1="0" x2="100%" y1="8" y2="8" stroke="currentColor" strokeWidth="2"
                  className={["NEW", "INVESTIGATING"].includes(item.status) ? "attack-arc-anim" : ""} />
              </svg>
              <ArrowRight aria-hidden="true" className="size-4 -ml-4 shrink-0 text-blue-500" />
              <span className="max-w-[40%] break-all">{item.destination}</span>
            </div>
          </summary>
          <div className="px-5 pb-3 text-sm break-words">{item.title}{item.severity && ` · ${item.severity}`} · {item.status}</div>
        </details>
      ))}
      {!alerts.length && <p className="p-5 text-sm">{connections ? "No incoming data on established connections." : "No detections in the loaded alerts."}</p>}
    </div>
  );
}
