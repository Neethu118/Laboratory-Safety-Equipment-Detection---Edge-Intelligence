import { useMemo } from "react";
import { useData, useNow, useStore } from "../store";
import { AlertList, Card, Empty, Meter, StatusChip, StatusIcon, Tile } from "../components";
import { EntriesChart } from "../charts";
import { ago, clock, dec, fillBuckets, int, KIND_LABEL, pct, secs } from "../format";
import { tzMinutes } from "../hooks";
import { describeEvent } from "./History";

export default function Overview() {
  const { devices, alerts, feed, serverNow } = useStore();
  useNow();
  const stats = useData("/api/v1/stats", { hours: 24, tz: tzMinutes() }, { live: true });
  const s = stats.data;
  const rows = useMemo(() => fillBuckets(s), [s]);

  const active = devices.filter((d) => d.status !== "disabled");
  const online = active.filter((d) => d.status === "online").length;
  const t = s && s.totals;

  return (
    <>
      <div className="grid g-hero">
        <Card className="hero">
          {devices.length === 0 ? (
            <>
              <div className="big">0</div>
              <div className="sub" style={{ marginTop: 6 }}>No devices yet</div>
              <p className="sub" style={{ marginTop: 10 }}>Add one under <a href="#/devices">Devices</a>, then put its key in that device's device_config.py.</p>
            </>
          ) : (
            <>
              <div className="big">{online}<span className="of">of {active.length}</span></div>
              <div className="sub" style={{ marginTop: 6 }}>{active.length === 1 ? "gate online" : "gates online"}</div>
              <div className="strip">
                {devices.map((d) => <a key={d.device_id} className="chip" href={"#/devices/" + d.device_id}><StatusIcon kind={d.status} />{d.device_id}</a>)}
              </div>
            </>
          )}
        </Card>
        <Card title="Alerts" sub={alerts.length ? `${alerts.length} active` : ""}
          action={<a className="linkbtn" href="#/alerts">Manage alerts</a>}>
          <AlertList items={alerts.slice(0, 5)} />
          {alerts.length > 5 && <p className="note" style={{ marginTop: 10 }}>And {alerts.length - 5} more.</p>}
        </Card>
      </div>

      <h2>Last 24 hours</h2>
      <div className={"grid g-kpi" + (stats.loading && !s ? " dim" : "")} style={{ marginTop: 0 }}>
        <Tile label="Checks passed" value={int(t?.granted)} detail={t ? (t.checks ? `of ${int(t.checks)} checks` : "No checks yet") : ""} />
        <Tile label="Checks abandoned" value={int(t?.abandoned)} detail={t?.checks ? pct(t.abandon_rate) + " of checks" : ""} />
        <Tile label="Typical check time" value={secs(s?.check_seconds.median)} detail={s?.check_seconds.p90 != null ? `9 in 10 finish within ${secs(s.check_seconds.p90)}` : ""} />
        <Tile label="Passed with an item missing" value={int(t?.granted_with_missing)} detail={t?.granted ? pct(t.granted_with_missing / t.granted) + " of passed checks" : ""} />
      </div>

      <h2>Devices</h2>
      {devices.length === 0 ? <Card><Empty>No devices registered.</Empty></Card> : (
        <div className="grid g-devs">
          {devices.map((d) => {
            const h = d.health;
            const stale = d.status !== "online";
            return (
              <a key={d.device_id} href={"#/devices/" + d.device_id} className="card devcard" style={{ textDecoration: "none", opacity: stale ? 0.75 : 1 }}>
                <div className="row"><strong>{d.device_id}</strong><StatusChip status={d.status} /></div>
                <dl>
                  <dt>Last data</dt><dd>{d.last_seen == null ? "never" : ago(serverNow() - d.last_seen)}</dd>
                  <dt>Frame rate</dt><dd>{h?.proc_fps != null ? dec(h.proc_fps) + " /s" : "—"}</dd>
                  <dt>CPU</dt><dd><Meter value={h?.cpu_percent} /></dd>
                  <dt>Memory</dt><dd><Meter value={h?.ram_percent} /></dd>
                  <dt>Temperature</dt><dd>{h?.temp_c != null ? dec(h.temp_c) + " °C" : "—"}</dd>
                  <dt>Alerts</dt><dd>{d.open_alerts || "None"}</dd>
                </dl>
              </a>
            );
          })}
        </div>
      )}

      <h2>Activity</h2>
      <div className="grid g-two">
        <Card title="Checks over the last 24 hours" sub="Hourly, local time">
          {rows.length ? <EntriesChart rows={rows} hours={24} bucketS={s.bucket_s} /> : <Empty>No completed checks in this period yet.</Empty>}
        </Card>
        <Card title="Latest events" action={<a className="linkbtn" href="#/history">Open history</a>}>
          {feed.length === 0 ? <Empty>Nothing yet.</Empty> : (
            <ul className="feed">
              {feed.slice(0, 8).map((e) => (
                <li key={e.device_id + e.uid}>
                  <span className="t">{clock(e.occurred)}</span>
                  <span className="d">{e.device_id}</span>
                  <span className="what">{KIND_LABEL[e.kind] || e.kind}{describeEvent(e) && <span className="more"> {describeEvent(e)}</span>}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
