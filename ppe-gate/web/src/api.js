const KEY = "gate-token";

function read() {
  try { return sessionStorage.getItem(KEY) || ""; } catch { return ""; }
}

export const session = {
  token: read(),
  onExpire: () => {},
  set(t) { this.token = t; try { sessionStorage.setItem(KEY, t); } catch {} },
  clear() { this.token = ""; try { sessionStorage.removeItem(KEY); } catch {} },
};

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

export function qs(params = {}) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== "" && v != null) p.set(k, v);
  const s = p.toString();
  return s ? "?" + s : "";
}

async function request(path, { method = "GET", body, signal } = {}) {
  const res = await fetch(path, {
    method, signal,
    headers: { ...(body ? { "Content-Type": "application/json" } : {}), ...(session.token ? { Authorization: "Bearer " + session.token } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && session.token && !path.includes("/auth/login")) {
    session.onExpire();
    throw new ApiError(401, "Your session has ended. Sign in again.");
  }
  return res;
}

export async function api(path, opts = {}) {
  const res = await request(path, opts);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : Array.isArray(j.detail) ? j.detail.map((d) => d.msg).join("; ") : detail;
    } catch {}
    throw new ApiError(res.status, detail);
  }
  return res.json();
}

export async function download(path, filename) {
  const res = await request(path);
  if (!res.ok) throw new ApiError(res.status, "Export failed");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
