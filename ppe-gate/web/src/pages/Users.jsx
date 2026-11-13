import { useState } from "react";
import { api } from "../api";
import { useData, useStore } from "../store";
import { Card, Empty } from "../components";
import { dateTime } from "../format";

const ROLES = [["viewer", "Viewer: can look"], ["operator", "Operator: can also acknowledge alerts"], ["admin", "Admin: can also manage devices and users"]];

function NewUser({ onDone }) {
  const [f, setF] = useState({ username: "", password: "", role: "viewer" });
  const [err, setErr] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    setErr("");
    try {
      await api("/api/v1/users", { method: "POST", body: f });
      setF({ username: "", password: "", role: "viewer" });
      onDone();
    } catch (x) { setErr(x.message); }
  };
  return (
    <form className="form-row" onSubmit={submit}>
      <label className="field">Username
        <input type="text" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} autoComplete="off" required />
      </label>
      <label className="field">Password (10+ characters)
        <input type="password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} autoComplete="new-password" minLength={10} required />
      </label>
      <label className="field">Role
        <select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>
          {ROLES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
        </select>
      </label>
      <button className="primary" type="submit">Add user</button>
      {err && <span className="err">{err}</span>}
    </form>
  );
}

export default function Users() {
  const { user } = useStore();
  const { data, reload, error } = useData("/api/v1/users", {});
  const [err, setErr] = useState("");
  const [reset, setReset] = useState({ user: "", password: "" });

  const patch = async (username, body) => {
    setErr("");
    try { await api("/api/v1/users/" + encodeURIComponent(username), { method: "PATCH", body }); await reload(); return true; }
    catch (e) { setErr(e.message); return false; }
  };

  return (
    <>
      <h1>Users</h1>
      <div style={{ marginTop: 16 }}><NewUser onDone={reload} /></div>
      {(err || error) && <p className="err">{err || error}</p>}
      <h2>People with access</h2>
      <Card>
        {!data ? <Empty>Loading…</Empty> : (
          <div className="tbl">
            <table>
              <thead><tr><th>Username</th><th>Role</th><th>Status</th><th>Added</th><th /></tr></thead>
              <tbody>
                {data.map((u) => {
                  const me = u.username === user.username;
                  return (
                    <tr key={u.username}>
                      <td><strong>{u.username}</strong>{me && <span className="muted"> (you)</span>}</td>
                      <td>
                        <select value={u.role} disabled={me} aria-label={`Role for ${u.username}`} onChange={(e) => patch(u.username, { role: e.target.value })}>
                          {ROLES.map(([v]) => <option key={v} value={v}>{v}</option>)}
                        </select>
                      </td>
                      <td>{u.enabled ? "Active" : "Disabled"}</td>
                      <td className="nowrap">{dateTime(u.created)}</td>
                      <td className="nowrap">
                        {reset.user === u.username ? (
                          <span className="form-row">
                            <input type="password" placeholder="New password" aria-label={`New password for ${u.username}`} value={reset.password}
                              onChange={(e) => setReset({ ...reset, password: e.target.value })} minLength={10} autoComplete="new-password" />
                            <button type="button" className="ghost" disabled={reset.password.length < 10}
                              onClick={async () => { if (await patch(u.username, { password: reset.password })) setReset({ user: "", password: "" }); }}>Save</button>
                            <button type="button" className="ghost" onClick={() => setReset({ user: "", password: "" })}>Cancel</button>
                          </span>
                        ) : (
                          <>
                            <button type="button" className="ghost" onClick={() => setReset({ user: u.username, password: "" })}>Reset password</button>{" "}
                            {!me && <button type="button" className="ghost" onClick={() => patch(u.username, { enabled: !u.enabled })}>{u.enabled ? "Disable" : "Enable"}</button>}
                          </>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
