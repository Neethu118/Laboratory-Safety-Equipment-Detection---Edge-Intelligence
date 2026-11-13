import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api, qs, session } from "./api";

const Ctx = createContext(null);
export const useStore = () => useContext(Ctx);

const THEME_KEY = "gate-theme";
const readTheme = () => { try { return localStorage.getItem(THEME_KEY) || ""; } catch { return ""; } };
const systemDark = () => window.matchMedia("(prefers-color-scheme: dark)").matches;

export function StoreProvider({ children }) {
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(!!session.token);
  const [devices, setDevices] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [feed, setFeed] = useState([]);
  const [live, setLive] = useState("connecting");
  const [dataTick, setDataTick] = useState(0);
  const [theme, setThemeState] = useState(readTheme() || (systemDark() ? "dark" : "light"));
  const offset = useRef(0);                       // server clock minus this browser's clock, in seconds

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);
  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setThemeState(next);
    try { localStorage.setItem(THEME_KEY, next); } catch {}
  };

  const serverNow = useCallback(() => Date.now() / 1000 + offset.current, []);

  const loadDevices = useCallback(async () => {
    const r = await api("/api/v1/devices");
    offset.current = r.now - Date.now() / 1000;
    setDevices(r.devices);
  }, []);
  const loadAlerts = useCallback(async () => {
    setAlerts((await api("/api/v1/alerts" + qs({ status: "active", limit: 200 }))).items);
  }, []);
  const loadFeed = useCallback(async () => {
    setFeed((await api("/api/v1/events" + qs({ limit: 40 }))).items);
  }, []);
  const loadAll = useCallback(() => Promise.allSettled([loadDevices(), loadAlerts(), loadFeed()]), [loadDevices, loadAlerts, loadFeed]);

  const signOut = useCallback(() => {
    session.clear();
    setUser(null); setDevices([]); setAlerts([]); setFeed([]); setLive("connecting");
  }, []);
  useEffect(() => { session.onExpire = signOut; }, [signOut]);

  const signIn = useCallback(async (username, password) => {
    const r = await api("/api/v1/auth/login", { method: "POST", body: { username, password } });
    session.set(r.token);
    setUser(r.user);
  }, []);

  useEffect(() => {                                // restore a session after a page reload
    if (!session.token) return;
    api("/api/v1/auth/me").then(setUser).catch(() => session.clear()).finally(() => setBooting(false));
  }, []);

  // ---- live updates ----
  const dataTimer = useRef(null);
  const bumpData = useCallback(() => {
    clearTimeout(dataTimer.current);
    dataTimer.current = setTimeout(() => setDataTick((n) => n + 1), 1200);   // pages re-fetch after a burst settles
  }, []);

  useEffect(() => {
    if (!user) return;
    let ws, closed = false, retry = 0, ping, reload;
    const patchDevice = (id, fn) => setDevices((list) => list.map((d) => (d.device_id === id ? fn(d) : d)));

    const onMessage = (m) => {
      if (m.type === "ready") {
        offset.current = m.server_time - Date.now() / 1000;
        setLive("live");
        loadAll();
        bumpData();
      } else if (m.type === "events") {
        setFeed((f) => {
          const seen = new Set(f.map((e) => e.uid + e.device_id));
          const fresh = m.items.filter((e) => !seen.has(e.uid + e.device_id)).reverse();
          return [...fresh, ...f].slice(0, 40);
        });
        bumpData();
      } else if (m.type === "health") {
        patchDevice(m.device_id, (d) => ({ ...d, last_seen_age_s: 0, last_seen: serverNow(), status: d.status === "disabled" ? d.status : "online",
          health: { ...m.data, occurred: m.occurred, age_s: 0 } }));
        bumpData();
      } else if (m.type === "device") {
        patchDevice(m.device_id, (d) => ({ ...d, status: m.status }));
        clearTimeout(reload);
        reload = setTimeout(loadDevices, 500);
      } else if (m.type === "alert") {
        loadAlerts();
        clearTimeout(reload);
        reload = setTimeout(loadDevices, 500);       // refreshes each device's open-alert count
      }
    };

    const connect = () => {
      setLive("connecting");
      ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
      ws.onopen = () => {
        retry = 0;
        ws.send(JSON.stringify({ type: "auth", token: session.token }));
        ping = setInterval(() => ws.readyState === 1 && ws.send("ping"), 25000);
      };
      ws.onmessage = (e) => { try { onMessage(JSON.parse(e.data)); } catch {} };
      ws.onclose = (e) => {
        clearInterval(ping);
        if (closed) return;
        setLive("offline");
        if (e.code === 4401) { signOut(); return; }
        setTimeout(connect, Math.min(15000, 1000 * 2 ** retry++));
      };
    };
    connect();
    const poll = setInterval(loadAll, 30000);        // safety net in case a message was missed
    return () => { closed = true; clearInterval(poll); clearInterval(ping); clearTimeout(reload); ws && ws.close(); };
  }, [user, loadAll, loadAlerts, loadDevices, bumpData, signOut, serverNow]);

  const deviceColor = useCallback((id) => {
    const order = devices.map((d) => d.device_id);
    const i = order.indexOf(id);
    return i >= 0 && i < 8 ? `--s${i + 1}` : "--muted";    // a device keeps its color; it never depends on a filter
  }, [devices]);

  const value = useMemo(() => ({
    user, booting, signIn, signOut, devices, alerts, feed, live, dataTick, theme, toggleTheme,
    serverNow, reload: loadAll, loadDevices, loadAlerts, deviceColor,
  }), [user, booting, signIn, signOut, devices, alerts, feed, live, dataTick, theme, serverNow, loadAll, loadDevices, loadAlerts, deviceColor]); // eslint-disable-line

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** Fetch data for a page. Keeps the previous data while reloading, and refreshes when live data arrives. */
export function useData(path, params, { live = false, every = 0 } = {}) {
  const { dataTick } = useStore();
  const [state, setState] = useState({ data: null, error: "", loading: true });
  const key = path + qs(params);
  const load = useRef(null);
  load.current = async (signal) => {
    try {
      const data = await api(key, { signal });
      setState({ data, error: "", loading: false });
    } catch (e) {
      if (e.name !== "AbortError") setState((s) => ({ ...s, error: e.message, loading: false }));
    }
  };
  useEffect(() => {
    const ctl = new AbortController();
    setState((s) => ({ ...s, loading: true }));
    load.current(ctl.signal);
    const id = every ? setInterval(() => load.current(ctl.signal), every * 1000) : null;
    return () => { ctl.abort(); id && clearInterval(id); };
  }, [key, every]);
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    if (live) load.current();
  }, [dataTick, live]);
  return { ...state, reload: () => load.current() };
}

/** Re-renders every second, for "x s ago" labels. */
export function useNow(interval = 1000) {
  const [, setN] = useState(0);
  useEffect(() => { const id = setInterval(() => setN((n) => n + 1), interval); return () => clearInterval(id); }, [interval]);
}
