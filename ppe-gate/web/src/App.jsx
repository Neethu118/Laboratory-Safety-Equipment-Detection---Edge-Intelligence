import { useEffect, useState } from "react";
import { useStore } from "./store";
import { StatusIcon } from "./components";
import { can } from "./hooks";
import Overview from "./pages/Overview";
import Statistics from "./pages/Statistics";
import History from "./pages/History";
import Devices from "./pages/Devices";
import Alerts from "./pages/Alerts";
import Users from "./pages/Users";
import Account from "./pages/Account";

function useRoute() {
  const [hash, setHash] = useState(location.hash);
  useEffect(() => {
    const on = () => setHash(location.hash);
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  const [page, arg] = hash.replace(/^#\/?/, "").split("/");
  return { page: page || "overview", arg: arg ? decodeURIComponent(arg) : "" };
}

function Login() {
  const { signIn } = useStore();
  const [user, setUser] = useState("");
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try { await signIn(user.trim(), pw); } catch (x) { setErr(x.message); setBusy(false); }
  };
  return (
    <main id="login">
      <div className="card">
        <h1>Gate monitor</h1>
        <p className="sub">Sign in to see the gates, their health and check history.</p>
        <form onSubmit={submit}>
          <label className="field">Username
            <input type="text" autoComplete="username" value={user} onChange={(e) => setUser(e.target.value)} required autoFocus />
          </label>
          <label className="field">Password
            <input type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} required />
          </label>
          <div className="err" role="alert">{err}</div>
          <button className="primary" type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        </form>
      </div>
    </main>
  );
}

const LIVE_TEXT = { live: "Live", connecting: "Connecting", offline: "Reconnecting" };

export default function App() {
  const { user, booting, signOut, alerts, live, theme, toggleTheme } = useStore();
  const { page, arg } = useRoute();
  useEffect(() => { window.scrollTo(0, 0); }, [page]);

  if (booting) return <div className="page muted">Loading…</div>;
  if (!user) return <Login />;

  const critical = alerts.length;
  const links = [["overview", "Overview"], ["stats", "Statistics"], ["history", "History"], ["devices", "Devices"], ["alerts", "Alerts"]];
  if (can(user, "admin")) links.push(["users", "Users"]);

  const views = {
    overview: <Overview />, stats: <Statistics />, history: <History />, devices: <Devices selected={arg} />,
    alerts: <Alerts />, users: can(user, "admin") ? <Users /> : <Overview />, account: <Account />,
  };

  return (
    <>
      <header className="bar">
        <div className="bar-in">
          <span className="brand">Gate monitor</span>
          <nav className="nav" aria-label="Main">
            {links.map(([id, text]) => (
              <a key={id} href={"#/" + id} aria-current={page === id ? "page" : undefined}>
                {text}
                {id === "alerts" && critical > 0 && <span className="count" aria-label={`${critical} active`}>{critical}</span>}
              </a>
            ))}
          </nav>
          <div className="right">
            <span className="chip note" role="status"><StatusIcon kind={live} />{LIVE_TEXT[live]}</span>
            <button type="button" className="ghost" onClick={toggleTheme}>{theme === "dark" ? "Light theme" : "Dark theme"}</button>
            <a className="ghost" href="#/account" style={{ textDecoration: "none" }}>{user.username} ({user.role})</a>
            <button type="button" className="ghost" onClick={signOut}>Sign out</button>
          </div>
        </div>
      </header>
      <main className="page">{views[page] || views.overview}</main>
    </>
  );
}
