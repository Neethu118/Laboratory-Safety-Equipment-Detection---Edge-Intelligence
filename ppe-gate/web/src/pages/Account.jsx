import { useState } from "react";
import { api } from "../api";
import { useStore } from "../store";
import { Card } from "../components";

export default function Account() {
  const { user } = useStore();
  const [f, setF] = useState({ current: "", new: "", again: "" });
  const [msg, setMsg] = useState({ error: "", done: false });

  const submit = async (e) => {
    e.preventDefault();
    if (f.new !== f.again) { setMsg({ error: "The two new passwords are different.", done: false }); return; }
    try {
      await api("/api/v1/auth/password", { method: "POST", body: { current: f.current, new: f.new } });
      setF({ current: "", new: "", again: "" });
      setMsg({ error: "", done: true });
    } catch (x) { setMsg({ error: x.message, done: false }); }
  };

  return (
    <>
      <h1>Account</h1>
      <p className="sub" style={{ marginTop: 6 }}>Signed in as <strong>{user.username}</strong>, role {user.role}.</p>
      <h2>Change password</h2>
      <Card className="">
        <form className="form-row" onSubmit={submit}>
          <label className="field">Current password
            <input type="password" value={f.current} onChange={(e) => setF({ ...f, current: e.target.value })} autoComplete="current-password" required />
          </label>
          <label className="field">New password (10+ characters)
            <input type="password" value={f.new} onChange={(e) => setF({ ...f, new: e.target.value })} autoComplete="new-password" minLength={10} required />
          </label>
          <label className="field">New password again
            <input type="password" value={f.again} onChange={(e) => setF({ ...f, again: e.target.value })} autoComplete="new-password" minLength={10} required />
          </label>
          <button className="primary" type="submit">Change password</button>
        </form>
        <div className="err" role="alert" style={{ marginTop: 8 }}>{msg.error}</div>
        {msg.done && <p className="ok-line" role="status">Password changed.</p>}
      </Card>
    </>
  );
}
