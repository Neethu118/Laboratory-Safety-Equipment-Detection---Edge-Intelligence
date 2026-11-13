import { useState } from "react";

const LEVEL = { viewer: 1, operator: 2, admin: 3 };
export const can = (user, role) => !!user && LEVEL[user.role] >= LEVEL[role];
export const tzMinutes = () => -new Date().getTimezoneOffset();

/** A value kept in localStorage (a remembered time range, say). Falls back quietly if storage is blocked. */
export function useSaved(key, initial) {
  const [value, setValue] = useState(() => {
    try { const v = JSON.parse(localStorage.getItem(key)); return v ?? initial; } catch { return initial; }
  });
  const set = (v) => {
    setValue(v);
    try { localStorage.setItem(key, JSON.stringify(v)); } catch {}
  };
  return [value, set];
}
