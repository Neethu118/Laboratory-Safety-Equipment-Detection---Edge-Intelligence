const nf = new Intl.NumberFormat();
export const int = (v) => (v == null ? "—" : nf.format(Math.round(v)));
export const dec = (v, d = 1) =>
  v == null ? "—" : Number(v).toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: d });
export const pct = (v) => (v == null ? "—" : Math.round(v * 100) + "%");
export const secs = (v) => (v == null ? "—" : v < 10 ? v.toFixed(1) + " s" : Math.round(v) + " s");

export function ago(s) {
  if (s == null) return "never";
  s = Math.max(0, Math.round(s));
  if (s < 10) return "just now";
  if (s < 120) return s + " s ago";
  if (s < 7200) return Math.round(s / 60) + " min ago";
  if (s < 172800) return Math.round(s / 3600) + " h ago";
  return Math.round(s / 86400) + " days ago";
}

export const clock = (t) =>
  new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
export const dateTime = (t) =>
  new Date(t * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" });

export function tickLabel(t, hours, bucketS) {
  const d = new Date(t * 1000);
  if (bucketS >= 86400) return d.toLocaleDateString([], { day: "numeric", month: "short" });
  if (hours <= 24) return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return d.toLocaleDateString([], { day: "numeric", month: "short" }) + " " + d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export const KIND_LABEL = {
  check_started: "Check started",
  access_granted: "Check passed",
  check_abandoned: "Check abandoned",
};

export const RANGES = [
  ["1 hour", 1], ["6 hours", 6], ["24 hours", 24], ["3 days", 72], ["7 days", 168], ["30 days", 720],
];

/** Every bucket in the window (empty ones as zeros), aligned to the server's buckets. */
export function fillBuckets(stats) {
  if (!stats || !stats.buckets.length) return [];
  const bs = stats.bucket_s, end = stats.now, start = end - stats.hours * 3600;
  const byTime = new Map(stats.buckets.map((b) => [b[0], b]));
  let t = stats.buckets[0][0];
  while (t - bs >= start) t -= bs;
  const out = [];
  for (; t <= end; t += bs) {
    const b = byTime.get(t);
    out.push({ t, granted: b ? b[1] : 0, abandoned: b ? b[2] : 0 });
  }
  return out;
}

/** Break a line where the device went quiet, instead of drawing across the gap. */
export function toPoints(times, values) {
  const dts = times.slice(1).map((t, i) => t - times[i]).sort((a, b) => a - b);
  const gap = Math.max(120, 4 * (dts[Math.floor(dts.length / 2)] || 0));
  const pts = [];
  times.forEach((t, i) => {
    if (i > 0 && t - times[i - 1] > gap) pts.push({ x: (times[i - 1] + t) / 2, y: null });
    pts.push({ x: t, y: values[i] == null ? null : values[i] });
  });
  return pts;
}
