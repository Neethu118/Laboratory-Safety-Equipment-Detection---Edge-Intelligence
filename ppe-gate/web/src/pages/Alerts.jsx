import { useState } from "react";
import { api } from "../api";
import { useData, useStore } from "../store";
import { Card, Empty, Segmented, StatusIcon } from "../components";
import { dateTime } from "../format";
import { can } from "../hooks";

const TABS = [["Active", "active"], ["Resolved", "resolved"], ["All", "all"]];
const STATUS_TEXT = { open: "Open", acknowledged: "Acknowledged", resolved: "Resolved" };

export default function Alerts() {
  const { user, loadAlerts, loadDevices } = useStore();
  const [tab, setTab] = useState("active");
  const [err, setErr] = useState("");
  const { data, loading, reload } = useData("/api/v1/alerts", { status: tab, limit: 200 }, { live: true });
  const operator = can(user, "operator");

  const act = async (id, what) => {
    setErr("");
    try {
      await api(`/api/v1/alerts/${id}/${what}`, { method: "POST" });
      await Promise.all([reload(), loadAlerts(), loadDevices()]);
    } catch (e) { setErr(e.message); }
  };

  return (
    <>
      <h1>Alerts</h1>
      <p className="sub" style={{ marginTop: 6 }}>
        Problems with a device clear on their own when they are fixed. A check that passed with an item missing stays until someone resolves it.
      </p>
      <div className="filters"><Segmented label="Show" options={TABS} value={tab} onChange={setTab} /></div>
      {err && <p className="err">{err}</p>}
      <Card className={loading && data ? "dim" : ""}>
        {!data ? <Empty>Loading…</Empty> : data.items.length === 0 ? (
          <Empty>{tab === "active" ? "Nothing needs attention." : "No alerts here."}</Empty>
        ) : (
          <div className="tbl">
            <table>
              <thead><tr><th>Severity</th><th>Device</th><th>Problem</th><th>Opened</th><th>Status</th>{operator && <th />}</tr></thead>
              <tbody>
                {data.items.map((a) => (
                  <tr key={a.id}>
                    <td className="nowrap"><span className="chip"><StatusIcon kind={a.severity} />{a.severity[0].toUpperCase() + a.severity.slice(1)}</span></td>
                    <td className="nowrap"><a href={"#/devices/" + a.device_id}>{a.device_id}</a></td>
                    <td>{a.message}</td>
                    <td className="nowrap">{dateTime(a.opened)}</td>
                    <td className="nowrap">{STATUS_TEXT[a.status]}{a.status === "acknowledged" && a.acked_by ? ` by ${a.acked_by}` : ""}{a.status === "resolved" && a.resolved_at ? `, ${dateTime(a.resolved_at)}` : ""}</td>
                    {operator && (
                      <td className="nowrap">
                        {a.status === "open" && <button type="button" className="ghost" onClick={() => act(a.id, "ack")}>Acknowledge</button>}{" "}
                        {a.status !== "resolved" && <button type="button" className="ghost" onClick={() => act(a.id, "resolve")}>Resolve</button>}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {!operator && <p className="note">Your role can view alerts but not acknowledge them.</p>}
    </>
  );
}
