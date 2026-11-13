import { useEffect, useRef } from "react";
import {
  BarController, BarElement, CategoryScale, Chart, LinearScale, LineController, LineElement, PointElement, Tooltip,
} from "chart.js";
import { useStore } from "./store";
import { dateTime, tickLabel } from "./format";

Chart.register(BarController, BarElement, CategoryScale, LinearScale, LineController, LineElement, PointElement, Tooltip);

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function baseOptions() {
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: { display: false },     // the legend is HTML above the chart
      tooltip: {
        backgroundColor: css("--surface"), titleColor: css("--ink2"), bodyColor: css("--ink"),
        borderColor: css("--border"), borderWidth: 1, padding: 10, boxPadding: 4, usePointStyle: true,
      },
    },
  };
}

export function Legend({ items, shape }) {
  if (items.length < 2) return null;
  return (
    <div className="legend">
      {items.map((it) => (
        <span key={it.name}><i className={shape} style={{ background: `var(${it.color})` }} />{it.name}</span>
      ))}
    </div>
  );
}

/** series: [{name, color: "--s1", points: [{x: epochSeconds, y}]}]. A null y leaves a gap. */
export function LineChart({ series, now, hours, fmt = (v) => v, unit = "", yMax, integer = false, label }) {
  const { theme } = useStore();
  const canvas = useRef(null);
  useEffect(() => {
    const start = now - hours * 3600;
    const opts = baseOptions();
    const grid = { color: css("--grid"), lineWidth: 1 };
    const chart = new Chart(canvas.current, {
      type: "line",
      data: {
        datasets: series.map((s) => ({
          label: s.name, data: s.points, parsing: false,
          borderColor: css(s.color), backgroundColor: css(s.color), borderWidth: 2, tension: 0, spanGaps: false,
          pointRadius: 0, pointHoverRadius: 4, pointHoverBorderWidth: 2, pointHoverBorderColor: css("--surface"),
          pointHoverBackgroundColor: css(s.color),
        })),
      },
      options: {
        ...opts,
        plugins: {
          ...opts.plugins,
          tooltip: {
            ...opts.plugins.tooltip,
            callbacks: {
              title: (items) => dateTime(items[0].parsed.x),
              label: (item) => ` ${item.dataset.label}: ${fmt(item.parsed.y)}${unit}`,
            },
          },
        },
        scales: {
          x: { type: "linear", min: start, max: now, grid, border: { color: css("--axis") },
               ticks: { color: css("--muted"), maxTicksLimit: 5, maxRotation: 0, callback: (v) => tickLabel(v, hours, 0) } },
          y: { min: 0, max: yMax, suggestedMax: integer ? 4 : undefined, grid, border: { display: false },
               ticks: { color: css("--muted"), maxTicksLimit: 5, precision: integer ? 0 : undefined, callback: (v) => fmt(v) } },
        },
      },
    });
    return () => chart.destroy();
  }, [series, now, hours, fmt, unit, yMax, integer, theme]);
  return (
    <>
      <Legend items={series} shape="line" />
      <div className="plot"><canvas ref={canvas} role="img" aria-label={label} /></div>
    </>
  );
}

/** Stacked columns: rows [{t, granted, abandoned}]. */
export function EntriesChart({ rows, hours, bucketS }) {
  const { theme } = useStore();
  const canvas = useRef(null);
  useEffect(() => {
    const opts = baseOptions();
    const surface = css("--surface");
    const bar = (label, key, color) => ({
      label, data: rows.map((r) => r[key]), backgroundColor: css(color), borderColor: surface, borderWidth: 2,
      borderRadius: 4, borderSkipped: "bottom", maxBarThickness: 24,
    });
    const chart = new Chart(canvas.current, {
      type: "bar",
      data: { labels: rows.map((r) => tickLabel(r.t, hours, bucketS)), datasets: [bar("Passed", "granted", "--s1"), bar("Abandoned", "abandoned", "--s2")] },
      options: {
        ...opts,
        scales: {
          x: { stacked: true, grid: { display: false }, border: { color: css("--axis") },
               ticks: { color: css("--muted"), maxTicksLimit: 8, maxRotation: 0, autoSkip: true } },
          y: { stacked: true, beginAtZero: true, grid: { color: css("--grid"), lineWidth: 1 }, border: { display: false },
               ticks: { color: css("--muted"), maxTicksLimit: 5, precision: 0 } },
        },
      },
    });
    return () => chart.destroy();
  }, [rows, hours, bucketS, theme]);
  return (
    <>
      <Legend items={[{ name: "Passed", color: "--s1" }, { name: "Abandoned", color: "--s2" }]} shape="box" />
      <div className="plot" style={{ height: 240 }}><canvas ref={canvas} role="img" aria-label="Stacked columns: checks passed and abandoned over time" /></div>
    </>
  );
}
