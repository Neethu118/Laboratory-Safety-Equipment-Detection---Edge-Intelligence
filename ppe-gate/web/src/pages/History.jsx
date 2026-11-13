import { useState } from "react";
import { useData, useStore } from "../store";
import { Card, Empty } from "../components";
import { download, qs } from "../api";
import { dateTime, int, KIND_LABEL, secs } from "../format";

const PAGE = 50;
const ISSUES = ["gloves", "goggles", "shoes", "lab coat", "pants", "one person at a time", "full body not visible"];

/** The part of an event after its name: what was missing, how long it took. */
export function describeEvent(e) {
  const d = e.data || {};
  if (e.kind === "access_granted") {
    const m = d.missing_at_grant || [];
    return `after ${secs(d.check_seconds)}` + (m.length ? `, missing ${m.join(", ")}` : "");
  }
  if (e.kind === "check_abandoned") {
    const m = d.last_issue || [];
    return `after ${secs(d.check_seconds)}` + (m.length ? `, last issue: ${m.join(", ")}` : "");
  }
  if (e.kind === "check_started" && d.people_in_view > 1) return `${d.people_in_view} people in view`;
  return "";
}

const epoch = (local) => (local ? new Date(local).getTime() / 1000 : "");

export default function History() {
  const { devices } = useStore();
  const [f, setF] = useState({ device: "", kind: "", issue: "", session: "", from: "", to: "" });
  const [page, setPage] = useState(0);
  const [busy, setBusy] = useState(false);
  const [exportError, setExportError] = useState("");
  const set = (k, v) => { setF((x) => ({ ...x, [k]: v })); setPage(0); };

  const filters = { device_id: f.device, kind: f.kind, issue: f.issue, session: f.session, since: epoch(f.from), until: epoch(f.to) };
  const { data, loading, error } = useData("/api/v1/events", { ...filters, limit: PAGE, offset: page * PAGE }, { live: page === 0 });
  const total = data?.total ?? 0;
  const last = Math.max(0, Math.ceil(total / PAGE) - 1);
  const filtered = Object.values(f).some(Boolean);

  const exportCsv = async () => {
    setBusy(true); setExportError("");
    try { await download("/api/v1/events/export.csv" + qs(filters), "gate-events.csv"); } catch (e) { setExportError(e.message); }
    setBusy(false);
  };

  return (
    <>
      <h1>History</h1>
      <div className="filters">
        <label className="field">Device
          <select value={f.device} onChange={(e) => set("device", e.target.value)}>
            <option value="">All devices</option>
            {devices.map((d) => <option key={d.device_id} value={d.device_id}>{d.device_id}</option>)}
          </select>
        </label>
        <label className="field">Event
          <select value={f.kind} onChange={(e) => set("kind", e.target.value)}>
            <option value="">All events</option>
            {Object.entries(KIND_LABEL).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
          </select>
        </label>
        <label className="field">Item or issue
          <select value={f.issue} onChange={(e) => set("issue", e.target.value)}>
            <option value="">Any</option>
            {ISSUES.map((i) => <option key={i} value={i}>{i}</option>)}
          </select>
        </label>
        <label className="field">From
          <input type="datetime-local" value={f.from} onChange={(e) => set("from", e.target.value)} />
        </label>
        <label className="field">To
          <input type="datetime-local" value={f.to} onChange={(e) => set("to", e.target.value)} />
        </label>
        {f.session && (
          <span className="pill">Session {f.session}
            <button type="button" className="linkbtn" onClick={() => set("session", "")}>Clear</button></span>
        )}
        {filtered && <button type="button" className="ghost" onClick={() => { setF({ device: "", kind: "", issue: "", session: "", from: "", to: "" }); setPage(0); }}>Clear filters</button>}
        <span className="right" style={{ marginLeft: "auto" }}>
          <button type="button" className="ghost" onClick={exportCsv} disabled={busy || !total}>{busy ? "Exporting…" : "Export CSV"}</button>
        </span>
      </div>
      {(error || exportError) && <p className="err">{error || exportError}</p>}

      <Card className={loading && data ? "dim" : ""}>
        {!data ? <Empty>Loading…</Empty> : data.items.length === 0 ? (
          <Empty>{filtered ? "No events match these filters." : "No events have been recorded yet."}</Empty>
        ) : (
          <div className="tbl">
            <table>
              <thead><tr><th>Time</th><th>Device</th><th>Event</th><th className="num">Duration</th><th>Details</th><th>Session</th></tr></thead>
              <tbody>
                {data.items.map((e) => (
                  <tr key={e.device_id + e.uid}>
                    <td className="nowrap">{dateTime(e.occurred)}</td>
                    <td className="nowrap">{e.device_id}</td>
                    <td className="nowrap">{KIND_LABEL[e.kind] || e.kind}</td>
                    <td className="num nowrap">{e.check_seconds != null ? secs(e.check_seconds) : "—"}</td>
                    <td>{describeEvent(e).replace(/^after [\d.]+ s,? ?/, "") || <span className="muted">—</span>}</td>
                    <td className="nowrap">{e.session ? <button type="button" className="linkbtn" title="Show this session only" onClick={() => set("session", e.session)}>{e.session}</button> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {total > 0 && (
          <div className="pager">
            <span className="sub">{int(page * PAGE + 1)}–{int(Math.min(total, (page + 1) * PAGE))} of {int(total)}</span>
            <button type="button" className="ghost" onClick={() => setPage(page - 1)} disabled={page === 0}>Previous</button>
            <button type="button" className="ghost" onClick={() => setPage(page + 1)} disabled={page >= last}>Next</button>
          </div>
        )}
      </Card>
    </>
  );
}
