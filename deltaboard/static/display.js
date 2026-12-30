// Display in the style of the device's own screen.
// Three SVGs (input, centre, output), so that it can wrap on a phone.
const EcoDisplay = (() => {
  const MAX_WATT = 4000; // scale of the power arcs
  const SOC_SEGMENTS = 20; // per side
  const WATT_DOTS = 24;
  //          a  b  c  d  e  f  g
  const SEG = {
    0: "abcdef", 1: "bc", 2: "abged", 3: "abgcd", 4: "fgbc",
    5: "afgcd", 6: "afgedc", 7: "abc", 8: "abcdefg", 9: "abcdfg", "-": "g", " ": "",
  };

  // One digit on a 10 x 18 grid, segments are hexagons
  const H = (x, y) => `M${x + 1} ${y}l1-1h4l1 1l-1 1h-4z`;
  const V = (x, y) => `M${x} ${y + 1}l1 1v4.5l-1 1l-1-1v-4.5z`;
  const PATHS = {
    a: H(1, 1), g: H(1, 9), d: H(1, 17),
    f: V(1, 0.7), b: V(9, 0.7), e: V(1, 8.7), c: V(9, 8.7),
  };

  function digits(text, x, y, height, anchor = "start") {
    const s = height / 18;
    const chars = [];
    for (const c of text) {
      if (c === "." && chars.length) chars[chars.length - 1].dot = true;
      else chars.push({ c });
    }
    const step = 12.5;
    const DOT = 3; // extra space after a digit with a dot
    const width = (chars.length * step - 2.5 + DOT * chars.filter((ch) => ch.dot).length) * s;
    let pos = 0;
    const x0 = anchor === "middle" ? x - width / 2 : anchor === "end" ? x - width : x;
    const body = chars.map(({ c, dot }) => {
      const on = SEG[c] ?? "";
      const segs = Object.entries(PATHS)
        .map(([k, d]) => `<path d="${d}" class="${on.includes(k) ? "on" : "ghost"}"/>`)
        .join("");
      const at = pos;
      pos += step + (dot ? DOT : 0);
      return `<g transform="translate(${at} 0)">${segs}${dot ? '<circle cx="12.4" cy="17" r="1.1" class="on"/>' : ""}</g>`;
    }).join("");
    return `<g transform="translate(${x0.toFixed(1)} ${y}) scale(${s.toFixed(3)}) skewX(-4)">${body}</g>`;
  }

  const text = (str, x, y, size, cls = "lbl", anchor = "middle") =>
    `<text x="${x}" y="${y}" font-size="${size}" class="${cls}" text-anchor="${anchor}">${str}</text>`;

  const polar = (r, deg) => {
    const a = (deg * Math.PI) / 180;
    return [200 + r * Math.sin(a), 200 - r * Math.cos(a)];
  };

  // Arc segment between two radii; 0 degrees = top, clockwise
  function wedge(r1, r2, from, to, cls, extra = "") {
    const p = [polar(r2, from), polar(r2, to), polar(r1, to), polar(r1, from)].map((q) => q.map((n) => n.toFixed(1)).join(" "));
    const sweep = to > from ? 1 : 0;
    return `<path class="${cls}" ${extra} d="M${p[0]}A${r2} ${r2} 0 0 ${sweep} ${p[1]}L${p[2]}A${r1} ${r1} 0 0 ${1 - sweep} ${p[3]}Z"/>`;
  }

  // Position on the battery arc (0 % bottom, 100 % top) -> angle, right side
  const SPAN_FROM = 145;
  const SPAN_TO = 35;
  const socAngle = (pct) => SPAN_FROM + ((SPAN_TO - SPAN_FROM) * pct) / 100;

  function socArcs(soc, charging) {
    const lit = soc == null ? 0 : Math.round((soc / 100) * SOC_SEGMENTS);
    const step = (SPAN_FROM - SPAN_TO) / SOC_SEGMENTS;
    let out = "";
    for (let i = 0; i < SOC_SEGMENTS; i++) {
      const hi = SPAN_FROM - i * step - 0.7;
      const lo = hi - step + 1.4;
      const cls = i < lit ? "on" : "ghost";
      // charging: a light runs through all segments from bottom to top
      out += wedge(140, 160, lo, hi, cls) + wedge(140, 160, -lo, -hi, cls);
      if (charging) {
        const delay = `style="animation-delay:calc(${(i * 0.09).toFixed(2)}s - var(--phase, 0s))"`;
        out += wedge(140, 160, lo, hi, "run", delay) + wedge(140, 160, -lo, -hi, "run", delay);
      }
    }
    return out;
  }

  function wattArc(watt, side) {
    const lit = watt > 0 ? Math.max(1, Math.round((Math.min(watt, MAX_WATT) / MAX_WATT) * WATT_DOTS)) : 0;
    let out = "";
    for (let i = 0; i < WATT_DOTS; i++) {
      const deg = side * (SPAN_FROM - ((SPAN_FROM - SPAN_TO) * i) / (WATT_DOTS - 1));
      if (i < lit) out += wedge(172, 184, deg - 1.3, deg + 1.3, "watt");
      else {
        const [x, y] = polar(178, deg);
        out += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="1.8" class="dot"/>`;
      }
    }
    return out;
  }

  function limitMark(pct, cls) {
    if (pct == null) return "";
    return [1, -1].map((side) => {
      const deg = side * socAngle(pct);
      const pts = [polar(136, deg), polar(126, deg - 3.5), polar(126, deg + 3.5)];
      return `<polygon class="${cls}" points="${pts.map((p) => p.map((n) => n.toFixed(1)).join(",")).join(" ")}"/>`;
    }).join("");
  }

  const watt4 = (w) => (w == null ? "----" : String(Math.min(9999, Math.round(w))).padStart(4, "0"));

  // Input L is solar or car, the device detects the type (1 = car, 3 = DC charger)
  const isCar = (v) => v.pv_l_type === 1 || v.pv_l_type === 3;

  // "on" = delivers, "ready" = panels detected but still 0 W, "off" = nothing detected
  function solarState(v, side) {
    if ((v[`${side}_w`] || 0) > 0) return "on";
    return v[`${side}_flag`] || [1, 2, 3].includes(v[`${side}_type`]) ? "ready" : "off";
  }

  const SUN = [0, 45, 90, 135, 180, 225, 270, 315]
    .map((a) => `<path d="M12 1v4" transform="rotate(${a} 12 12)"/>`).join("");
  const sunIcon = (state) =>
    `<svg class="eco-sun ${state}" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/>${SUN}</svg>`;

  const BT_ICON = `<svg class="eco-bt" viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 7l11 10-5.5 5V2l5.5 5-11 10"/></svg>`;

  // .eco-txt and .eco-desk are hidden on phones (style.css)
  function solarChip(v) {
    const states = [solarState(v, "pv_h"), isCar(v) ? "off" : solarState(v, "pv_l")];
    const s = states.includes("on") ? "on" : states.includes("ready") ? "ready" : "off";
    const label = { on: t("chip.solar_on"), ready: t("chip.solar_ready"), off: t("chip.solar_off") }[s];
    return `<span class="eco-chip${s === "off" ? "" : " on"}">${sunIcon(s)}<span class="eco-txt">${label}</span></span>`;
  }

  // 24 -> "24 Min", 324 -> "5H 24M", 1584 -> "1D 2H 24M"
  function timeParts(min) {
    if (min == null || min <= 0) return [["--", ""]];
    const m = Math.round(min);
    if (m < 60) return [[m, "Min"]];
    const parts = [[Math.floor((m % 1440) / 60), "H"], [m % 60, "M"]];
    return m < 1440 ? parts : [[Math.floor(m / 1440), t("unit.day")], ...parts];
  }

  // Time centred on x, every number followed by a small unit
  function timeRow(min, x, y, height) {
    const s = height / 18;
    const parts = timeParts(min).map(([n, unit]) => {
      const num = String(n);
      const width = (num.length * 12.5 - 2.5) * s;
      return { num, unit, width, full: width + (unit ? 5 + unit.length * 10 : 0) };
    });
    const gap = 9;
    let pos = x - (parts.reduce((a, p) => a + p.full, 0) + gap * (parts.length - 1)) / 2;
    return parts.map((p) => {
      const at = pos;
      pos += p.full + gap;
      return digits(p.num, at, y, height) + text(p.unit, at + p.width + 5, y + height, 15, "lbl", "start");
    }).join("");
  }

  const isCharging = (v) => (v.in_w || 0) > (v.out_w || 0) && (v.in_w || 0) > 10;

  function center(v) {
    const soc = v.soc == null ? null : Math.round(v.soc);
    const charging = isCharging(v);
    const min = charging ? v.chg_min : v.dsg_min;
    return `<svg viewBox="0 0 400 400" role="img" aria-label="${t("aria.battery", { soc: soc ?? "?" })}">
      ${wattArc(v.in_w, -1)}${wattArc(v.out_w, 1)}${socArcs(v.soc, charging)}
      ${limitMark(v.limit_max, "lim-max")}${limitMark(v.limit_min, "lim-min")}
      ${text(charging ? t("full_in") : t("time_left"), 200, 96, 15)}
      ${timeRow(min, 200, 110, 30)}
      ${digits(soc == null ? "--" : String(soc), 190, 172, 84, "middle")}${text("%", soc === 100 ? 292 : 262, 254, 30, "lbl bright", "start")}
      ${text(charging ? t("charging") : (v.out_w || 0) > 0 ? t("discharging") : v.out_w == null ? "" : t("ready"), 200, 296, 16, charging ? "lbl green" : "lbl")}
    </svg>`;
  }

  // The device sends no amps over Bluetooth: calculated, only where the voltage is known.
  // AC at 60 Hz can be 120 or 240 V, so amps are only shown for 50 Hz (230 V).
  const VOLT_12 = 12.6;
  const acVolt = (v) => (v.ac_hz === 50 ? 230 : null);
  const amps = (w, volt) => (w == null || !volt ? "" : `${num(w / volt, 1)} A`);

  function side(title, watt, rows) {
    const list = rows.map(({ name, w, on, volt }, i) => {
      const y = 158 + i * 38;
      const active = on || (w || 0) > 0;
      return `<circle cx="22" cy="${y - 5}" r="5" class="${active ? "on" : "ghost"}"/>` +
        text(name, 38, y, 17, active ? "lbl bright" : "lbl", "start") +
        text(w == null ? "–" : `${Math.round(w)} W`, 192, y, 17, active ? "lbl bright num" : "lbl num", "end") +
        text(amps(w, volt), 250, y, 17, "lbl num", "end");
    }).join("");
    return `<svg viewBox="0 0 260 310" role="img" aria-label="${title} ${watt == null ? "?" : Math.round(watt)} W">
      ${text(title, 14, 30, 19, "lbl bright", "start")}
      ${digits(watt4(watt), 14, 46, 62)}${text("W", 200, 107, 24, "lbl bright", "start")}
      ${list}
    </svg>`;
  }

  const sum = (...n) => (n.every((x) => x == null) ? null : n.reduce((a, b) => a + (b || 0), 0));

  function status(v, stale, stamp) {
    const chip = (label, on, cls = "") => `<span class="eco-chip${on ? " on" : ""} ${cls}">${label}</span>`;
    const whole = (x) => (x == null ? "–" : Math.round(x));
    return [
      chip(stale ? t("chip.offline") : `${BT_ICON}<span class="eco-txt">Bluetooth</span>`, !stale, stale ? "bad" : ""),
      v.soc == null ? "" : solarChip(v),
      chip(t("chip.limits", { min: whole(v.limit_min), max: whole(v.limit_max) }), false, "eco-desk"),
      chip(`${whole(v.temp)} °C`, false),
      v.ac_hz ? chip(`${whole(v.ac_hz)} Hz`, false, "eco-desk") : "",
      v.fan == null ? "" : chip(v.fan ? t("chip.fan_on") : t("chip.fan_off"), !!v.fan, "eco-desk"),
      v.error ? chip(t("chip.error", { code: whole(v.error) }), true, "bad") : "",
      `<span class="eco-stamp">${stamp}</span>`,
    ].join("");
  }

  function render(el, v, { stale, stamp }) {
    const volt = acVolt(v);
    const html = `<div class="eco-status">${status(v, stale, stamp)}</div>
      <div class="eco-main">
        <div class="eco-in">${side(t("input"), v.in_w, [
          { name: t("in.grid"), w: v.ac_in_w, on: v.ac_plugged, volt },
          { name: "Power IN", w: v.p58_in_w, volt },
          { name: isCar(v) ? t("in.car") : "Solar L", w: v.pv_l_w, on: solarState(v, "pv_l") !== "off" },
          { name: "Solar H", w: v.pv_h_w, on: solarState(v, "pv_h") !== "off" },
        ])}</div>
        <div class="eco-center">${center(v)}</div>
        <div class="eco-out">${side(t("output"), v.out_w, [
          { name: t("out.sockets"), w: sum(v.ac_lv_w, v.ac_hv_w), on: v.ac_lv_on || v.ac_hv_on, volt },
          { name: "Power OUT", w: v.p58_out_w, volt },
          { name: "12 V", w: v.dc12_w, on: v.dc12_on, volt: VOLT_12 },
          { name: "USB", w: sum(v.usbc1_w, v.usbc2_w, v.usba1_w, v.usba2_w) },
        ])}</div>
      </div>`;
    el.classList.toggle("stale", stale);
    if (el._html === html) return; // otherwise the charging animation restarts on every update
    el._html = html;
    // keep the beat of the charging animation (2.4 s) across redraws
    el.style.setProperty("--phase", `${((performance.now() / 1000) % 2.4).toFixed(2)}s`);
    el.innerHTML = html;
  }

  const acAmps = (w, v) => amps(w, acVolt(v));

  return { render, isCharging, isCar, solarState, acAmps };
})();
