import { useMemo } from "react";
import { useData, useStore } from "../store";
import { Card, ChartCard, DeviceSelect, Empty, RankBars, Segmented, Tile } from "../components";
import { EntriesChart } from "../charts";
import { fillBuckets, int, pct, RANGES, secs, tickLabel } from "../format";
import { tzMinutes, useSaved } from "../hooks";

const perDeviceLabel = (n, abandoned) => `${int(n)} (${int(abandoned)} abandoned)`;

export default function Statistics() {
  const { devices } = useStore();
  const [hours, setHours] = useSaved("gate-range", 24);
  const [device, setDevice] = useSaved("gate-device", "");
  const dev = devices.some((d) => d.device_id === device) ? device : "";
  const { data: s, loading, error } = useData("/api/v1/stats", { hours, device_id: dev, tz: tzMinutes() }, { live: true });
  const rows = useMemo(() => fillBuckets(s), [s]);
  const t = s && s.totals;
  const byDevice = s ? Object.entries(s.per_device).sort((a, b) => b[1].granted + b[1].abandoned - (a[1].granted + a[1].abandoned)) : [];

  return (
    <>
      <h1>Statistics</h1>
      <div className="filters">
        <DeviceSelect devices={devices} value={dev} onChange={setDevice} />
        <Segmented label="Time range" options={RANGES} value={hours} onChange={setHours} />
      </div>
      {error && <p className="err">{error}</p>}

      <div className={loading && s ? "dim" : ""}>
        <div className="grid g-kpi">
          <Tile label="Checks" value={int(t?.checks)} detail="Passed and abandoned" />
          <Tile label="Checks passed" value={int(t?.granted)} detail={t?.checks ? pct(t.granted / t.checks) + " of checks" : ""} />
          <Tile label="Checks abandoned" value={int(t?.abandoned)} detail={t?.checks ? pct(t.abandon_rate) + " of checks" : ""} />
          <Tile label="Typical check time" value={secs(s?.check_seconds.median)} detail={s?.check_seconds.p90 != null ? `9 in 10 finish within ${secs(s.check_seconds.p90)}` : ""} />
          <Tile label="Passed with an item missing" value={int(t?.granted_with_missing)} detail={t?.granted ? pct(t.granted_with_missing / t.granted) + " of passed checks" : ""} />
        </div>

        <h2>Checks over time</h2>
        <div className="grid g-two">
          <ChartCard title="Passed and abandoned" sub={s ? (s.bucket_s >= 86400 ? "Per day" : s.bucket_s >= 3600 ? "Per hour" : `Every ${s.bucket_s / 60} minutes`) + ", local time" : ""}
            render={(table) => !rows.length ? <Empty>No completed checks in this period.</Empty> : table ? (
              <div className="tbl"><table>
                <thead><tr><th>Period</th><th className="num">Passed</th><th className="num">Abandoned</th></tr></thead>
                <tbody>{rows.filter((r) => r.granted || r.abandoned).reverse().map((r) => (
                  <tr key={r.t}><td>{tickLabel(r.t, hours, s.bucket_s)}</td><td className="num">{r.granted}</td><td className="num">{r.abandoned}</td></tr>))}
                </tbody></table></div>
            ) : <EntriesChart rows={rows} hours={hours} bucketS={s.bucket_s} />} />
          <div className="stack">
            <Card title="Why checks were abandoned" sub="The last issue before the person left">
              <RankBars rows={s?.issues.abandoned || []} empty="No abandoned checks in this period." />
            </Card>
            <Card title="Items missing on checks that passed" sub="The pass rule allows some failed checks">
              <RankBars rows={s?.issues.granted_with_missing || []} empty="No check passed with an item missing." />
            </Card>
          </div>
        </div>

        {!dev && byDevice.length > 1 && (
          <>
            <h2>By device</h2>
            <Card>
              <div className="tbl"><table>
                <thead><tr><th>Device</th><th className="num">Checks</th><th className="num">Passed</th><th className="num">Abandoned</th><th className="num">Abandon rate</th></tr></thead>
                <tbody>{byDevice.map(([id, v]) => {
                  const n = v.granted + v.abandoned;
                  return <tr key={id}><td><a href={"#/devices/" + id}>{id}</a></td><td className="num">{int(n)}</td><td className="num">{int(v.granted)}</td>
                    <td className="num">{int(v.abandoned)}</td><td className="num">{pct(v.abandoned / n)}</td></tr>;
                })}</tbody></table></div>
            </Card>
          </>
        )}
        {s?.truncated && <p className="note">Very large period: only the most recent checks are counted.</p>}
      </div>
    </>
  );
}
