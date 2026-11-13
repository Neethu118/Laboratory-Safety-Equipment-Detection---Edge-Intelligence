import { Fragment, useMemo, useState } from "react";
import { useData, useNow, useStore } from "../store";
import { api } from "../api";
import { Card, ChartCard, Empty, Meter, Segmented, SeriesTable, StatusChip } from "../components";
import { LineChart } from "../charts";
import { ago, dateTime, dec, int, RANGES, toPoints } from "../format";
import { can, useSaved } from "../hooks";

const f0 = (v) => int(v);
const f1 = (v) => dec(v, 1);
const SERIES_RANGES = RANGES.slice(0, 5);        // the server keeps health history for 7 days in charts

function Charts({ device }) {
  const [hours, setHours] = useSaved("gate-health-range", 6);
  const { data, error } = useData("/api/v1/health/series", { hours, device_id: device.device_id }, { live: true });
  const s = data?.series[device.device_id];
  const make = (specs) => useMemo(() => (s ? specs.map(([name, field, color]) => ({ name, color, points: toPoints(s.t, s[field]) })) : []), [s]); // eslint-disable-line

  const fps = make([["Frames per second", "proc_fps", "--s1"]]);
  const infer = make([["Average", "infer_ms_avg", "--s1"], ["Slowest", "infer_ms_max", "--s2"]]);
  const load = make([["CPU", "cpu_percent", "--s1"], ["Memory", "ram_percent", "--s2"]]);
  const temp = make([["Temperature", "temp_c", "--s1"]]);
  const backlog = make([["Unsent items", "backlog", "--s1"]]);

  const card = (title, sub, series, opts) => (
    <ChartCard title={title} sub={sub} render={(table) => {
      const has = series.some((x) => x.points.some((p) => p.y != null));
      if (!has) return <Empty>No heartbeats in this period yet.</Empty>;
      return table
        ? <SeriesTable series={series} fmt={opts.fmt} unit={opts.unit} />
        : <LineChart series={series} now={data.now} hours={hours} {...opts} label={`${title} over time`} />;
    }} />
  );

  return (
    <>
      <div className="filters"><Segmented label="Time range" options={SERIES_RANGES} value={hours} onChange={setHours} /></div>
      {error && <p className="err">{error}</p>}
      <div className="grid g-charts" style={{ marginTop: 12 }}>
        {data && <>
          {card("Frame rate", "Frames processed per second", fps, { fmt: f1, unit: " /s" })}
          {card("Detection time", "Milliseconds per model pass", infer, { fmt: f0, unit: " ms" })}
          {card("CPU and memory", "Percent", load, { fmt: f0, unit: "%", yMax: 100 })}
          {card("Temperature", "Degrees Celsius", temp, { fmt: f1, unit: " °C" })}
          {card("Unsent items", "Waiting on the device to reach the server", backlog, { fmt: f0, integer: true })}
        </>}
      </div>
    </>
  );
}

function Info({ device }) {
  const { serverNow } = useStore();
  const h = device.health || {};
  const i = device.info || {};
  const rows = [
    ["Status", <StatusChip status={device.status} />],
    ["Last data", device.last_seen == null ? "never" : `${ago(serverNow() - device.last_seen)} (${dateTime(device.last_seen)})`],
    ["Detection", h.pipeline ? (h.pipeline === "running" ? "Running" : "Camera lost") + (h.last_inference_age_s != null ? `, last model pass ${dec(h.last_inference_age_s)} s ago` : "") : "—"],
    ["Network", h.last_send_ok_age_s != null ? `last successful send ${dec(h.last_send_ok_age_s)} s before this report` + (h.send_failures ? `, ${h.send_failures} failed attempts in a row` : "") : "—"],
    ["Clock offset", h.clock_skew_s != null ? `${h.clock_skew_s > 0 ? "+" : ""}${dec(h.clock_skew_s)} s versus the server` : "—"],
    ["Uptime", h.uptime_s != null ? ago(h.uptime_s).replace(" ago", "") : "—"],
    ["CPU", <Meter value={h.cpu_percent} />],
    ["Memory", <Meter value={h.ram_percent} />],
    ["Free disk", h.disk_free_gb != null ? dec(h.disk_free_gb) + " GB" : "—"],
    ["Unsent items", h.queue_backlog ? int(Object.values(h.queue_backlog).reduce((a, b) => a + b, 0)) : "—"],
  ];
  const run = [
    ["Software", i.software], ["Model", i.model], ["Computer", i.compute && `${i.compute}${i.host ? " on " + i.host : ""}`],
    ["Source", i.source], ["Model runs on every", i.frame_stride && `${i.frame_stride}th frame`],
    ["Required items", i.required_items && Object.entries(i.required_items).map(([k, v]) => `${v} × ${k}`).join(", ")],
    ["Pass rule", i.gate && `${Math.round(i.gate.accept_ratio * 100)}% of the last ${i.gate.window} checks; result held ${i.gate.pass_hold_seconds} s`],
  ].filter((r) => r[1]);
  return (
    <div className="grid g-charts">
      <Card title="Now"><dl className="kv">{rows.map(([k, v]) => <Fragment key={k}><dt>{k}</dt><dd>{v}</dd></Fragment>)}</dl></Card>
      <Card title="This run" sub={run.length ? "Reported when the program started" : ""}>
        {run.length ? <dl className="kv">{run.map(([k, v]) => <Fragment key={k}><dt>{k}</dt><dd>{v}</dd></Fragment>)}</dl> : <Empty>The device has not reported its settings yet.</Empty>}
      </Card>
    </div>
  );
}

function Admin({ device, onKey }) {
  const { loadDevices, reload } = useStore();
  const [err, setErr] = useState("");
  const call = async (path, ok) => {
    setErr("");
    try { const r = await api(path, { method: "POST" }); await loadDevices(); ok && ok(r); reload(); } catch (e) { setErr(e.message); }
  };
  const base = `/api/v1/devices/${device.device_id}`;
  return (
    <div className="form-row" style={{ marginTop: 12 }}>
      {device.enabled
        ? <button type="button" className="ghost danger" onClick={() => confirm(`Disable ${device.device_id}? It will be rejected until you enable it again.`) && call(base + "/disable")}>Disable device</button>
        : <button type="button" className="ghost" onClick={() => call(base + "/enable")}>Enable device</button>}
      <button type="button" className="ghost" onClick={() => confirm(`Issue a new key for ${device.device_id}? The old key stops working immediately.`) && call(base + "/rotate-key", onKey)}>Issue new key</button>
      {err && <span className="err">{err}</span>}
    </div>
  );
}

function KeyNotice({ reveal, onClose }) {
  const [copied, setCopied] = useState(false);
  const snippet = `SERVER_URL = "${location.origin}"\nDEVICE_ID = "${reveal.device_id}"\nAPI_KEY = "${reveal.api_key}"`;
  const copy = async () => { try { await navigator.clipboard.writeText(snippet); setCopied(true); } catch {} };
  return (
    <div className="notice" role="status" style={{ marginTop: 12 }}>
      <strong>Key for {reveal.device_id}.</strong> It is shown once. Put these lines in that device's device_config.py:
      <pre className="code">{snippet}</pre>
      <div className="form-row" style={{ marginTop: 8 }}>
        <button type="button" className="ghost" onClick={copy}>{copied ? "Copied" : "Copy"}</button>
        <button type="button" className="ghost" onClick={onClose}>I have saved it</button>
      </div>
    </div>
  );
}

function AddDevice({ onKey }) {
  const { loadDevices } = useStore();
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    setErr("");
    try {
      const r = await api("/api/v1/devices", { method: "POST", body: { device_id: name.trim() } });
      setName("");
      await loadDevices();
      onKey(r);
    } catch (x) { setErr(x.message); }
  };
  return (
    <form className="form-row" onSubmit={submit}>
      <label className="field">New device ID
        <input type="text" value={name} onChange={(e) => setName(e.target.value)} placeholder="gate-02" pattern="[a-z0-9][a-z0-9_\-]{1,31}" required />
      </label>
      <button className="primary" type="submit">Add device</button>
      {err && <span className="err">{err}</span>}
    </form>
  );
}

export default function Devices({ selected }) {
  const { devices, user, serverNow } = useStore();
  useNow();
  const [reveal, setReveal] = useState(null);
  const admin = can(user, "admin");
  const device = devices.find((d) => d.device_id === selected) || devices[0];

  return (
    <>
      <h1>Devices</h1>
      {admin && <div style={{ marginTop: 16 }}><AddDevice onKey={setReveal} /></div>}
      {reveal && <KeyNotice reveal={reveal} onClose={() => setReveal(null)} />}

      {devices.length === 0 ? <Card className="" ><Empty>No devices yet.{admin ? " Add one above." : " Ask an admin to add one."}</Empty></Card> : (
        <>
          <Card className="" >
            <div className="tbl">
              <table>
                <thead><tr><th>Device</th><th>Status</th><th>Last data</th><th className="num">Alerts</th></tr></thead>
                <tbody>
                  {devices.map((d) => (
                    <tr key={d.device_id} className={d.device_id === device.device_id ? "sel" : ""}>
                      <td><a href={"#/devices/" + d.device_id} aria-current={d.device_id === device.device_id ? "true" : undefined}><strong>{d.device_id}</strong></a></td>
                      <td><StatusChip status={d.status} /></td>
                      <td>{d.last_seen == null ? "never" : ago(serverNow() - d.last_seen)}</td>
                      <td className="num">{d.open_alerts || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <h2>{device.device_id}</h2>
          <Info device={device} />
          {admin && <Admin device={device} onKey={(r) => setReveal({ device_id: r.device_id, api_key: r.api_key })} />}
          <h2>Health over time</h2>
          <Charts device={device} key={device.device_id} />
        </>
      )}
    </>
  );
}
