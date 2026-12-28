import {useEffect, useImperativeHandle, useRef, useState} from "react";
import {windowCollector} from "./laptopWindow";

const activities = {
  browsing: "Web browsing", streaming: "Video streaming", upload: "File upload",
  download: "File download", backup: "Cloud backup", video_call: "Video call",
  idle: "Idle", lab: "Authorized lab", mixed: "Mixed activity",
};
const action = "rounded-lg border border-slate-600 px-3 py-2 disabled:opacity-40";

export function ActivityRecorder({ref, running}) {
  const session = useRef(null);
  const [activity, setActivity] = useState("");
  const [recording, setRecording] = useState(false);
  const [rows, setRows] = useState([]);
  const [seconds, setSeconds] = useState(0);
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [confirm, setConfirm] = useState(false);

  function stop() {
    if (!session.current) return;
    session.current = null;
    setRecording(false);
    setSeconds(0);
    setMessage("Stopped. Only complete windows are retained.");
  }

  useImperativeHandle(ref, () => ({
    stop,
    sample(data) {
      const s = session.current;
      if (!s) return;
      const row = s.collect(data);
      if (s.last == null || data.time <= s.last || data.time - s.last > 12 || data.time - s.start > 60) {
        s.start = data.time;
      }
      s.last = data.time;
      if (data.time - s.start >= 30) {
        s.start = data.time;
        setMessage(row ? "" : "Skipped a window without continuous measurements.");
      }
      setSeconds(Math.floor(data.time - s.start));
      if (!row) return;
      setRows(previous => [...previous, {...row, session_id:s.id, activity:s.activity}]);
      if (++s.count === 120) stop();
    },
  }));

  useEffect(() => {
    if (saved || (!recording && !rows.length)) return;
    const warn = event => { event.preventDefault(); event.returnValue = true; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [saved, recording, rows.length]);

  function start() {
    session.current = {
      id:crypto.randomUUID().replaceAll("-", ""), activity, count:0,
      collect:windowCollector({extended:true, includeIdle:true}),
    };
    setRecording(true);
    setMessage("Waiting for the first complete window.");
  }

  function reset() {
    setRows([]);
    setSaved(false);
    setConfirm(false);
    setMessage("");
    setActivity("");
  }

  async function save() {
    setSaving(true);
    try {
      const response = await fetch("/recordings", {
        method:"POST", headers:{"Content-Type":"application/json", "X-Local-Map":"1"},
        body:JSON.stringify(rows), signal:AbortSignal.timeout(15000),
      });
      if (!response.ok) throw Error();
      const {file, windows} = await response.json();
      if (windows !== rows.length) throw Error();
      setSaved(true);
      setMessage("Saved to data/raw/laptop-activity/" + file);
    } catch {
      setMessage("Save failed. Retry or download the JSONL file before leaving.");
    } finally {
      setSaving(false);
    }
  }

  function download() {
    const text = rows.map(row => JSON.stringify(row)).join("\n") + "\n";
    const url = URL.createObjectURL(new Blob([text], {type:"application/x-ndjson"}));
    const link = document.createElement("a");
    link.href = url;
    link.download = "activity-" + rows[0].session_id + ".jsonl";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }

  const complete = !recording && rows.length > 0;
  return <section className="rounded-xl border border-slate-700 p-4 text-sm space-y-3">
    <div className="flex flex-wrap justify-between gap-2">
      <h2 className="font-semibold">Activity recorder</h2>
      <span className={recording ? "text-cyan-300" : "text-slate-400"}>
        {recording ? "Recording · " + seconds + " / 30 s" : saved ? "Saved locally" : "Local only"}
      </span>
    </div>
    <p className="text-xs text-slate-400">Choose one activity per session. Records aggregate TCP statistics only.
      Labels stay on this device. Cloud sharing is controlled separately.</p>
    <div className="flex flex-wrap items-center gap-2">
      <select aria-label="Activity" className="rounded-lg bg-slate-900 border border-slate-600 px-3 py-2"
        value={activity} disabled={recording || complete} onChange={e => setActivity(e.target.value)}>
        <option value="">Select activity</option>
        {Object.entries(activities).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
      {!complete && <button className={action + " bg-cyan-900"} disabled={!activity || !running}
        onClick={recording ? stop : start}>{recording ? "Stop recording" : "Start recording"}</button>}
      {complete && <>
        {!saved && <button className={action + " bg-cyan-900"} disabled={saving} onClick={save}>{saving ? "Saving…" : "Save locally"}</button>}
        <button className={action} onClick={download}>Download JSONL</button>
        <button className={action} disabled={saving} onClick={() => saved || confirm ? reset() : setConfirm(true)}>
          {saved ? "New session" : confirm ? "Confirm discard" : "Discard"}
        </button>
        {confirm && !saved && <button onClick={() => setConfirm(false)}>Cancel</button>}
      </>}
      <span>{rows.length} / 120 windows · {Math.round(rows.reduce((sum, row) => sum + row.duration, 0))} s captured</span>
    </div>
    {recording && <progress className="w-full accent-cyan-400" aria-label="Window progress" max="30" value={seconds} />}
    <p className="break-all text-xs text-slate-300" role="status">{message}</p>
  </section>;
}
