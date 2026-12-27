import { useEffect, useRef, useState } from "react";
import { Search, X } from "lucide-react";

export function CommandMenu({ tabs, feed, navigate, select }) {
  const dialog = useRef(null);
  const [query, setQuery] = useState("");
  useEffect(() => {
    function shortcut(event) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (!document.querySelector("dialog[open]")) dialog.current.showModal();
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);

  const matches = text => text.toLowerCase().includes(query.trim().toLowerCase());
  const pages = tabs.filter(tab => matches(tab.label));
  const results = feed.filter(item => matches([item.title, item.source, item.destination, item.severity, item.id].join(" "))).slice(0, 20);
  function choose(action, value) {
    dialog.current.close();
    action(value);
  }
  const row = "w-full flex gap-3 items-center rounded-lg p-3 text-left hover:bg-zinc-100 dark:hover:bg-white/5";
  return (
    <>
      <button onClick={() => dialog.current.showModal()} aria-label="Search alerts and pages"
        className="flex items-center gap-2 p-2 sm:w-72 sm:border border-zinc-200 dark:border-zinc-800 rounded-lg text-xs text-zinc-600 dark:text-zinc-400">
        <Search size={16} /><span className="hidden sm:block">Search alerts and pages</span>
        <kbd className="ml-auto hidden sm:block font-mono">Ctrl K</kbd>
      </button>
      <dialog ref={dialog} onClose={() => setQuery("")} aria-label="Search alerts and pages"
        className="mx-auto mt-[12vh] w-[32rem] rounded-xl bg-white dark:bg-[#18181b] text-inherit backdrop:bg-black/60 shadow-xl">
        <div className="flex gap-3 items-center p-4 border-b border-zinc-200 dark:border-zinc-700">
          <Search size={18} />
          <input autoFocus className="min-w-0 flex-1 bg-transparent text-sm" placeholder="Page, IP address, alert or severity"
            aria-label="Search" value={query} onChange={e => setQuery(e.target.value)}
            onKeyDown={e => {
              if (e.key === "Enter") dialog.current.querySelector("[data-result]")?.click();
            }} />
          <button aria-label="Close search" onClick={() => dialog.current.close()}><X size={18} /></button>
        </div>
        <div className="max-h-[60vh] overflow-auto p-2 text-sm">
          {pages.map(({ id, label, icon: Icon }) => (
            <button key={id} data-result className={row} onClick={() => choose(navigate, id)}><Icon size={16} />{label}</button>
          ))}
          {results.map(item => (
            <button key={item.id} data-result className={row} onClick={() => choose(select, item)}>
              <span className="truncate">{item.title}<small className="block font-mono">{item.source} → {item.destination}</small></span>
              <span className="ml-auto text-xs">{item.severity}</span>
            </button>
          ))}
          {!pages.length && !results.length && <p className="p-3">No matching pages or loaded alerts.</p>}
        </div>
      </dialog>
    </>
  );
}
