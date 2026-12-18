/* SOR Analytics dashboard
 * Reads data/analytics.json and data/replay.json (both produced by scripts/run_pipeline.py).
 * No build step: plain JavaScript + Chart.js + SheetJS, so it runs on GitHub Pages as-is.
 */
"use strict";

const C = {
  buy: "#22c55e", sell: "#ef4444", hold: "#94a3b8", accent: "#6366f1", violet: "#8b5cf6",
  cyan: "#06b6d4", amber: "#f59e0b", pink: "#ec4899", grid: "rgba(148,163,184,.08)", text: "#8b97ad",
};
const MODEL_COLORS = {
  "Logistic Regression": C.cyan, "LightGBM": C.accent, "XGBoost": C.amber,
  "Rule-based signal (dashboard)": C.pink, "Majority class (always Hold)": C.hold,
};
const GROUP_COLORS = {
  "Imbalance": C.accent, "Order flow": C.violet, "Price formation": C.cyan, "Liquidity": "#14b8a6",
  "Momentum": C.amber, "Volatility & activity": C.pink, "Time": C.hold, "Other": "#64748b",
};

Chart.defaults.color = C.text;
Chart.defaults.font.family = "Inter, system-ui, sans-serif";
Chart.defaults.font.size = 11.5;
Chart.defaults.borderColor = C.grid;
Chart.defaults.plugins.legend.labels.boxWidth = 10;
Chart.defaults.plugins.legend.labels.boxHeight = 10;
Chart.defaults.plugins.tooltip.backgroundColor = "rgba(15,21,34,.95)";
Chart.defaults.plugins.tooltip.borderColor = "#22304a";
Chart.defaults.plugins.tooltip.borderWidth = 1;
Chart.defaults.plugins.tooltip.padding = 10;
Chart.defaults.animation.duration = 400;

let A = null;        // analytics.json
let R = null;        // replay.json
const charts = {};
const EXPORTS = {};  // export key -> () => array of row objects
const rendered = new Set();

// ------------------------------------------------------------------ helpers
const $ = (id) => document.getElementById(id);
const fmt = (n, d = 2) => (n == null || isNaN(n) ? "–" : Number(n).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }));
const pct = (x, d = 1) => (x == null ? "–" : (x * 100).toFixed(d) + "%");
const bps = (x, d = 2) => (x == null ? "–" : (x > 0 ? "+" : "") + Number(x).toFixed(d) + " bps");
const sigTag = (s) => `<span class="tag ${s.toLowerCase()}">${s}</span>`;
const short = (n) => (n >= 1e6 ? (n / 1e6).toFixed(2) + "M" : n >= 1e3 ? (n / 1e3).toFixed(1) + "k" : String(n));

function kpi(label, value, sub, cls = "") {
  return `<div class="kpi"><label>${label}</label><div class="v ${cls}">${value}</div><div class="s">${sub || ""}</div></div>`;
}
function table(el, cols, rows, rowClass) {
  const head = "<tr>" + cols.map((c) => `<th class="${c.num ? "num" : ""}">${c.label}</th>`).join("") + "</tr>";
  const body = rows.map((r, i) => `<tr class="${rowClass ? rowClass(r, i) : ""}">` +
    cols.map((c) => `<td class="${c.num ? "num" : ""}">${c.f ? c.f(r[c.key], r) : r[c.key] ?? "–"}</td>`).join("") + "</tr>").join("");
  el.innerHTML = `<thead>${head}</thead><tbody>${body}</tbody>`;
}
function make(id, config) {
  if (charts[id]) charts[id].destroy();
  charts[id] = new Chart($(id), config);
  return charts[id];
}
const axis = (title, extra = {}) => ({ grid: { color: C.grid }, title: title ? { display: true, text: title } : undefined, ...extra });

// ------------------------------------------------------------------ boot
async function boot() {
  if (new URLSearchParams(location.search).has("shot")) { document.body.classList.add("static"); Chart.defaults.animation = false; }
  try {
    const [a, r] = await Promise.all([fetch("data/analytics.json").then((x) => x.json()),
                                      fetch("data/replay.json").then((x) => x.json())]);
    A = a; R = r;
  } catch (e) {
    $("loading").innerHTML = `<span>Could not load data (${e}). Serve the docs/ folder over HTTP, e.g. <code>python -m http.server -d docs</code>.</span>`;
    return;
  }
  document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => show(t.dataset.tab)));
  const initial = (location.hash || "#overview").slice(1);
  show(["overview", "replay", "research", "models", "method"].includes(initial) ? initial : "overview");
  registerStaticExports();
  addExportButtons();
  $("loading").classList.add("hide");
}

// Exports that only need the loaded data work even before their tab has been opened.
function registerStaticExports() {
  const rs = A.research, M = A.models, bt = A.backtest;
  Object.assign(EXPORTS, {
    price: () => A.profile.price_5m.map(([t, m]) => ({ time: t, mid_price: m })),
    daily: () => A.profile.daily,
    "rs-horizon": () => rs.by_horizon,
    "rs-hit": () => rs.by_horizon.filter((x) => x.signal !== "NEUTRAL"),
    "rs-deciles": () => rs.imbalance_deciles,
    "rs-thresh": () => rs.threshold_sweep,
    "rs-table": () => rs.by_horizon,
    "md-board": () => M.leaderboard,
    "md-cm": () => { const cm = M.details[M.selected].confusion_matrix; return ["Sell", "Hold", "Buy"].map((t, i) => ({ actual: t, pred_Sell: cm[i][0], pred_Hold: cm[i][1], pred_Buy: cm[i][2] })); },
    "md-imp": () => A.importance.gain,
    "md-labels": () => A.labels.distribution,
    "md-cal": () => M.calibration,
    "md-bt": () => Object.keys(bt).flatMap((n) => bt[n].equity.map(([t, v]) => ({ model: n, time: t, cum_net_bps: v }))),
    "md-fee": () => Object.keys(bt).filter((n) => bt[n].fee_sensitivity).flatMap((n) => bt[n].fee_sensitivity.map((f) => ({ model: n, ...f }))),
    "md-bt-table": () => Object.keys(bt).map((n) => { const { equity, fee_sensitivity, ...x } = bt[n]; return { model: n, ...x }; }),
  });
}

function show(tab) {
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === tab));
  document.querySelectorAll(".page").forEach((p) => p.classList.toggle("active", p.id === "page-" + tab));
  history.replaceState(null, "", "#" + tab);
  if (!rendered.has(tab)) {
    ({ overview: renderOverview, replay: initReplay, research: renderResearch, models: renderModels, method: renderMethod })[tab]();
    rendered.add(tab);
  }
}

function addExportButtons() {
  document.querySelectorAll("[data-export]").forEach((card) => {
    const b = document.createElement("button");
    b.className = "xls";
    b.textContent = "⤓ Excel";
    b.title = "Download the data behind this panel";
    b.onclick = () => {
      const key = card.dataset.export;
      const rows = EXPORTS[key] ? EXPORTS[key]() : [];
      if (!rows.length) return alert("Start the replay first so this panel has data.");
      const wb = XLSX.utils.book_new();
      XLSX.utils.book_append_sheet(wb, XLSX.utils.json_to_sheet(rows), key.slice(0, 30));
      XLSX.writeFile(wb, `sor_${key}.xlsx`);
    };
    card.appendChild(b);
  });
}

// ================================================================== OVERVIEW
function renderOverview() {
  const P = A.profile, M = A.models, bt = A.backtest;
  const best = M.leaderboard.find((m) => m.model === M.selected);
  const base = M.leaderboard.find((m) => m.model.startsWith("Majority"));
  const rs = A.research.by_horizon;
  const at = (h, s) => rs.find((x) => x.horizon === h && x.signal === s);
  const hit1 = (at("1s", "BUY").hit_rate_when_moved + at("1s", "SELL").hit_rate_when_moved) / 2;
  const dec = A.research.imbalance_deciles;
  const bestBt = bt[M.selected];

  $("ov-rows").textContent = short(P.rows);
  $("rs-rows").textContent = short(P.rows);
  $("pl-feat").textContent = `${A.config.n_features} causal microstructure features`;
  $("data-badge").textContent = `${P.symbol} · ${P.levels}-level LOB · ${P.start.slice(0, 10)} → ${P.end.slice(0, 10)}`;
  $("hero-meta").innerHTML = [
    `<span class="pill"><b>${short(P.rows)}</b> snapshots</span>`,
    `<span class="pill"><b>${P.levels}</b> levels per side</span>`,
    `<span class="pill">every <b>${P.median_interval_ms} ms</b></span>`,
    `<span class="pill"><b>${A.profile.daily.length}</b> trading days</span>`,
    `<span class="pill">pipeline runtime <b>${Math.round(A.runtime_s)} s</b></span>`,
  ].join("");

  $("ov-kpis").innerHTML = [
    kpi("BTCUSDT move", (P.return_pct > 0 ? "+" : "") + P.return_pct + "%", `${fmt(P.first_mid, 0)} → ${fmt(P.last_mid, 0)} USDT`, P.return_pct > 0 ? "up" : "down"),
    kpi("Spread at 1 tick", pct(P.one_tick_spread_share), `median ${fmt(P.median_spread_bps, 3)} bps · deep, liquid book`),
    kpi("Signal direction accuracy", pct(hit1), "when price moved within 1 s of a rule signal", "up"),
    kpi("Best model · macro F1", fmt(best.macro_f1, 3), `vs ${fmt(base.macro_f1, 3)} always-Hold baseline (+${Math.round((best.macro_f1 / base.macro_f1 - 1) * 100)}%)`, "acc"),
    kpi("Gross edge per trade", bps(bestBt.avg_gross_bps), `${bestBt.trades} trades · hit rate ${pct(bestBt.hit_rate)} · out-of-sample`),
    kpi("Break-even fee", fmt(bestBt.breakeven_fee_bps_per_side, 2) + " bps", "per side: the edge only survives maker-level fees"),
  ].join("");

  // findings
  const top = dec[dec.length - 1], bot = dec[0];
  const gain = A.importance.gain;
  $("ov-findings").innerHTML = [
    `<b>Imbalance predicts direction.</b> In the most bid-heavy decile the next 10 s returned <b>${bps(top.fwd_bps)}</b> on average (price rose ${pct(top.p_up, 0)} of the time) vs <b>${bps(bot.fwd_bps)}</b> in the most ask-heavy decile.`,
    `<b>The rule signal is right, but briefly.</b> When the price moved within 1 s it moved the signalled way <b>${pct(hit1, 0)}</b> of the time; by 60 s this falls to ~${pct((at("60s", "BUY").hit_rate_when_moved + at("60s", "SELL").hit_rate_when_moved) / 2, 0)}.`,
    `<b>ML adds a measurable lift.</b> On two unseen days, ${M.selected} reached macro F1 <b>${fmt(best.macro_f1, 3)}</b> vs ${fmt(base.macro_f1, 3)} for always-Hold and ${fmt(M.leaderboard.find((m) => m.model.startsWith("Rule")).macro_f1, 3)} for the rule.`,
    `<b>Volatility says <i>whether</i>, imbalance says <i>which way</i>.</b> Top features: ${gain.slice(0, 3).map((g) => `<code>${g.feature}</code>`).join(", ")}, then imbalance measures.`,
    `<b>Costs decide everything.</b> A ~${fmt(bestBt.avg_gross_bps, 1)} bps gross edge breaks even at ~${fmt(bestBt.breakeven_fee_bps_per_side, 2)} bps per side: this argues for <b>passive (maker) routing</b>, which is exactly what an SOR is for.`,
  ].map((x) => `<li>${x}</li>`).join("");

  // price chart with split shading
  const labels = P.price_5m.map((p) => p[0]);
  const vals = P.price_5m.map((p) => p[1]);
  const iTrain = labels.findIndex((l) => l.slice(0, 10) > A.config.train_end);
  const iVal = labels.findIndex((l) => l.slice(0, 10) > A.config.val_end);
  const shade = {
    id: "shade",
    beforeDatasetsDraw(ch) {
      const { ctx, chartArea: a, scales: { x } } = ch;
      const zones = [[0, iTrain, "rgba(99,102,241,.06)", "TRAIN"], [iTrain, iVal, "rgba(245,158,11,.08)", "VALIDATION"], [iVal, labels.length - 1, "rgba(34,197,94,.08)", "TEST"]];
      ctx.save();
      zones.forEach(([s, e, col, name]) => {
        if (s < 0 || e < 0) return;
        const x0 = x.getPixelForValue(s), x1 = x.getPixelForValue(e);
        ctx.fillStyle = col; ctx.fillRect(x0, a.top, x1 - x0, a.bottom - a.top);
        ctx.fillStyle = "rgba(203,213,225,.55)"; ctx.font = "600 10px Inter"; ctx.fillText(name, x0 + 6, a.top + 12);
      });
      ctx.restore();
    },
  };
  make("ov-price", {
    type: "line",
    data: { labels, datasets: [{ data: vals, borderColor: C.accent, borderWidth: 1.6, pointRadius: 0, fill: true, tension: 0.2,
      backgroundColor: (c) => { const g = c.chart.ctx.createLinearGradient(0, 0, 0, 320); g.addColorStop(0, "rgba(99,102,241,.35)"); g.addColorStop(1, "rgba(99,102,241,0)"); return g; } }] },
    options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, interaction: { intersect: false, mode: "index" },
      scales: { x: axis(null, { ticks: { maxTicksLimit: 12, callback: (v, i) => labels[i].slice(5, 10) } }), y: axis("USDT") } },
    plugins: [shade],
  });
  EXPORTS.price = () => P.price_5m.map(([t, m]) => ({ time: t, mid_price: m }));

  table($("ov-daily"), [
    { key: "day", label: "Date (UTC)" },
    { key: "snapshots", label: "Snapshots", num: true, f: (v) => fmt(v, 0) },
    { key: "open", label: "Open", num: true, f: (v) => fmt(v, 1) },
    { key: "high", label: "High", num: true, f: (v) => fmt(v, 1) },
    { key: "low", label: "Low", num: true, f: (v) => fmt(v, 1) },
    { key: "close", label: "Close", num: true, f: (v) => fmt(v, 1) },
    { key: "chg", label: "Change", num: true, f: (v) => `<span style="color:${v >= 0 ? C.buy : C.sell}">${v >= 0 ? "+" : ""}${fmt(v, 2)}%</span>` },
    { key: "avg_spread", label: "Avg spread", num: true, f: (v) => fmt(v, 3) },
    { key: "vol_bps", label: "Tick vol (bps)", num: true, f: (v) => fmt(v, 3) },
    { key: "split", label: "Split", f: (v) => `<span class="tag ${v === "test" ? "buy" : v === "val" ? "neutral" : "acc"}">${v}</span>` },
  ], P.daily.map((d) => ({ ...d, chg: (d.close / d.open - 1) * 100,
    split: d.day <= A.config.train_end ? "train" : d.day <= A.config.val_end ? "val" : "test" })));
  EXPORTS.daily = () => P.daily;
}

// ================================================================== REPLAY
const RP = { i: 0, timer: null, speed: 4, window: 120, routeCounts: {}, graded: [] };
const F = {}; // field -> index

function initReplay() {
  R.fields.forEach((f, i) => (F[f] = i));
  $("rp-model-name").textContent = `${R.model} · next ${R.horizon_s} s`;
  $("rp-scrub").max = R.frames.length - 1;
  $("rp-play").onclick = togglePlay;
  $("rp-scrub").oninput = (e) => seek(+e.target.value);
  document.querySelectorAll("#rp-speed button").forEach((b) => (b.onclick = () => {
    document.querySelectorAll("#rp-speed button").forEach((x) => x.classList.toggle("on", x === b));
    RP.speed = +b.dataset.speed;
    if (RP.timer) { stop(); play(); }
  }));
  const first = R.frames[0][F.t], last = R.frames[R.frames.length - 1][F.t];
  $("rp-note").textContent = `Out-of-sample session ${first.slice(0, 16)} → ${last.slice(11, 16)} UTC (test period, 1 frame = 1 s). ` +
    `Probabilities come from ${R.model}, which never saw these data during training.`;

  const lineOpts = (yTitle, extra = {}) => ({ maintainAspectRatio: false, animation: false, plugins: { legend: { display: false } },
    scales: { x: { display: false }, y: axis(yTitle, extra) } });
  make("rp-price-chart", { type: "line", data: { labels: [], datasets: [
    { data: [], borderColor: C.accent, borderWidth: 1.8, pointRadius: 0, tension: 0.25, fill: false },
    { type: "scatter", data: [], pointStyle: "triangle", pointRadius: 6, backgroundColor: C.buy },
    { type: "scatter", data: [], pointStyle: "triangle", rotation: 180, pointRadius: 6, backgroundColor: C.sell },
  ] }, options: lineOpts("USDT") });
  make("rp-obi-chart", { type: "line", data: { labels: [], datasets: [
    { data: [], borderColor: C.violet, borderWidth: 1.6, pointRadius: 0, tension: 0.25, fill: { target: { value: 0 }, above: "rgba(34,197,94,.12)", below: "rgba(239,68,68,.12)" } },
    { data: [], borderColor: C.buy, borderDash: [6, 5], borderWidth: 1.2, pointRadius: 0 },
    { data: [], borderColor: C.sell, borderDash: [6, 5], borderWidth: 1.2, pointRadius: 0 },
  ] }, options: lineOpts("imbalance", { min: -1, max: 1 }) });
  make("rp-route-chart", { type: "doughnut", data: { labels: [], datasets: [{ data: [], borderWidth: 0,
    backgroundColor: [C.buy, C.sell, C.hold, C.cyan, C.amber] }] },
    options: { maintainAspectRatio: false, cutout: "62%", animation: { duration: 200 }, plugins: { legend: { position: "right", labels: { font: { size: 11 } } } } } });
  make("rp-outcome-chart", { type: "bar", data: { labels: [], datasets: [{ data: [], backgroundColor: [] , borderRadius: 3 }] },
    options: { maintainAspectRatio: false, animation: false, plugins: { legend: { display: false },
      tooltip: { callbacks: { label: (c) => `captured ${bps(c.raw)}` } } },
      scales: { x: { display: false }, y: axis("bps captured") } } });

  EXPORTS["rp-price"] = () => R.frames.slice(Math.max(0, RP.i - RP.window), RP.i + 1).map((f) => ({ time: f[F.t], mid: f[F.mid], signal: f[F.signal] }));
  EXPORTS["rp-obi"] = () => R.frames.slice(Math.max(0, RP.i - RP.window), RP.i + 1).map((f) => ({ time: f[F.t], obi_l1: f[F.obi1], obi_l10: f[F.obi10], heat: f[F.heat] }));
  EXPORTS["rp-book"] = () => { const f = R.frames[RP.i]; return f[F.bids].map((b, k) => ({ level: k + 1, bid_px: b[0], bid_sz: b[1], ask_px: f[F.asks][k][0], ask_sz: f[F.asks][k][1] })); };
  EXPORTS["rp-routes"] = () => Object.entries(RP.routeCounts).map(([route, n]) => ({ route, count: n }));
  EXPORTS["rp-outcome"] = () => RP.graded.map((g) => ({ time: g.t, source: g.src, call: g.call, fwd_10s_bps: g.fwd, correct: g.ok }));
  const start = +new URLSearchParams(location.search).get("frame") || 0;   // deep link: ?frame=600#replay
  seek(Math.min(Math.max(start, 0), R.frames.length - 1));
}

function togglePlay() { RP.timer ? stop() : play(); }
function play() {
  $("rp-play").textContent = "❚❚ Pause";
  RP.timer = setInterval(() => { if (RP.i >= R.frames.length - 1) return stop(); step(RP.i + 1); }, 1000 / RP.speed);
}
function stop() { clearInterval(RP.timer); RP.timer = null; $("rp-play").textContent = "▶ Play"; }

function seek(i) {
  // rebuild cumulative state from the start so tallies stay consistent
  RP.routeCounts = {}; RP.graded = []; $("rp-feed").innerHTML = "";
  for (let k = 0; k <= i; k++) accumulate(k, k > i - 8);
  RP.i = i;
  const lo = Math.max(0, i - RP.window);
  const pc = charts["rp-price-chart"], oc = charts["rp-obi-chart"];
  pc.data.labels = []; pc.data.datasets.forEach((d) => (d.data = []));
  oc.data.labels = []; oc.data.datasets.forEach((d) => (d.data = []));
  for (let k = lo; k <= i; k++) pushCharts(k);
  draw(i);
}

function step(i) { accumulate(i, true); RP.i = i; pushCharts(i); trim(); draw(i); }

function accumulate(k, feed) {
  const f = R.frames[k];
  RP.routeCounts[f[F.route]] = (RP.routeCounts[f[F.route]] || 0) + 1;
  const prev = k > 0 ? R.frames[k - 1] : null;
  if (feed && prev && prev[F.signal] !== f[F.signal]) addFeed(f[F.t], `${sigTag(f[F.signal])} imbalance ${fmt(f[F.obi1], 2)} → ${f[F.route]}`);
  if (feed && f[F.cond] !== "TIGHT") addFeed(f[F.t], `<span class="tag sell">${f[F.cond]}</span> spread ${fmt(f[F.spread], 2)}: routing adjusted`);
  // grade the call made `h` frames ago: its outcome is only known now (no look-ahead)
  const h = Math.round(R.horizon_s);
  if (k >= h) {
    const g = R.frames[k - h];
    const fwd = g[F.fwd_bps];
    if (g[F.signal] !== "NEUTRAL") {
      const dir = g[F.signal] === "BUY" ? 1 : -1;
      RP.graded.push({ t: g[F.t], src: "rule", call: g[F.signal], fwd, cap: dir * fwd, ok: dir * fwd > 0 });
    }
    const p = [g[F.p_sell], g[F.p_hold], g[F.p_buy]];
    const am = p.indexOf(Math.max(...p));
    if (am !== 1) {
      const dir = am === 2 ? 1 : -1;
      RP.graded.push({ t: g[F.t], src: "model", call: am === 2 ? "BUY" : "SELL", fwd, cap: dir * fwd, ok: dir * fwd > 0 });
    }
  }
}

function pushCharts(k) {
  const f = R.frames[k], pc = charts["rp-price-chart"], oc = charts["rp-obi-chart"];
  const lab = f[F.t].slice(11);
  pc.data.labels.push(lab);
  pc.data.datasets[0].data.push(f[F.mid]);
  if (f[F.signal] === "BUY" && (k === 0 || R.frames[k - 1][F.signal] !== "BUY")) pc.data.datasets[1].data.push({ x: lab, y: f[F.mid] });
  if (f[F.signal] === "SELL" && (k === 0 || R.frames[k - 1][F.signal] !== "SELL")) pc.data.datasets[2].data.push({ x: lab, y: f[F.mid] });
  oc.data.labels.push(lab);
  oc.data.datasets[0].data.push(f[F.obi1]);
  oc.data.datasets[1].data.push(0.3);
  oc.data.datasets[2].data.push(-0.3);
}

function trim() {
  const pc = charts["rp-price-chart"], oc = charts["rp-obi-chart"];
  while (pc.data.labels.length > RP.window) {
    const gone = pc.data.labels.shift();
    pc.data.datasets[0].data.shift();
    [1, 2].forEach((j) => (pc.data.datasets[j].data = pc.data.datasets[j].data.filter((p) => p.x !== gone)));
  }
  while (oc.data.labels.length > RP.window) { oc.data.labels.shift(); oc.data.datasets.forEach((d) => d.data.shift()); }
}

function draw(i) {
  const f = R.frames[i], prev = i > 0 ? R.frames[i - 1] : f;
  const sig = f[F.signal];
  $("rp-scrub").value = i;
  $("rp-clock").textContent = f[F.t].slice(11) + " UTC";
  const card = $("rp-signal-card");
  card.className = "card signal-card " + sig.toLowerCase();
  $("rp-signal").textContent = sig === "NEUTRAL" ? "HOLD" : sig;
  $("rp-reason").textContent = sig === "BUY" ? `Bids outweigh asks at the top (${fmt(f[F.obi1], 2)}) and across 10 levels (${fmt(f[F.obi10], 2)}).`
    : sig === "SELL" ? `Asks outweigh bids at the top (${fmt(f[F.obi1], 2)}) and across 10 levels (${fmt(f[F.obi10], 2)}).`
    : `No clear pressure: top-of-book ${fmt(f[F.obi1], 2)}, depth ${fmt(f[F.obi10], 2)}.`;
  $("rp-route").textContent = "Route → " + f[F.route];
  $("rp-route").title = (A.routes || {})[f[F.route]] || "";

  const ps = f[F.p_sell], ph = f[F.p_hold], pb = f[F.p_buy];
  const segs = $("rp-prob").children;
  [[ps, "Sell"], [ph, "Hold"], [pb, "Buy"]].forEach(([p, n], k) => { segs[k].style.width = (p * 100).toFixed(1) + "%"; segs[k].textContent = p > 0.12 ? `${n} ${Math.round(p * 100)}%` : ""; });
  const mlIdx = [ps, ph, pb].indexOf(Math.max(ps, ph, pb));
  const ml = ["SELL", "HOLD", "BUY"][mlIdx];
  $("rp-ml-call").innerHTML = `Model call: <span style="color:${[C.sell, C.hold, C.buy][mlIdx]}">${ml}</span> <small class="hint">(${Math.round(Math.max(ps, ph, pb) * 100)}% confident)</small>`;
  const ruleCall = sig === "NEUTRAL" ? "HOLD" : sig;
  $("rp-agree").textContent = ruleCall === ml ? "✓ Rule engine and model agree" : `Rule says ${ruleCall}, model says ${ml}: the model is more conservative because a ${R.label_threshold_bps} bps move is needed to count.`;

  drawGauge(f[F.heat]);
  $("rp-heat").textContent = Math.round(f[F.heat]);
  $("rp-mid").textContent = fmt(f[F.mid], 2);
  const d = f[F.mid] - prev[F.mid];
  $("rp-mid-chg").innerHTML = `<span style="color:${d > 0 ? C.buy : d < 0 ? C.sell : C.text}">${d >= 0 ? "+" : ""}${fmt(d, 2)}</span> vs previous second`;
  $("rp-spread").textContent = fmt(f[F.spread], 2);
  $("rp-cond").textContent = f[F.cond] === "TIGHT" ? "1 tick · tight" : f[F.cond].toLowerCase();
  $("rp-obi1").textContent = (f[F.obi1] > 0 ? "+" : "") + fmt(f[F.obi1], 3);
  $("rp-obi10").textContent = (f[F.obi10] > 0 ? "+" : "") + fmt(f[F.obi10], 3);
  drawLadder(f);

  charts["rp-price-chart"].update("none");
  charts["rp-obi-chart"].update("none");
  const rc = charts["rp-route-chart"];
  rc.data.labels = Object.keys(RP.routeCounts);
  rc.data.datasets[0].data = Object.values(RP.routeCounts);
  rc.update("none");
  drawScore();
}

function drawGauge(score) {
  const cv = $("rp-gauge"), ctx = cv.getContext("2d");
  const W = cv.clientWidth || 260;
  cv.width = W * devicePixelRatio; cv.height = 130 * devicePixelRatio;
  ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
  const cx = W / 2, cy = 118, rad = Math.min(W / 2 - 14, 100);
  const grad = ctx.createLinearGradient(cx - rad, 0, cx + rad, 0);
  grad.addColorStop(0, C.sell); grad.addColorStop(0.5, "#64748b"); grad.addColorStop(1, C.buy);
  ctx.lineWidth = 16; ctx.lineCap = "round";
  ctx.strokeStyle = "#1e293b"; ctx.beginPath(); ctx.arc(cx, cy, rad, Math.PI, 2 * Math.PI); ctx.stroke();
  ctx.strokeStyle = grad; ctx.beginPath(); ctx.arc(cx, cy, rad, Math.PI, Math.PI + Math.PI * (score / 100)); ctx.stroke();
  const a = Math.PI + Math.PI * (score / 100);
  ctx.strokeStyle = "#fff"; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx + Math.cos(a) * (rad - 26), cy + Math.sin(a) * (rad - 26)); ctx.stroke();
  ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.arc(cx, cy, 5, 0, 2 * Math.PI); ctx.fill();
}

function drawLadder(f) {
  const bids = f[F.bids], asks = f[F.asks];
  const mx = Math.max(...bids.map((b) => b[1]), ...asks.map((a) => a[1]), 1e-9);
  let html = `<div class="ladder-head"><span>Bid size</span><span>Bid · Ask</span><span>Ask size</span></div>`;
  for (let k = 0; k < bids.length; k++) {
    html += `<div class="lrow"><div class="bid" style="--w:${(bids[k][1] / mx) * 100}%"><span>${fmt(bids[k][1], 3)}</span></div>` +
      `<div class="px">${fmt(bids[k][0], 1)} · ${fmt(asks[k][0], 1)}</div>` +
      `<div class="ask" style="--w:${(asks[k][1] / mx) * 100}%"><span>${fmt(asks[k][1], 3)}</span></div></div>`;
  }
  $("rp-ladder").innerHTML = html;
}

function drawScore() {
  const S = (src) => { const g = RP.graded.filter((x) => x.src === src); const ok = g.filter((x) => x.ok).length;
    return { n: g.length, hit: g.length ? ok / g.length : null, cap: g.length ? g.reduce((s, x) => s + x.cap, 0) / g.length : null }; };
  const r = S("rule"), m = S("model");
  $("rp-score").innerHTML =
    `<div class="score"><label>Rule engine hit rate</label><b>${pct(r.hit)}</b><small>${r.n} graded calls · ${bps(r.cap)} avg</small></div>` +
    `<div class="score"><label>Model hit rate</label><b>${pct(m.hit)}</b><small>${m.n} graded calls · ${bps(m.cap)} avg</small></div>`;
  const last = RP.graded.slice(-40);
  const oc = charts["rp-outcome-chart"];
  oc.data.labels = last.map((g) => `${g.t.slice(11)} ${g.src} ${g.call}`);
  oc.data.datasets[0].data = last.map((g) => g.cap);
  oc.data.datasets[0].backgroundColor = last.map((g) => (g.ok ? "rgba(34,197,94,.75)" : "rgba(239,68,68,.75)"));
  oc.update("none");
}

function addFeed(t, html) {
  const el = $("rp-feed");
  el.insertAdjacentHTML("afterbegin", `<div><time>${t.slice(11)}</time><span>${html}</span></div>`);
  while (el.children.length > 40) el.lastChild.remove();
}

// ================================================================== RESEARCH
function renderResearch() {
  const rs = A.research.by_horizon, H = ["1s", "5s", "10s", "30s", "60s"];
  const get = (h, s) => rs.find((x) => x.horizon === h && x.signal === s);
  const dec = A.research.imbalance_deciles;
  $("rs-kpis").innerHTML = [
    kpi("BUY signal · next 10 s", bps(get("10s", "BUY").mean_bps), `${short(get("10s", "BUY").count)} signals`, "up"),
    kpi("SELL signal · next 10 s", bps(get("10s", "SELL").mean_bps), `${short(get("10s", "SELL").count)} signals`, "down"),
    kpi("Direction right (1 s, when moved)", pct((get("1s", "BUY").hit_rate_when_moved + get("1s", "SELL").hit_rate_when_moved) / 2), "average of BUY and SELL", "acc"),
    kpi("Top vs bottom decile", bps(dec[9].fwd_bps - dec[0].fwd_bps), "10 s return spread across imbalance deciles"),
    kpi("Signal coverage", pct(1 - (A.research.signal_mix.NEUTRAL || 0) / A.profile.rows), "of snapshots carry a BUY or SELL"),
  ].join("");

  make("rs-horizon-chart", { type: "line", data: { labels: H, datasets: ["BUY", "SELL", "NEUTRAL"].map((s) => ({
    label: s, data: H.map((h) => get(h, s).mean_bps), borderColor: { BUY: C.buy, SELL: C.sell, NEUTRAL: C.hold }[s],
    backgroundColor: { BUY: C.buy, SELL: C.sell, NEUTRAL: C.hold }[s], borderWidth: 2.2, pointRadius: 4, tension: 0.3 })) },
    options: { maintainAspectRatio: false, scales: { x: axis("horizon"), y: axis("mean forward return (bps)") } } });
  EXPORTS["rs-horizon"] = () => rs;

  make("rs-hit-chart", { type: "bar", data: { labels: H, datasets: [
    { label: "BUY · when moved", data: H.map((h) => get(h, "BUY").hit_rate_when_moved), backgroundColor: "rgba(34,197,94,.75)", borderRadius: 4 },
    { label: "SELL · when moved", data: H.map((h) => get(h, "SELL").hit_rate_when_moved), backgroundColor: "rgba(239,68,68,.75)", borderRadius: 4 },
    { type: "line", label: "coin flip", data: H.map(() => 0.5), borderColor: C.hold, borderDash: [5, 5], pointRadius: 0, borderWidth: 1.2 },
  ] }, options: { maintainAspectRatio: false, scales: { x: axis("horizon"), y: axis("hit rate", { min: 0.4, max: 0.9, ticks: { callback: (v) => pct(v, 0) } }) },
    plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${pct(c.raw)}` } } } } });
  EXPORTS["rs-hit"] = () => rs.filter((x) => x.signal !== "NEUTRAL");

  make("rs-decile-chart", { type: "bar", data: { labels: dec.map((d) => `D${d.decile}`), datasets: [
    { label: "mean 10 s return (bps)", data: dec.map((d) => d.fwd_bps), backgroundColor: dec.map((d) => (d.fwd_bps >= 0 ? "rgba(34,197,94,.75)" : "rgba(239,68,68,.75)")), borderRadius: 4, yAxisID: "y" },
    { type: "line", label: "P(up)", data: dec.map((d) => d.p_up), borderColor: C.cyan, pointRadius: 3, borderWidth: 2, yAxisID: "y2", tension: 0.3 },
    { type: "line", label: "P(down)", data: dec.map((d) => d.p_down), borderColor: C.amber, pointRadius: 3, borderWidth: 2, yAxisID: "y2", tension: 0.3 },
  ] }, options: { maintainAspectRatio: false, scales: { x: axis("top-of-book imbalance decile (D1 = most ask-heavy)"), y: axis("bps"),
    y2: { position: "right", grid: { display: false }, min: 0, max: 0.8, ticks: { callback: (v) => pct(v, 0) } } } } });
  EXPORTS["rs-deciles"] = () => dec;

  const th = A.research.threshold_sweep;
  make("rs-thresh-chart", { type: "bar", data: { labels: th.map((t) => "±" + t.threshold), datasets: [
    { label: "share of snapshots signalled", data: th.map((t) => t.signal_share), backgroundColor: "rgba(99,102,241,.55)", borderRadius: 4, yAxisID: "y" },
    { type: "line", label: "edge per signal (bps, 10 s)", data: th.map((t) => t.edge_bps), borderColor: C.buy, pointRadius: 4, borderWidth: 2.2, yAxisID: "y2", tension: 0.3 },
  ] }, options: { maintainAspectRatio: false, scales: { x: axis("imbalance threshold (current: ±0.3)"), y: axis("coverage", { min: 0, max: 1, ticks: { callback: (v) => pct(v, 0) } }),
    y2: { position: "right", grid: { display: false }, title: { display: true, text: "bps" } } } } });
  EXPORTS["rs-thresh"] = () => th;

  table($("rs-table"), [
    { key: "horizon", label: "Horizon" },
    { key: "signal", label: "Signal", f: sigTag },
    { key: "count", label: "Signals", num: true, f: (v) => fmt(v, 0) },
    { key: "mean_bps", label: "Mean fwd (bps)", num: true, f: (v) => fmt(v, 3) },
    { key: "median_bps", label: "Median fwd (bps)", num: true, f: (v) => fmt(v, 3) },
    { key: "hit_rate", label: "Hit rate (all)", num: true, f: (v) => pct(v) },
    { key: "hit_rate_when_moved", label: "Hit rate (moved)", num: true, f: (v) => pct(v) },
  ], rs);
  EXPORTS["rs-table"] = () => rs;
}

// ================================================================== MODELS
function renderModels() {
  const M = A.models, cfg = A.config, L = A.labels, bt = A.backtest;
  const best = M.leaderboard.find((m) => m.model === M.selected);
  const base = M.leaderboard.find((m) => m.model.startsWith("Majority"));
  const dirBase = (L.test_class_share.Buy + L.test_class_share.Sell) / 2;
  $("md-intro").innerHTML = `Target: does the mid price rise or fall by more than <b>${cfg.label_threshold_bps} bps</b> in the next <b>${cfg.horizon_s} s</b>?
    Models are trained on <b>Jan 9–${cfg.train_end.slice(8)}</b>, tuned on <b>Jan ${+cfg.train_end.slice(8) + 1}–${cfg.val_end.slice(8)}</b>, and scored once on
    <b>Jan 19–20</b> (${short(L.split_sizes.test)} snapshots they never saw), with a ${cfg.horizon_ticks}-tick purge gap at each boundary.
    The production model is chosen on validation, not test.`;
  $("md-kpis").innerHTML = [
    kpi("Selected model", M.selected, `chosen by ${M.selected_by}`, "acc"),
    kpi("Macro F1 (test)", fmt(best.macro_f1, 3), `always-Hold baseline: ${fmt(base.macro_f1, 3)}`, "up"),
    kpi("Balanced accuracy", fmt(best.balanced_accuracy, 3), "chance level: 0.333"),
    kpi("Directional precision", pct(best.directional_precision), `${(best.directional_precision / dirBase).toFixed(1)}× the ${pct(dirBase)} base rate of a >${cfg.label_threshold_bps} bps move`),
    kpi("Log loss", fmt(best.log_loss, 3), "lower is better (uniform: 1.099)"),
  ].join("");

  const maxF1 = Math.max(...M.leaderboard.map((m) => m.macro_f1));
  table($("md-board"), [
    { key: "model", label: "Model", f: (v) => `<span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:${MODEL_COLORS[v] || C.hold};margin-right:8px"></span>${v}${v === M.selected ? ' <span class="tag buy">selected</span>' : ""}` },
    { key: "macro_f1", label: "Macro F1", num: true, f: (v) => `<span class="bar-cell"><i style="width:${(v / maxF1) * 70}px"></i>${fmt(v, 3)}</span>` },
    { key: "balanced_accuracy", label: "Bal. acc", num: true, f: (v) => fmt(v, 3) },
    { key: "accuracy", label: "Accuracy", num: true, f: (v) => fmt(v, 3) },
    { key: "directional_precision", label: "Dir. precision", num: true, f: (v) => pct(v) },
    { key: "log_loss", label: "Log loss", num: true, f: (v) => fmt(v, 3) },
    { key: "train_seconds", label: "Train (s)", num: true, f: (v) => (v == null ? "–" : fmt(v, 1)) },
  ], M.leaderboard, (r) => (r.model === M.selected ? "best" : ""));
  EXPORTS["md-board"] = () => M.leaderboard;

  const sel = $("md-cm-model");
  sel.innerHTML = Object.keys(M.details).map((n) => `<option ${n === M.selected ? "selected" : ""}>${n}</option>`).join("");
  sel.onchange = () => drawCM(sel.value);
  drawCM(M.selected);
  EXPORTS["md-cm"] = () => { const cm = M.details[sel.value].confusion_matrix; return ["Sell", "Hold", "Buy"].map((t, i) => ({ actual: t, pred_Sell: cm[i][0], pred_Hold: cm[i][1], pred_Buy: cm[i][2] })); };

  let mode = "gain";
  const groupOf = Object.fromEntries(A.importance.gain.map((g) => [g.feature, g.group]));
  const drawImp = () => {
    const src = mode === "gain" ? A.importance.gain.map((g) => ({ f: g.feature, v: g.importance })) : A.importance.permutation.map((g) => ({ f: g.feature, v: g.drop }));
    const top = src.slice(0, 20);
    make("md-imp-chart", { type: "bar", data: { labels: top.map((t) => t.f), datasets: [{ data: top.map((t) => t.v), borderRadius: 4,
      backgroundColor: top.map((t) => GROUP_COLORS[groupOf[t.f]] || C.hold) }] },
      options: { indexAxis: "y", maintainAspectRatio: false, plugins: { legend: { display: false },
        tooltip: { callbacks: { label: (c) => `${groupOf[c.label]} · ${mode === "gain" ? pct(c.raw) + " of total gain" : "balanced-accuracy drop " + fmt(c.raw, 4)}` } },
        subtitle: { display: true, text: `${A.importance.model} · ` + Object.entries(GROUP_COLORS).filter(([g]) => Object.values(groupOf).includes(g)).map(([g]) => "■ " + g).join("   "), color: C.text, padding: { bottom: 8 } } },
        scales: { x: axis(mode === "gain" ? "share of total gain" : "drop in balanced accuracy when shuffled"), y: { grid: { display: false }, ticks: { font: { family: "JetBrains Mono", size: 11 } } } } } });
  };
  document.querySelectorAll("#md-imp-mode button").forEach((b) => (b.onclick = () => {
    document.querySelectorAll("#md-imp-mode button").forEach((x) => x.classList.toggle("on", x === b)); mode = b.dataset.mode; drawImp(); }));
  drawImp();
  EXPORTS["md-imp"] = () => A.importance.gain.map((g) => ({ ...g, permutation_drop: (A.importance.permutation.find((p) => p.feature === g.feature) || {}).drop }));

  const LD = L.distribution;
  make("md-label-chart", { type: "bar", data: { labels: LD.map((d) => d.threshold_bps + " bps"), datasets: [
    { label: "Sell", data: LD.map((d) => d.Sell), backgroundColor: "rgba(239,68,68,.8)" },
    { label: "Hold", data: LD.map((d) => d.Hold), backgroundColor: "rgba(100,116,139,.8)" },
    { label: "Buy", data: LD.map((d) => d.Buy), backgroundColor: "rgba(34,197,94,.8)" },
  ] }, options: { maintainAspectRatio: false, scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, max: 1, ticks: { callback: (v) => pct(v, 0) } } },
    plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${pct(c.raw)}` } } } } });
  EXPORTS["md-labels"] = () => LD;

  const cal = M.calibration;
  make("md-cal-chart", { type: "line", data: { labels: cal.map((c) => pct(c.confidence, 0)), datasets: [
    { label: "observed accuracy", data: cal.map((c) => c.accuracy), borderColor: C.cyan, backgroundColor: C.cyan, pointRadius: 4, borderWidth: 2.2, tension: 0.25 },
    { label: "perfect calibration", data: cal.map((c) => c.confidence), borderColor: C.hold, borderDash: [5, 5], pointRadius: 0, borderWidth: 1.2 },
  ] }, options: { maintainAspectRatio: false, scales: { x: axis("predicted confidence"), y: axis(null, { min: 0.3, max: 1, ticks: { callback: (v) => pct(v, 0) } }) } } });
  EXPORTS["md-cal"] = () => cal;

  // backtest equity curves on a shared time axis
  const t0 = Date.parse("2023-" + bt[M.selected].equity[0][0].replace(" ", "T") + ":00Z");
  const toH = (s) => (Date.parse("2023-" + s.replace(" ", "T") + ":00Z") - t0) / 3.6e6;
  const btNames = Object.keys(bt);
  make("md-bt-chart", { type: "line", data: { datasets: btNames.map((n) => ({
    label: `${n} (${bt[n].trades} trades)`, data: bt[n].equity.map(([t, v]) => ({ x: toH(t), y: v })),
    borderColor: MODEL_COLORS[n], borderWidth: n === M.selected ? 2.6 : 1.6, pointRadius: 0, tension: 0.15 })) },
    options: { maintainAspectRatio: false, parsing: false, interaction: { intersect: false, mode: "nearest" },
      scales: { x: { type: "linear", grid: { color: C.grid }, title: { display: true, text: "hours into test period (Jan 19 → Jan 20)" } }, y: axis("cumulative net bps (zero fees)") } } });
  EXPORTS["md-bt"] = () => btNames.flatMap((n) => bt[n].equity.map(([t, v]) => ({ model: n, time: t, cum_net_bps: v })));

  const feeModels = btNames.filter((n) => bt[n].fee_sensitivity);
  const fees = bt[feeModels[0]].fee_sensitivity.map((f) => f.fee_bps);
  make("md-fee-chart", { type: "bar", data: { labels: fees.map((f) => f + " bps"), datasets: feeModels.map((n) => ({
    label: n, data: bt[n].fee_sensitivity.map((f) => f.avg_net_bps), backgroundColor: MODEL_COLORS[n], borderRadius: 3 })) },
    options: { maintainAspectRatio: false, scales: { x: axis("exchange fee per side"), y: axis("avg net bps / trade") } } });
  EXPORTS["md-fee"] = () => feeModels.flatMap((n) => bt[n].fee_sensitivity.map((f) => ({ model: n, ...f })));

  const rows = btNames.map((n) => ({ model: n, ...bt[n] }));
  table($("md-bt-table"), [
    { key: "model", label: "Strategy" },
    { key: "tau", label: "Entry τ", num: true, f: (v) => fmt(v, 1) },
    { key: "trades", label: "Trades", num: true, f: (v) => fmt(v, 0) },
    { key: "hit_rate", label: "Hit rate", num: true, f: (v) => pct(v) },
    { key: "avg_gross_bps", label: "Avg gross", num: true, f: (v) => bps(v, 3) },
    { key: "avg_cost_bps", label: "Avg spread cost", num: true, f: (v) => bps(-v, 3) },
    { key: "avg_net_bps", label: "Avg net", num: true, f: (v) => `<b style="color:${v > 0 ? C.buy : C.sell}">${bps(v, 3)}</b>` },
    { key: "t_stat", label: "t-stat", num: true, f: (v) => fmt(v, 1) },
    { key: "breakeven_fee_bps_per_side", label: "Break-even fee", num: true, f: (v) => fmt(v, 2) + " bps" },
  ], rows, (r) => (r.model === M.selected ? "best" : ""));
  EXPORTS["md-bt-table"] = () => rows.map(({ equity, fee_sensitivity, ...x }) => x);
}

function drawCM(name) {
  const d = A.models.details[name], cm = d.confusion_matrix, N = ["Sell", "Hold", "Buy"];
  let html = `<div class="h"></div>` + N.map((n) => `<div class="h">pred ${n}</div>`).join("");
  cm.forEach((row, i) => {
    const tot = row.reduce((a, b) => a + b, 0) || 1;
    html += `<div class="h">actual ${N[i]}</div>` + row.map((v, j) => {
      const s = v / tot, col = i === j ? `rgba(99,102,241,${0.15 + s * 0.85})` : `rgba(239,68,68,${0.06 + s * 0.6})`;
      return `<div class="cell" style="background:${col}"><b>${pct(s, 0)}</b><small>${short(v)}</small></div>`;
    }).join("");
  });
  $("md-cm").innerHTML = html;
  $("md-perclass").innerHTML = N.map((n) => { const p = d.per_class[n];
    return `<div><b>${n}</b>precision ${pct(p.precision, 0)} · recall ${pct(p.recall, 0)}<br>F1 ${fmt(p.f1, 3)} · n=${short(p.support)}</div>`; }).join("");
}

// ================================================================== METHOD
function renderMethod() {
  const P = A.profile, cfg = A.config;
  const cards = [
    ["1 · Data", `<p><b>${short(P.rows)}</b> snapshots of a public <b>BTCUSDT</b> limit order book with ${P.levels} price levels per side, sampled every
      ~${P.median_interval_ms} ms from ${P.start.slice(0, 16)} to ${P.end.slice(0, 16)} UTC. Validated: no missing values, no crossed books,
      levels correctly ordered, a single gap longer than a minute (93 s on Jan 11). The same audit and the core statistics are
      re-computed in SQL (DuckDB, <code>sql/</code>) and must match the Python results exactly.</p>`],
    ["2 · Rule engine (the original dashboard)", `<ul>
      <li><b>Signal:</b> BUY if top-of-book imbalance &gt; +${cfg.imbalance_threshold} and 10-level imbalance &gt; 0; SELL is the mirror; else HOLD.</li>
      <li><b>Market Heat:</b> <code>((OBI₁ + OBI₁₀)/2 + 1) × 50</code>, from 0 (sellers) to 100 (buyers).</li>
      <li><b>Routing:</b> signal × spread → Aggressive Taker, Passive Maker, Liquidity-Seeking Sweep, Split Order (TWAP) or Low-Latency Standby.</li></ul>`],
    ["3 · Features (all causal)", `<p>${cfg.n_features} features computed only from information available at time <i>t</i>: multi-depth and depth-weighted imbalance,
      order flow imbalance (Cont–Kukanov–Stoikov) over 1–30 s, microprice deviation, spread, book width, depth, momentum over 1–60 s,
      realised volatility over 10 s–5 min, activity and time of day.</p>
      <div class="callout">Raw price levels, EMAs and lagged prices are excluded on purpose: they are non-stationary and let a model memorise the price regime.</div>`],
    ["4 · Target & split", `<p>Label = sign of the ${cfg.horizon_s}-second mid-price move if it exceeds ±${cfg.label_threshold_bps} bps, else Hold.
      Chronological split: train ≤ ${cfg.train_end}, validation ≤ ${cfg.val_end}, test = Jan 19–20, with a ${cfg.horizon_ticks}-tick purge gap so no
      training label overlaps the future. Training rows are sampled 1 per second to limit autocorrelation; classes are re-weighted rather than down-sampled.</p>`],
    ["5 · Lesson learned: leakage", `<p>An earlier model built on this dataset during the internship reported <b>82% accuracy</b> for XGBoost using a <i>random</i> 80/20 split,
      with price lags and EMAs among the top features. With neighbouring 250 ms snapshots in both train and test, that number mostly measured memorisation.
      Re-doing it with a time-based split, purge gap and stationary features gives smaller but <b>honest, out-of-sample</b> numbers.</p>`],
    ["6 · Backtest & limitations", `<p>Enter when P(Buy) − P(Sell) exceeds τ (chosen on validation), hold ${cfg.horizon_s} s, never overlap trades, pay the spread both ways.
      Not modelled: queue position, latency, market impact, partial fills. Fees are shown as a sensitivity because they decide profitability.
      The dataset covers 12 days of one instrument, so results are evidence, not proof.</p>`],
  ];
  $("method-cards").innerHTML = cards.map(([h, b]) => `<div class="card"><h3>${h}</h3>${b}</div>`).join("");
}

boot();
