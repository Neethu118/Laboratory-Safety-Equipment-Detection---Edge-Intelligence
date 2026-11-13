import { useState } from "react";
import { ago, int } from "./format";

const Svg = ({ cls, children }) => (
  <svg viewBox="0 0 12 12" className={cls} aria-hidden="true">{children}</svg>
);

export function StatusIcon({ kind }) {
  switch (kind) {
    case "online": case "live": return <Svg cls={"i-" + kind}><circle cx="6" cy="6" r="5" /></Svg>;
    case "offline": case "critical": return <Svg cls={"i-" + kind}><path d="M6 1 L11.5 11 H0.5 Z" /></Svg>;
    case "disabled": return <Svg cls="i-disabled"><rect x="1" y="1" width="10" height="10" rx="2" /></Svg>;
    case "never seen": return <Svg cls="i-never"><circle cx="6" cy="6" r="4.5" /></Svg>;
    case "warning": return <Svg cls="i-warning"><path d="M6 0.8 L11.2 6 L6 11.2 L0.8 6 Z" /></Svg>;
    case "connecting": return <Svg cls="i-connecting"><circle cx="6" cy="6" r="5" /></Svg>;
    default: return <Svg cls="i-info"><circle cx="6" cy="6" r="5" /></Svg>;
  }
}

const cap = (s) => s[0].toUpperCase() + s.slice(1);

export function StatusChip({ status, label }) {
  return <span className="chip"><StatusIcon kind={status} />{label || cap(status)}</span>;
}

export function Card({ title, sub, action, children, className = "" }) {
  return (
    <section className={"card " + className}>
      {(title || action) && (
        <div className="card-head">
          <div>{title && <h3>{title}</h3>}{sub && <div className="sub">{sub}</div>}</div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function Tile({ label, value, detail }) {
  return (
    <div className="card tile">
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {detail != null && <div className="detail">{detail}</div>}
    </div>
  );
}

export function Meter({ value }) {
  if (value == null) return <span className="muted">—</span>;
  const cls = value >= 90 ? "crit" : value >= 75 ? "warn" : "";
  return (
    <span className="meter">
      <span className="pct">{Math.round(value)}%</span>
      <span className="track" role="img" aria-label={`${Math.round(value)} percent`}>
        <span className={"bar " + cls} style={{ display: "block", width: Math.min(100, value) + "%" }} />
      </span>
    </span>
  );
}

export function Empty({ children }) {
  return <div className="empty">{children}</div>;
}

export function Segmented({ options, value, onChange, label }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map(([text, v]) => (
        <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>{text}</button>
      ))}
    </div>
  );
}

export function DeviceSelect({ devices, value, onChange }) {
  return (
    <>
      <label className="sub" htmlFor="dev-select">Device</label>
      <select id="dev-select" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">All devices</option>
        {devices.map((d) => <option key={d.device_id} value={d.device_id}>{d.device_id}</option>)}
      </select>
    </>
  );
}

export function AlertList({ items, empty = "Nothing needs attention" }) {
  if (!items.length) {
    return <div className="ok-line"><StatusIcon kind="online" />{empty}</div>;
  }
  return (
    <ul className="alist">
      {items.map((a) => (
        <li key={a.id}>
          <StatusIcon kind={a.severity} />
          <div><strong>{a.device_id}</strong> <span className="sub">({a.severity})</span> {a.message}</div>
        </li>
      ))}
    </ul>
  );
}

/** Horizontal ranked bars. rows: [name, value, extra]. */
export function RankBars({ rows, empty, format }) {
  if (!rows.length) return <Empty>{empty}</Empty>;
  const max = Math.max(...rows.map((r) => r[1]));
  return (
    <div className="rank">
      {rows.map(([name, n, extra]) => (
        <div className="row" key={name} title={`${name}: ${format ? format(n, extra) : int(n)}`}>
          <div className="name">{name}</div>
          <div><div className="bar" style={{ width: Math.max(2, (n / max) * 100) + "%" }} /></div>
          <div className="val">{format ? format(n, extra) : int(n)}</div>
        </div>
      ))}
    </div>
  );
}

/** Small table of latest / lowest / average / highest per series: the table twin of a line chart. */
export function SeriesTable({ series, fmt = (v) => v, unit = "" }) {
  const rows = series.map((s) => {
    const v = s.points.filter((p) => p.y != null).map((p) => p.y);
    return { name: s.name, n: v.length, latest: v[v.length - 1], min: Math.min(...v), max: Math.max(...v), avg: v.reduce((a, b) => a + b, 0) / (v.length || 1) };
  }).filter((r) => r.n);
  if (!rows.length) return <Empty>No data in this period yet.</Empty>;
  return (
    <div className="tbl">
      <table>
        <thead><tr><th>Device</th><th className="num">Latest</th><th className="num">Lowest</th><th className="num">Average</th><th className="num">Highest</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name}>
              <td>{r.name}</td>
              {["latest", "min", "avg", "max"].map((k) => <td key={k} className="num">{fmt(r[k]) + unit}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A card with a "View as table" switch. render(tableMode) draws the chart or its table. */
export function ChartCard({ title, sub, render }) {
  const [table, setTable] = useState(false);
  return (
    <Card title={title} sub={sub}
      action={<button type="button" className="linkbtn" onClick={() => setTable((t) => !t)}>{table ? "View as chart" : "View as table"}</button>}>
      {render(table)}
    </Card>
  );
}

export { ago };
