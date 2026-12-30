const LIVE_MS = 3000;
const HISTORY_MS = 60000;
const AC_WAIT_MS = 45000; // connect, send, read back
const GRID_COLOR = "#1d2733";
const TEXT_COLOR = "#8b98a8";

const el = (id) => document.getElementById(id);
const last = { state: null, history: [] };

async function api(path, body) {
  const res = await fetch(path, body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (res.status === 401) location.replace("login"); // signed out or password changed
  if (!res.ok) throw new Error(`${path} -> ${res.status}`);
  return res.json();
}

const clock = (sec) => new Date(sec * 1000).toLocaleTimeString(I18n.lang, { hour: "2-digit", minute: "2-digit", hour12: false });
const weekday = (sec) => new Date(sec * 1000).toLocaleDateString(I18n.lang, { weekday: "short", day: "2-digit", month: "2-digit" });
const kwh = (wh) => num((wh || 0) / 1000, 2);

// ---- cards ----

function renderCards(v, day, stale, now) {
  const charging = EcoDisplay.isCharging(v);
  const min = charging ? v.chg_min : v.dsg_min;
  const known = !stale && min > 0;
  el("rt-label").textContent = charging ? t("card.full_in") : t("card.lasts");
  el("rt").textContent = !known ? "–"
    : min >= 1440 ? `${Math.floor(min / 1440)}${t("unit.day")} ${Math.floor((min % 1440) / 60)}h ${Math.floor(min % 60)}m`
    : min >= 60 ? `${Math.floor(min / 60)} h ${Math.floor(min % 60)} min` : `${Math.floor(min)} min`;
  const end = now + min * 60;
  el("rt-sub").textContent = known
    ? t("card.until", { time: `${weekday(end)} ${clock(end)}`, watts: Math.round((charging ? v.in_w : v.out_w) || 0) })
    : t("card.no_current");
  // while not charging: what the battery gives beyond what arrives at the outputs
  const own = known && !charging && !v.in_w && v.bms_w < 0 ? Math.round(-v.bms_w - v.out_w) : 0;
  el("rt-own").textContent = own > 0 ? t("card.own", { watts: own }) : "";

  for (const [id, key] of [["grid-kwh", "grid"], ["pv-kwh", "pv"], ["out-kwh", "out"]]) {
    el(id).textContent = day ? `${kwh(day[key])} kWh` : "–";
  }
  const peak = Math.max(day?.pv_h_seen?.peak || 0, day?.pv_l_seen?.peak || 0);
  const pv = (v.pv_h_w || 0) + (EcoDisplay.isCar(v) ? 0 : v.pv_l_w || 0);
  el("pv-sub").textContent = stale ? t("card.no_current") : t("card.peak", { now: Math.round(pv), peak });
}

// ---- tables ----

function solarNote(v, day, side) {
  const seen = day?.[`${side}_seen`];
  const state = { on: t("src.on"), ready: t("src.ready"), off: t("src.off") }[EcoDisplay.solarState(v, side)];
  return seen
    ? t("src.seen", { state, first: clock(seen.first), last: clock(seen.last), peak: seen.peak })
    : t("src.not_seen", { state });
}

function renderSources(v, day, stale) {
  const car = EcoDisplay.isCar(v);
  const rows = [
    [t("src.grid"), (v.ac_in_w || 0) + (v.p58_in_w || 0), day?.grid],
    ["Solar H", v.pv_h_w, day?.pv_h, solarNote(v, day, "pv_h")],
    ["Solar L", car ? 0 : v.pv_l_w, day?.pv_l, car ? t("src.car_connected") : solarNote(v, day, "pv_l")],
    [t("src.car"), car ? v.pv_l_w : 0, day?.car],
  ];
  const total = rows.reduce((sum, r) => sum + (r[2] || 0), 0);
  el("sources").innerHTML = rows.map(([name, watt, wh, note]) => {
    const share = total ? Math.round(((wh || 0) / total) * 100) : 0;
    return `<tr><td>${name}${note && !stale ? `<div class="card-sub">${note}</div>` : ""}<div class="eco-bar"><i style="width:${share}%"></i></div></td>` +
      `<td class="n">${stale ? "–" : `${Math.round(watt || 0)} W`}</td><td class="n gold">${kwh(wh)}</td></tr>`;
  }).join("");
}

// every row: name, fine (null = unknown), text
function renderGuard(v, stale) {
  const never = (x) => (x == null ? null : x === 0);
  const neverText = (x) => (x === 0 ? t("guard.never") : t("guard.active"));
  const errors = ["error", "err_bms", "err_pd", "err_mppt", "err_llc", "err_inv"].filter((k) => v[k]);
  const load = v.out_w == null ? null : Math.round((v.out_w / 4000) * 100);
  const rows = [
    [t("guard.ac"), never(v.ac_standby), neverText(v.ac_standby)],
    [t("guard.dc"), never(v.dc_standby), neverText(v.dc_standby)],
    [t("guard.dev"), never(v.dev_standby), neverText(v.dev_standby)],
    [t("guard.memory"), v.out_memory ?? null, v.out_memory ? t("guard.yes") : t("guard.no")],
    [t("guard.errors"), v.error == null ? null : !errors.length, errors.map((k) => `${k} ${v[k]}`).join(", ") || t("guard.none")],
    [t("guard.load"), load == null ? null : load < 80, t("guard.load_of", { pct: load })],
    [t("guard.temp"), v.temp == null || v.temp_min == null ? null : v.temp_min >= 0 && v.temp <= 45, t("guard.temp_range", { min: v.temp_min, max: v.temp })],
    [t("guard.fan"), v.fan_err == null ? null : !v.fan_err, v.fan_err ? t("guard.fan_fault") : v.fan ? t("guard.fan_on") : t("guard.fan_ok")],
  ];
  el("guard").innerHTML = rows.map(([name, ok, text]) => {
    const unknown = stale || ok == null;
    return `<tr><td><span class="eco-dot ${unknown ? "" : ok ? "ok" : "bad"}"></span>${name}</td><td>${unknown ? t("no_data") : text}</td></tr>`;
  }).join("");
}

// ---- AC charging power: sent on release, accepted only once the device reports it back ----

const ac = { dragging: false, wanted: null, until: 0, note: null };

function showAc(watts, v) {
  el("ac-chg-now").innerHTML = watts == null ? "–" : `${watts} W <span>${EcoDisplay.acAmps(watts, v)}</span>`;
}

function acScale(watts, v) {
  const amps = EcoDisplay.acAmps(watts, v);
  return amps ? `${watts} W · ${amps}` : `${watts} W`;
}

function renderAc(v, stale) {
  const slider = el("ac-chg");
  const known = !stale && v.ac_chg_w != null && v.ac_chg_max != null;
  if (ac.wanted != null) {
    if (known && Math.round(v.ac_chg_w) === ac.wanted) finishAc("ac.accepted");
    else if (Date.now() > ac.until) finishAc("ac.not_accepted");
  }
  const waiting = ac.wanted != null;
  if (!ac.dragging) {
    slider.disabled = !known || waiting;
    if (known) {
      slider.max = Math.floor(v.ac_chg_max / 100) * 100;
      el("ac-chg-min").textContent = acScale(slider.min, v);
      el("ac-chg-max").textContent = acScale(slider.max, v);
    }
    if (waiting || known) slider.value = waiting ? ac.wanted : v.ac_chg_w;
    showAc(waiting ? ac.wanted : known ? Math.round(v.ac_chg_w) : null, v);
  }
  el("ac-chg-note").textContent = waiting ? t("ac.sending")
    : ac.note ? t(...ac.note)
    : !known ? t("ac.offline")
    : t("ac.now", { watts: Math.round(v.ac_in_w || 0) });
}

function finishAc(key) {
  ac.note = [key, { watts: ac.wanted }];
  ac.wanted = null;
}

function initAc() {
  const slider = el("ac-chg");
  slider.addEventListener("input", () => {
    ac.dragging = true;
    showAc(slider.value, last.state?.latest?.values || {});
  });
  // dragged back to the old value: no "change" event follows
  for (const type of ["pointerup", "pointercancel", "blur"]) slider.addEventListener(type, () => (ac.dragging = false));
  slider.addEventListener("change", async () => {
    const watts = Number(slider.value);
    Object.assign(ac, { dragging: false, wanted: watts, until: Date.now() + AC_WAIT_MS, note: null });
    render();
    try {
      await api("api/ac-charging", { watts });
    } catch {
      finishAc("ac.not_sent");
      render();
    }
  });
}

// ---- charts ----

// Android drops the graphics memory in the background. Afterwards the scaling to the display
// resolution is missing and Chart.js draws tiny charts. Checked before every draw.
Chart.register({
  id: "keepScale",
  afterInit(chart) {
    chart.canvas?.addEventListener("contextrestored", () => chart.ctx && chart.render());
  },
  beforeDraw(chart) {
    const r = chart.currentDevicePixelRatio;
    if (r && chart.ctx.getTransform().a !== r) chart.ctx.setTransform(r, 0, 0, r, 0, 0);
  },
});

const charts = {};
const phone = () => window.innerWidth < 600;

const line = (label, data, color, more = {}) =>
  ({ label, data, borderColor: color, backgroundColor: color + "22", borderWidth: 2, fill: true, tension: 0.2, pointRadius: 0, ...more });

function options(step, labels) {
  const font = { size: phone() ? 11 : 13 };
  const axis = { grid: { color: GRID_COLOR }, ticks: { color: TEXT_COLOR, font } };
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: "index", intersect: false },
    scales: {
      // label only full hours
      x: { ...axis, ticks: { ...axis.ticks, autoSkip: false, maxRotation: 0, callback: (_, i) => (i % step ? null : labels[i]) } },
      y: { ...axis, beginAtZero: true, suggestedMax: 100, ticks: { ...axis.ticks, maxTicksLimit: 6, callback: (w) => (w >= 1000 ? `${num(w / 1000, 1)} kW` : `${w} W`) } },
    },
    plugins: { legend: { labels: { color: "#e6edf3", boxWidth: 12, font } } },
  };
}

function draw(id, labels, datasets, opts) {
  charts[id]?.destroy();
  charts[id] = new Chart(el(id), { type: "line", data: { labels, datasets }, options: opts });
}

function renderCharts(history, now) {
  if (!history.length) return;
  // start at a full hour, so that the labelled points are full hours
  const from = history.findIndex((p) => new Date(p.t * 1000).getMinutes() === 0);
  const points = history.slice(Math.max(0, from));
  const labels = points.map((p) => clock(p.t));
  const series = (key) => points.map((p) => p[key] ?? null);
  const opts = options((phone() ? 9 : 4) * 12, labels);
  opts.scales.soc = {
    position: "right", min: 0, max: 100, grid: { drawOnChartArea: false },
    ticks: { ...opts.scales.y.ticks, stepSize: 25, callback: (v) => `${v} %` },
  };
  draw("chart", labels, [
    line(t("chart.in"), series("in"), "#3fb950"),
    line(t("chart.out"), series("out"), "#4a82ff"),
    line(t("chart.soc"), series("soc"), "#b4c2ff", { fill: false, yAxisID: "soc" }),
  ], opts);

  // solar power of today from 5 to 22 h, enough for long summer days
  const start = new Date(now * 1000).setHours(5, 0, 0, 0) / 1000;
  const slots = Array.from({ length: 17 * 12 + 1 }, (_, i) => start + i * 300);
  const byTime = new Map(history.map((p) => [p.t, p.pv]));
  const hours = slots.map(clock);
  const pvOpts = options((phone() ? 4 : 2) * 12, hours);
  pvOpts.plugins.legend.display = false;
  draw("pv-chart", hours, [line(t("chart.pv"), slots.map((s) => byTime.get(s) ?? null), "#f0c869")], pvOpts);
}

// ---- update ----

function render() {
  const { state } = last;
  if (!state) return;
  const latest = state.latest || {};
  const v = latest.values || {};
  const stale = !latest.ts || state.now - latest.ts > state.stale_seconds;
  const time = latest.ts && (state.now - latest.ts > 86400 ? `${weekday(latest.ts)} ` : "") + clock(latest.ts);
  EcoDisplay.render(el("display"), v, { stale, stamp: time ? t("updated", { time }) : t("no_data_yet") });
  const today = new Date(state.now * 1000).toLocaleDateString("sv-SE");
  const day = latest.day?.date === today ? latest.day : null;
  renderCards(v, day, stale, state.now);
  renderSources(v, day, stale);
  renderGuard(v, stale);
  el("ac-panel").hidden = !state.ac_control;
  renderAc(v, stale);
  el("demo").hidden = !state.demo;
  el("logout").hidden = !state.login;
}

let busy = false;

async function refresh(withHistory) {
  if (busy || document.hidden) return; // a hidden page releases the Bluetooth connection
  busy = true;
  try {
    last.state = await api(withHistory ? "api/state" : "api/live");
    if (withHistory) last.history = last.state.history;
    el("offline").hidden = true;
  } catch (err) {
    console.error(err);
    el("offline").hidden = false;
    return;
  } finally {
    busy = false;
  }
  render();
  if (withHistory) renderCharts(last.history, last.state.now);
}

async function setLanguage(lang) {
  await loadLanguage(lang);
  render();
  if (last.state) renderCharts(last.history, last.state.now);
}

async function start() {
  await loadLanguage(preferredLanguage());
  initAc();
  el("lang").addEventListener("click", () => {
    const lang = I18n.lang === "de" ? "en" : "de";
    localStorage.setItem("lang", lang);
    setLanguage(lang);
  });
  el("logout").addEventListener("click", async () => {
    await api("logout", {});
    location.replace("login");
  });
  await refresh(true);
  let next = Date.now() + HISTORY_MS;
  setInterval(() => {
    const full = Date.now() >= next;
    if (full && !document.hidden) next = Date.now() + HISTORY_MS;
    refresh(full);
  }, LIVE_MS);
  document.addEventListener("visibilitychange", () => refresh(true));
}

start();
