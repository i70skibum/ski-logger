(() => {
"use strict";
// ---- Where the data lives ---------------------------------------------------------------------------
const host = location.hostname, owner = host.endsWith(".github.io") ? host.split(".")[0] : "i70skibum";
const repo = (host.endsWith(".github.io") && location.pathname.split("/")[1]) || "ski-logger";
const BASE = `https://raw.githubusercontent.com/${owner}/${repo}/main/data/`;
const REPO_URL = `https://github.com/${owner}/${repo}`;
const $ = id => document.getElementById(id);
// The commute page sits beside this one (/commute/); from the v2 preview it is one folder up.
{ const c = $("toCommute"); if (c) c.href = location.pathname.replace(/(v2\/)?(index\.html)?$/, "") + "commute/"; }
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = v => v == null || v === "" || isNaN(+v) ? null : +v;
const r1 = v => Math.round(v * 10) / 10;
const store = { get(k, d) { try { const v = localStorage.getItem("v2-" + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem("v2-" + k, JSON.stringify(v)); } catch (e) {} } };

// ---- Settings ---------------------------------------------------------------------------------------
const S = Object.assign({ flip: 11, season: "auto", passes: { ikon: true, epic: false, indy: false, overnight: false },
  alerts: { powder: true, powderIn: 6, home: true, closures: true, morning: false, channel: "push" } }, store.get("settings", {}));
const saveSettings = () => store.set("settings", S);

// ---- Time in Denver -----------------------------------------------------------------------------------
const TZ = "America/Denver";
const parts = d => Object.fromEntries(new Intl.DateTimeFormat("en-US", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false })
  .formatToParts(d).filter(p => p.type !== "literal").map(p => [p.type, p.value]));
const nowParts = () => { const p = parts(new Date()); return { iso: `${p.year}-${p.month}-${p.day}`, hour: +p.hour % 24, minute: +p.minute }; };
const addDays = (iso, n) => { const d = new Date(iso + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const pyDow = iso => (new Date(iso + "T12:00:00Z").getUTCDay() + 6) % 7;     // Monday 0, like the logger
const dayShort = iso => new Date(iso + "T12:00:00Z").toLocaleDateString("en-US", { timeZone: "UTC", weekday: "short", day: "numeric" });
const dayLong = iso => new Date(iso + "T12:00:00Z").toLocaleDateString("en-US", { timeZone: "UTC", weekday: "long" });
const dayMed = iso => new Date(iso + "T12:00:00Z").toLocaleDateString("en-US", { timeZone: "UTC", weekday: "short", month: "short", day: "numeric" });
const clock = h => { h = ((h % 24) + 24) % 24; const hh = Math.floor(h), m = Math.round((h - hh) * 60); return `${hh % 12 || 12}${m ? ":" + String(m).padStart(2, "0") : ""} ${hh < 12 ? "AM" : "PM"}`; };
const clockS = h => `${h % 12 || 12}${h < 12 ? "a" : "p"}`;
const hm = m => { m = Math.max(1, Math.round(m)); return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`; };
const fmtTime = iso => iso ? new Date(iso).toLocaleTimeString("en-US", { timeZone: TZ, hour: "numeric", minute: "2-digit" }) : "";
const fmtDayTime = iso => iso ? new Date(iso).toLocaleString("en-US", { timeZone: TZ, weekday: "short", hour: "numeric", minute: "2-digit" }) : "";

// ---- One system: colors -----------------------------------------------------------------------------
// Traffic: share of the trip lost to traffic. Under 12% green, 12 to 30% amber, over 30% red.
const tone = p => p == null ? "n" : p < 0.12 ? "g" : p <= 0.30 ? "a" : "r";
const TONE = { g: "#2E9D5B", a: "#C97F00", r: "#D7372A", n: "#A3ADB7" };
const TONE_T = { g: "#1E7B45", a: "#8F5A00", r: "#B42318", n: "#4B5966" };
const WORD = { g: "Light", a: "Busy", r: "Heavy", n: "No data" };
const snowBg = n => n >= 6 ? "#2F6FB8" : n >= 3 ? "#9EC3EA" : n >= 1 ? "#CFE1F4" : "#FFFFFF";
const meter = (lvl, est) => `<span class="meter" title="${lvl ? "Crowd " + lvl + " of 4" + (est ? " (estimate)" : "") : "No crowd reading"}">${[1, 2, 3, 4].map(i => `<i class="${lvl && i <= lvl ? "on" : ""}"></i>`).join("")}</span>`;
const CROWD_WORD = ["No reading", "Light", "Busy", "Packed", "Slammed"];

// ---- Mountains --------------------------------------------------------------------------------------
const BAND_KEYS = ["i25_golden", "golden_us6", "us6_floyd", "floyd_idaho", "idaho_empire", "empire_georgetown", "georgetown_216", "x216_silverthorne", "silverthorne_copper"];
// base: minutes from Coors Field on an empty road. It is what every drive time adds its delay to, so it has to match the
// stretches the delay is measured on. Measured Nov 29, 2026 as the sum of those stretches heading home (the direction CDOT
// covers end to end): TomTom's empty-road time for the I-25 stretch and the side road, CDOT's normal time for each I-70
// stretch, and TomTom's whole Eldora route. The old guesses (Copper 90, A-Basin 90, Winter Park 96, Eldora 66) ran up to
// 15 minutes long, so a Winter Park card read "1:38" over "1:15 on an empty road".
const MTS = {
  copper: { name: "Copper", short: "Copper", route: "I-70", way: "I-70", base: 86, bands: 9, seg: null, lat: 39.5022, lon: -106.1497, open: [9, 9], close: 16, events: [["I70", 195, 260], ["US6", 275, 285], ["I25", 209, 213]] },
  abasin: { name: "A-Basin", short: "A-Basin", route: "Loveland Pass", way: "Loveland Pass", base: 75, bands: 7, seg: ["pass", "x216>abasin"], lat: 39.6423, lon: -105.8717, open: [9, 8.5], close: 16, events: [["I70", 216, 260], ["US6", 220, 230], ["US6", 275, 285], ["I25", 209, 213]] },   // US 6 from A-Basin (MP 219.9) over the pass to I-70
  winterpark: { name: "Winter Park", short: "W. Park", route: "Berthoud", way: "Berthoud Pass", base: 81, bands: 5, seg: ["berthoud", "empire>winterpark"], lat: 39.8868, lon: -105.7625, open: [8.5, 8.5], close: 16, events: [["I70", 232, 260], ["US40", 231, 259], ["US6", 275, 285], ["I25", 209, 213]] },
  eldora: { name: "Eldora", short: "Eldora", route: "Nederland", way: "Boulder Canyon", base: 67, bands: 0, seg: null, eldora: true, lat: 39.9372, lon: -105.5827, open: [8.5, 8.5], close: 16, events: [["CO119", 25, 42]] },
};
const MKEYS = Object.keys(MTS);
// Winter Park opens at 8 on weekends from Dec 5 to Apr 4 this season.
const liftOpen = (k, iso) => { const M = MTS[k], we = pyDow(iso) >= 5 || isOffDay(iso); if (k === "winterpark" && we && iso >= "2026-12-05" && iso <= "2027-04-04") return 8; return M.open[we ? 1 : 0]; };

let D = null, MAP = null;
const PREV = { snap: store.get("snap", null), data: store.get("dataSnap", null) };
const UI = { dest: null, win: null, compare: false, mapMode: store.get("mapMode", "line"), tab: "today", dir: null, selHour: null, openM: null, weekDay: null, weekDir: "W", crowdM: null, histDay: null, histDir: "W", histM: null,
  closed: new Set(store.get("closed", [])) };

// ---- Model helpers ----------------------------------------------------------------------------------
const dayInfo = iso => ((D.model.days || {})[iso]) || { type: "typical", tags: [] };
// What a day is underneath: a disrupted day (closures) that is also a holiday or school break keeps that type for the boost.
function baseType(iso) {
  const i = dayInfo(iso); if (i.type !== "disrupted") return i.type;
  if (i.base) return i.base;
  const t = i.tags || [];
  return t.some(x => !/blackout$|^School break/.test(x)) ? "holiday" : t.some(x => /^School break/.test(x)) ? "break" : "typical";
}
const isOffDay = iso => D && ["holiday", "break"].includes(baseType(iso));
const dayTags = iso => dayInfo(iso).tags || [];
function liftFor(iso) {
  const t = baseType(iso); if (t === "typical") return 1;
  const dt = (D.model.day_types || {})[t] || {}; return dt.lift || (t === "holiday" || t === "break" ? 1.4 : 1);
}
// Typical delay (minutes) for a weekday and hour: I-70 Coors to Copper, or Winter Park's or A-Basin's own drive (the I-70
// legs it drives plus its side road, from the logger's per-mountain profile, Nov 29). Logged days are blended with the
// generic pattern, which counts as PRIOR_DAYS days, so one quiet evening can't stand in for "a typical Saturday". Same
// rule as the logger.
const PRIOR_DAYS = 2;
const mtModel = k => k && (D.model.mt_slots || {})[k] && (D.model.mt_generic || {})[k] ? { slots: D.model.mt_slots[k], generic: D.model.mt_generic[k] } : null;
function typicalAt(dow, dir, h, k) {
  const mm = mtModel(k);
  if (!mm && k && k !== "copper") return typicalAt(dow, dir, h) * (MTS[k].bands / 9);   // until the logger's per-mountain model is in
  const slots = (mm ? mm.slots : D.model.slots) || {}, gen = (mm ? mm.generic : D.model.generic) || {}, hh = String(h).padStart(2, "0");
  const got = [`${dow}-${hh}00-${dir}`, `${dow}-${hh}30-${dir}`].map(x => slots[x]).filter(Boolean);
  const day = (gen[dir] || {})[dow], g = day ? (day[h] || 0) : null;
  if (!got.length) return g || 0;
  const m = got.reduce((a, x) => a + x.median, 0) / got.length, n = got.reduce((a, x) => a + (x.n || 1), 0) / got.length;
  return g == null ? m : (n * m + PRIOR_DAYS * g) / (n + PRIOR_DAYS);
}
// The weekday whose pattern a date follows. GoI70: when a holiday falls on a Monday, Monday afternoon eastbound runs like a
// typical Sunday with more volume (the holiday boost adds the volume). That's the Monday a holiday period ends on.
const patternDow = (iso, dir) => dir === "E" && pyDow(iso) === 0 && (D.model.holidays || []).some(x => x[1] === iso) ? 6 : pyDow(iso);
// Expected delay for a date and hour to a mountain (Copper when none is named): typical for the weekday, scaled for
// holidays and breaks. Eldora uses its Boulder Canyon pattern.
function expected(iso, dir, h, k) { return k && MTS[k].eldora ? r1(eldoraTypical(iso, h)) : r1(typicalAt(patternDow(iso, dir), dir, h, k) * liftFor(iso)); }

// ---- GoI70 (I-70 Coalition travel forecast, posted Thursdays) ----------------------------------------------------
// Its line for a date and direction: this week's issue, else its forecast for the same holiday last season, else its
// typical winter pattern for the weekday. window/peak are decimal hours.
function goi70For(iso, dir) {
  const G = D.goi70; if (!G) return null;
  const d = (G.days || {})[iso]; if (d && d[dir]) return { kind: "issue", r: d[dir], issued: d.issued };
  const p = (G.past || {})[iso]; if (p && p[dir]) return { kind: "past", r: p[dir], date: p.date, holiday: p.holiday };
  const t = ((G.typical || {})[patternDow(iso, dir)] || {})[dir]; if (t) return { kind: "typical", r: t };
  return null;
}
const goi70Win = x => x && !x.r.none ? (x.r.peak || x.r.window) : null;
// GoI70 at a glance: one row per day, a lane each way on a 5 AM to 10 PM axis. Amber = the hours it names (solid = its
// peak), thin green = "no delays", a dot = the logged peak (colored like every delay), and a check or cross once graded.
// The full text sits behind "Full forecast".
const G70_H0 = 5, G70_H1 = 22, g70x = h => ((Math.min(G70_H1, Math.max(G70_H0, h)) - G70_H0) / (G70_H1 - G70_H0) * 100).toFixed(2);
function g70Lane(r, pk) {
  let seg = "";
  if (r && r.none) seg = `<span style="position:absolute;left:0;right:0;top:3px;height:2px;border-radius:1px;background:#2E9D5B;opacity:.55"></span>`;
  else if (r) { const w = r.window, k = r.peak || w;
    if (w) seg += `<span style="position:absolute;left:${g70x(w[0])}%;width:${(g70x(w[1]) - g70x(w[0])).toFixed(2)}%;top:0;bottom:0;border-radius:4px;background:#C97F00;opacity:${r.peak ? 0.35 : 0.9}"></span>`;
    if (r.peak) seg += `<span style="position:absolute;left:${g70x(k[0])}%;width:${(g70x(k[1]) - g70x(k[0])).toFixed(2)}%;top:0;bottom:0;border-radius:4px;background:#C97F00"></span>`;
    if (!w) seg = `<span style="position:absolute;left:0;right:0;top:3px;border-top:2px dotted #7A8794"></span>`; }
  const dot = pk ? `<span title="Logged peak ${plusMin(pk[1])} min at ${clock(pk[0])}" style="position:absolute;left:${g70x(pk[0] + 0.5)}%;top:50%;width:10px;height:10px;margin:-5px 0 0 -5px;border-radius:50%;background:${TONE[tone(pk[1] / MTS.copper.base)]};border:2px solid #FFFFFF"></span>` : "";
  return `<div style="position:relative;height:8px;border-radius:4px;background:#EEF1F4">${seg}${dot}</div>`;
}
const g70Right = (r, g, pk) => { if (!g && pk && r && (r.none || r.window)) { const w = r.window, hit = r.none ? pk[1] < 15 : pk[1] >= 15 && pk[0] >= w[0] - 1 && pk[0] <= w[1];
    return `<span title="So far today" style="color:${hit ? "#1E7B45" : "#8F5A00"};font-weight:600;opacity:.8">${hit ? "✓" : "✗"} ${plusMin(pk[1])}</span>`; }
  return g70RightDone(r, g); };
const g70RightDone = (r, g) => g ? (g.hit === true ? `<span style="color:#1E7B45;font-weight:600">✓ ${plusMin(g.logged_peak[1])}</span>` : g.hit === false ? `<span style="color:#8F5A00;font-weight:600">✗ ${plusMin(g.logged_peak[1])}</span>` : `<span class="muted">${plusMin(g.logged_peak[1])}</span>`)
  : !r ? `<span class="muted">n/a</span>` : r.none ? `<span style="color:#1E7B45">clear</span>` : r.delay ? `<span style="color:#8F5A00">${r.delay[0] === r.delay[1] ? r.delay[0] : r.delay[0] + "–" + r.delay[1]}m</span>` : r.window ? `<span style="color:#8F5A00">slow</span>` : "";
// rows: [[label, {W: line, E: line}, {W: grade, E: grade}, {W: [h, v] logged so far}], ...]
function g70Grid(rows) {
  const axis = `<div style="display:grid;grid-template-columns:40px 40px minmax(0,1fr) 52px;gap:0 8px"><span></span><span></span><div style="position:relative;height:14px;font-size:10px;color:#4B5966">${[6, 9, 12, 15, 18, 21].map(h => `<span style="position:absolute;left:${g70x(h)}%;transform:translateX(-50%)">${clockS(h)}</span>`).join("")}</div><span></span></div>`;
  return axis + rows.map(([lbl, rr, gg, live]) => `<div style="display:grid;grid-template-columns:40px 40px minmax(0,1fr) 52px;gap:6px 8px;align-items:center;padding:6px 0;border-top:1px solid #CBD3DB">
    <b style="grid-row:span 2;font-size:13px">${lbl}</b>${["W", "E"].map(d => `<span class="kick" style="font-size:10px">${d === "W" ? "Up" : "Home"}</span>${g70Lane(rr[d], (gg[d] || {}).logged_peak || live[d])}<span style="font-size:12px;text-align:right;white-space:nowrap">${g70Right(rr[d], gg[d], live[d])}</span>`).join("")}</div>`).join("");
}
const g70Day = d => dayLong(d).slice(0, 3);
const g70Span = w => { const a = clock(w[0]), b = clock(w[1]); return (a.slice(-2) === b.slice(-2) ? a.replace(/ (AM|PM)$/, "") : a).replace(":00", "") + "–" + b.replace(":00", ""); };
const g70Text = (blocks) => `<details style="font-size:13px;color:#2C3A47"><summary style="cursor:pointer;color:#1F5FA8;font-size:12px;font-weight:600">Full forecast</summary><div style="display:flex;flex-direction:column;gap:6px;padding-top:8px">${blocks}</div></details>`;
// What I-70 has logged so far today each way (the worst hour 5 AM to 10 PM), for the lane dots and today's running grade.
function g70Live(iso, hour) {
  const one = d => { const H = hourly("copper", iso, d, hour, true), hs = H.vals.map((v, h) => [h, v]).filter(([h]) => H.logged[h] && h >= G70_H0 && h < G70_H1);
    return hs.length ? hs.reduce((a, b) => b[1] > a[1] ? b : a) : null; };
  return iso === nowParts().iso ? { W: one("W"), E: one("E") } : {};
}
// One day's summary line: "up clear, home 1–6 PM", with what's logged so far today.
function g70Sum(iso, live) {
  const part = d => { const x = goi70For(iso, d); if (!x) return ""; const w = goi70Win(x), l = live[d];
    const busy = l && l[1] >= 15;
    return `${d === "W" ? "up" : "home"} ${x.r.none ? (busy ? "said clear" : "clear") : w ? g70Span(w) : "see text"}${busy ? `, logged ${plusMin(l[1])}` : ""}`; };
  const x = goi70For(iso, "E") || goi70For(iso, "W"), src = !x ? "" : x.kind === "past" ? `, last year's ${x.holiday}` : x.kind === "typical" ? ", typical, not posted" : "";
  return [part("W"), part("E")].filter(Boolean).join(", ") + src || "no GoI70 forecast for this day";
}
// Week, under the crowd module: GoI70 for the picked day only, one row (dots = logged so far if it's today); text behind "Full forecast".
function renderGoi70Day(iso, phone) {
  const G = D.goi70; if (!G) return "";
  const gx = { W: goi70For(iso, "W"), E: goi70For(iso, "E") }; if (!gx.W && !gx.E) return "";
  const { iso: today, hour } = nowParts(), live = g70Live(iso, hour), sum = g70Sum(iso, live);
  const body = g70Grid([[iso === today ? "Today" : g70Day(iso), { W: (gx.W || {}).r, E: (gx.E || {}).r }, (G.graded || {})[iso] || {}, live]]) +
    g70Text(["W", "E"].filter(d => gx[d]).map(d => `<span><b>${d === "W" ? "Up" : "Home"}:</b> ${esc(gx[d].r.text)}</span>`).join("") +
      (G.update ? `<span><b>Weather:</b> ${esc(G.update)}</span>` : "") + `<span class="small muted">From <a href="${esc(G.url)}" target="_blank" rel="noopener">GoI70</a>${(gx.E || gx.W).kind === "past" ? `, last year's ${esc((gx.E || gx.W).holiday)}` : (gx.E || gx.W).kind === "typical" ? ", its typical pattern (not posted yet)" : ""}. Amber: hours it calls slow. Green line: no delays. Dot: logged peak.</span>`);
  if (phone) return pmod("wgoi70", "GoI70", esc(sum), body, `GoI70 for ${dayLong(iso)}`, 8);
  return `<section class="card" style="display:flex;flex-direction:column;gap:8px;padding:16px 24px" aria-label="GoI70 for ${dayLong(iso)}"><div class="row" style="justify-content:space-between;align-items:baseline"><h2 class="sg" style="margin:0;font-size:18px;font-weight:600">GoI70</h2><span style="font-size:12px;color:#4B5966">${esc(sum)}</span></div>${body}</section>`;
}
// Today, after the planner: GoI70's whole issue, a row per day (yesterday on, graded once logged; today's dots are logged
// so far), plus last season's lines for coming holiday days with no issue yet. Header: today your way, then its next slow window.
function renderGoi70Full(sel, phone) {
  const G = D.goi70; if (!G) return "";
  const { iso, hour } = nowParts(), gr = G.graded || {};
  const days = [...new Set([...Object.keys(G.days || {}).filter(d => d >= addDays(iso, -1)), ...Object.keys(G.past || {}).filter(d => d > iso).slice(0, 3), sel])].sort().slice(0, 7);
  const rows = days.map(d => { const lbl = d === iso ? "Today" : g70Day(d);
    return [lbl, { W: (goi70For(d, "W") || {}).r, E: (goi70For(d, "E") || {}).r }, gr[d] || {}, d === iso ? g70Live(iso, hour) : {}]; });
  const kinds = days.map(d => goi70For(d, "E") || goi70For(d, "W")).filter(Boolean);
  const note = kinds.some(x => x.kind === "typical") ? " Days without a posted forecast show its typical pattern." : kinds.some(x => x.kind === "past") ? " Holiday days without a forecast yet show last season's." : "";
  const keyTxt = `Amber: hours it calls slow (solid at its peak). Green line: no delays. Dot: logged peak. ✓ or ✗: right or missed (today's so far, faded).${note}`;
  const key = `<span class="ki kl" tabindex="0" role="button" style="display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;border-radius:50%;border:1px solid #C5CDD5;color:#1F5FA8;font-size:11px;flex:none" aria-label="Key">i<span class="tt">${esc(keyTxt)}</span></span>`;
  // Desktop with Compare open: the planner grows, so this card spends the room on the forecast's words for today on.
  const open = !phone && UI.compare;
  // The words sit in an absolutely placed box inside a flexible slot, so they only use height the planner already took:
  // they never make the row taller, and scroll if there's more than fits.
  const lines = open ? `<div style="flex:1 1 auto;min-height:0;position:relative"><div style="position:absolute;inset:0;overflow-y:auto;display:flex;flex-direction:column;gap:4px;padding-top:6px;border-top:1px solid #CBD3DB;font-size:13px;color:#2C3A47">${days.filter(d => d >= iso).flatMap(d => ["W", "E"].map(x => { const y = goi70For(d, x); return y ? `<span><b>${d === iso ? "Today" : dayLong(d)} ${x === "W" ? "up" : "home"}:</b> ${esc(y.r.text)}</span>` : ""; })).join("")}${G.update ? `<span><b>Weather:</b> ${esc(G.update)}</span>` : ""}</div></div>` : "";
  const text = g70Text([...days.flatMap(d => ["W", "E"].map(x => { const y = goi70For(d, x); return y ? `<span><b>${dayLong(d)} ${x === "W" ? "up" : "home"}:</b> ${esc(y.r.text)}</span>` : ""; })),
    ...(G.summary || []).map(t => `<span>${esc(t)}</span>`), G.update ? `<span><b>Weather:</b> ${esc(G.update)}</span>` : "",
    `<span class="small muted">${G.title ? `${esc(G.title)}, posted ${esc(dayMed(String(G.issued || "").slice(0, 10)))}. ` : ""}From <a href="${esc(G.url)}" target="_blank" rel="noopener">GoI70</a> (I-70 Coalition, from CDOT history). Its minutes are over a normal day, ours over an empty road.</span>`].join(""));
  const dir = curDir(), tx = goi70For(iso, dir), lv = g70Live(iso, hour)[dir], busy = lv && lv[1] >= 15, tw = tx && goi70Win(tx);
  const nx = days.filter(d => d > iso).map(d => ["E", "W"].map(x => [d, x, goi70For(d, x)]).find(([, , y]) => y && goi70Win(y))).find(Boolean);
  const sum = [tx ? `${dir === "W" ? "Up" : "Home"} today: ${tx.r.none ? (busy ? "said clear" : "clear") : tw ? g70Span(tw) : "see text"}${busy ? `, logged ${plusMin(lv[1])}` : ""}` : "",
    nx ? `${g70Day(nx[0])} ${nx[1] === "W" ? "up" : "home"} ${g70Span(goi70Win(nx[2]))}` : ""].filter(Boolean).join(", ") || "no GoI70 forecast posted";
  const body = `${g70Grid(rows)}${lines}<div class="row" style="gap:10px;font-size:12px;align-items:flex-start">${key}<div style="flex:1;min-width:0">${text}</div></div>`;
  if (phone) return pmod("goi70", "GoI70 forecast", esc(sum), body, "GoI70 forecast", 8);
  return `<section class="card" style="display:flex;flex-direction:column;gap:8px;padding:18px 24px" aria-label="GoI70 forecast"><div class="row" style="justify-content:space-between;align-items:baseline"><h2 class="sg" style="margin:0;font-size:20px;font-weight:600">GoI70 forecast</h2><span style="font-size:12px;color:#4B5966">${esc(sum)}</span></div>${body}</section>`;
}
// GoI70 under a 24-hour drive chart (Dec 1, Ian): a thin track lined up with the bars, its slow hours marked (darker at its
// peak), one plain line saying what it calls for this direction, and its own words behind "Full forecast". No separate card.
function g70Track(iso, dir, phone, todayLive) {
  const G = D.goi70, x = G && goi70For(iso, dir); if (!x) return "";
  const r = x.r, w = r.none ? null : (r.window || r.peak), pk = r.peak, X = h => (h / 24 * 100).toFixed(2);
  const seg = (a, c) => `<span style="position:absolute;left:${X(a[0])}%;width:${(X(a[1]) - X(a[0])).toFixed(2)}%;top:0;bottom:0;border-radius:3px;background:${c}"></span>`;
  const track = `<div style="position:relative;height:6px;border-radius:3px;background:#EEF1F4">${w ? seg(w, "#A3ADB7") : ""}${pk ? seg(pk, "#4B5966") : ""}</div>`;
  const way = dir === "W" ? "going up" : "heading home", src = x.kind === "past" ? `, from last year's ${esc(x.holiday)}` : x.kind === "typical" ? ", its usual pattern" : "";
  const said = r.none ? `no delays expected ${way}` : w ? `slow ${clock(w[0])} to ${clock(w[1])} ${way}${pk && r.window ? `, worst ${clock(pk[0])} to ${clock(pk[1])}` : ""}` : `see its forecast ${way}`;
  const lv = todayLive && todayLive[dir], check = lv && lv[1] >= 15 ? `. Logged so far: ${plusMin(lv[1])} min at ${clock(lv[0])}` : "";
  const words = `<details style="font-size:13px;color:#2C3A47"><summary style="cursor:pointer;color:#1F5FA8;font-size:12px;font-weight:600">Full forecast</summary><div style="display:flex;flex-direction:column;gap:4px;padding-top:6px">${["W", "E"].map(d => { const y = goi70For(iso, d); return y ? `<span><b>${d === "W" ? "Up" : "Home"}:</b> ${esc(y.r.text)}</span>` : ""; }).join("")}${G.update ? `<span><b>Weather:</b> ${esc(G.update)}</span>` : ""}<span style="font-size:12px;color:#4B5966">From <a href="${esc(G.url)}" target="_blank" rel="noopener">GoI70</a>, the I-70 Coalition's forecast. How it did is on History.</span></div></details>`;
  return `<div style="display:grid;grid-template-columns:${phone ? 28 : 34}px minmax(0,1fr);column-gap:8px;row-gap:6px;align-items:center"><span style="font-size:11px;font-weight:600;color:#4B5966;text-align:right">GoI70</span>${track}<span></span><div class="row" style="justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap"><span style="font-size:13px;color:#2C3A47">${said.charAt(0).toUpperCase() + said.slice(1)}${src}${check}.</span></div><span></span>${words}</div>`;
}
// Its window drawn over a 24-hour bar chart: a dashed line across the hours it names.
function goi70Mark(iso, dir, top) {
  const w = goi70Win(goi70For(iso, dir)); if (!w) return "";
  return `<div title="GoI70: ${clock(w[0])} to ${clock(w[1])}" style="position:absolute;left:${(w[0] / 24 * 100).toFixed(2)}%;width:${((w[1] - w[0]) / 24 * 100).toFixed(2)}%;top:${top}px;border-top:2px dashed #4B5966;pointer-events:none"></div>`;
}
const loggedDay = iso => ((D.recent || {}).days || {})[iso] || null;
// A logged hour: a TomTom route (rk), a mountain's own drive (k; Eldora is its Boulder Canyon route), or I-70 to Copper.
// Days logged before the per-mountain history fall back to Copper's I-70 scaled by the mountain's share of the bands.
const mtCell = (day, dir, h, k) => (((((day || {}).mts || {})[k] || {})[dir] || {})[h]) || null;
function loggedAt(day, dir, h, rk, k) {
  if (!day) return null;
  if (!rk && k && MTS[k].eldora) rk = "eldora_boulder";
  if (!rk && k) { const m = mtCell(day, dir, h, k); if (m) return m.n >= 2 ? m.mean : null;
    if (day.mts) return null; const c = loggedAt(day, dir, h); return c == null ? null : k === "copper" ? c : c * MTS[k].bands / 9; }
  const c = rk ? (((day.routes || {})[rk] || {})[dir] || {})[h] : ((day.i70 || {})[dir] || {})[h];
  return c && c.n >= 2 ? c.mean : null;
}
// Was the mountain's way closed for most of a logged hour (COtrip)?
const loggedClosed = (day, dir, h, k) => { const m = mtCell(day, dir, h, k || "copper"); return !!(m && (m.c || 0) >= 0.5); };
// ...but TomTom's live data showed traffic moving through the closed stretch for most of those readings (the logger's
// "s"; side roads only, I-70 closures aren't cross-checked). COtrip stays the authority: still not best, worst or peak.
const loggedSeen = (day, dir, h, k) => { const m = mtCell(day, dir, h, k || "copper"); return !!(m && (m.c || 0) >= 0.5 && (m.s || 0) >= m.c / 2); };
// The drive by the way around while it was shut, where the logger could time one (Dec 4, Ian): {a: minutes over the
// usual empty road, av: the way}. Eldora's closed hours are filed under its own name.
const loggedAround = (day, dir, h, k) => { const m = mtCell(day, dir, h, k || "copper"); return m && (m.c || 0) >= 0.5 && m.a != null ? m : null; };
// Best time to leave: the latest hour before the road gets more than halfway from the quietest hour to the worst.
function bestLeave(byHour) {
  const hs = Object.keys(byHour).map(Number).sort((a, b) => a - b); if (!hs.length) return null;
  const vs = hs.map(h => byHour[h]), q = Math.min(...vs), w = Math.max(...vs);
  if (w - q < 2) return hs[vs.indexOf(q)];
  const first = hs.find(h => byHour[h] > q + (w - q) / 2); return Math.max(hs[0], first - 1);
}
function dayProfile(iso, k) {
  const up = {}, home = {}; for (let h = 5; h < 11; h++) up[h] = expected(iso, "W", h, k); for (let h = 11; h < 19; h++) home[h] = expected(iso, "E", h, k);
  const upPeak = Math.max(...Object.values(up)), homePeak = Math.max(...Object.values(home));
  const homeBad = Object.keys(home).map(Number).filter(h => home[h] >= 15);
  return { up, home, upPeak, homePeak, leaveH: upPeak >= 10 ? bestLeave(up) : null,
    leave: upPeak >= 10 ? `Leave by ${clock(bestLeave(up))}` : "No rush going up",
    homeLine: homeBad.length ? `Home by ${clock(homeBad[0])} or after ${clock(homeBad[homeBad.length - 1] + 1)}` : "No rush coming home" };
}

// ---- Roads now ----------------------------------------------------------------------------------------
// A reading over 45 minutes old isn't the road now (Nov 29). TomTom times the side roads 5 AM to 10 PM and CDOT's I-70
// sensors report all night, so outside those hours (or if a run is missed) both maps draw the road grey, trips count it
// as an empty road, and its card says when it was last read. segAny and bandAny still give the old reading for that.
const STALE_MIN = 45;
const fresh = at => !!at && (Date.now() - Date.parse(at)) / 6e4 <= STALE_MIN;
const ttHours = () => { const h = (((D.sources || {}).tomtom_hours) || {}).routing || [5, 22]; return `${clock(h[0])} to ${clock(h[1])}`; };
const bandAny = (key, dir) => ((D.i70_stretches || {})[key] || {})[dir] || null;
const band = (key, dir) => fresh((D.i70_stretches || {}).at) ? bandAny(key, dir) : null;
const segAny = (rk, key, dir) => { const r = (D.roads || {})[rk]; const x = r && r[dir]; return x ? (x.segs || []).find(s => s.key === key) || null : null; };
// Flow tiles (Dec 11, Ian approved the Dec 7 test's recommendation): where TomTom routing has no reading in 45 min
// (overnight, and the off-direction of Dillon, Boulder Canyon, Coal Creek and CO 119), the logger's latest flow-tile reading
// stands in, against the stretch's routing empty-road minutes. It is an estimate: both maps draw it faded and its card says
// so. The test found tiles close to routing in light traffic but too slow in jams on two-lane roads and too fast on Denver
// streets, so routing stays the drive times while it runs. No tiles cover the upper Eldora road.
const TILE_SKIP = new Set(["nederland>eldora"]);
const TILE_FADE = 0.45;
const tileAny = (key, dir) => { const t = D.tiles_now; return t && t.stretches && !TILE_SKIP.has(key) ? t.stretches[key + "|" + dir] || null : null; };
function tileOf(rk, key, dir) {
  const t = D.tiles_now, x = t && fresh(t.at) ? tileAny(key, dir) : null, s = segAny(rk, key, dir);
  if (!x || !s || x.delay_min == null || (x.covered || 0) < 0.5) return null;
  const free = s.free_min || s.minutes, delay = Math.max(0, x.delay_min);
  return { ...s, minutes: r1(free + delay), free_min: free, delay_min: r1(delay), est: true, at: t.at, stale: false };
}
// Stretches TomTom's flow shows closed (0.3 km or more), a second signal beside COtrip, which stays the authority.
const tileShut = (key, dir) => { const t = D.tiles_now, x = t && fresh(t.at) ? tileAny(key, dir) : null; return x && (x.closed_km || 0) >= 0.3 ? x.closed_km : 0; };
const segLive = (rk, key, dir) => { const r = (D.roads || {})[rk]; const x = r && r[dir]; return x && fresh(x.at) ? segAny(rk, key, dir) : null; };
const segOf = (rk, key, dir) => segLive(rk, key, dir) || tileOf(rk, key, dir);
const segAt = (rk, dir) => (((D.roads || {})[rk] || {})[dir] || {}).at;
// A stale stretch counts as an empty road: its usual time, no delay.
const asEmpty = s => s ? { ...s, minutes: s.free_min || s.minutes, delay_min: 0, stale: true } : null;
const stub = dir => segOf("canyon", "coors>i25i70", dir) || segOf("eldora_boulder", "coors>i25i70", dir);
const stubOrEmpty = dir => stub(dir) || asEmpty(segAny("canyon", "coors>i25i70", dir) || segAny("eldora_boulder", "coors>i25i70", dir));
// Ian's way out of town (Nov 2026; wired into every trip Dec 5): I-25 from Coors Field to 6th Ave, then 6th Ave to I-70 at
// exit 260, timed by TomTom's 6th Ave route. The I-70 bands east of exit 260 (i25_golden, golden_us6) are I-25 direct's,
// so trips pick up I-70 at us6_floyd (MAIN_FROM). With no 6th Ave reading at all, the old I-25 direct pieces stand in.
const MAIN_FROM = 2;
const HEAD_LEGS = [["sixth", "coors>i25", "I-25, Coors Field to 6th Ave"], ["sixth", "i25>us6", "6th Ave, I-25 to I-70"]];
function headParts(dir) {
  const got = HEAD_LEGS.map(([rk, key, name]) => { const s = segOf(rk, key, dir) || asEmpty(segAny(rk, key, dir)); return s && { ...s, name, at: s.est ? s.at : s.stale && segAt(rk, dir), since: s.est && segAt(rk, dir) }; });
  if (got.every(Boolean)) return got;
  const st = stubOrEmpty(dir), b = ["i25_golden", "golden_us6"].map(k => bandLeg(k, dir));
  return [st && { ...st, name: "I-25, Coors Field to I-70", at: st.stale && [segAt("canyon", dir), segAt("eldora_boulder", dir)].filter(Boolean).sort().pop() },
    ...b.map((x, i) => x && { ...x, name: MAP.i70[i][4].replace(/^I-70, /, "I-70 "), at: null, stale: !band(x.key, dir) })].filter(Boolean);
}
const headSum = (dir, f) => headParts(dir).reduce((a, x) => a + (f(x) || 0), 0);
// Eldora is timed in the ski direction only: the reading for this direction if it's fresh, else the drive up if that is.
const eldoraRead = dir => { const er = (D.roads || {}).eldora_boulder || {}; return [[er[dir], dir], [er.W, "W"]].find(([x]) => x && fresh(x.at)) || [null, null]; };
function tripNow(k, dir) {
  const w = wayFor(k, dir), t = tripRoad(k, dir, w && w.skip);
  if (!w) return t;
  const delay = r1(Math.max(0, t.delay + w.extra_min));
  return { ...t, minutes: r1(t.minutes + w.extra_min), delay, pct: delay / MTS[k].base, nodata: w.alt ? false : t.nodata, [w.alt ? "alt" : "detour"]: w };
}
function tripRoad(k, dir, skip) {
  const M = MTS[k];
  if (viaKeystone(k, dir, skip)) {
    let min = headSum(dir, x => x.minutes), have = 0;
    BAND_KEYS.slice(MAIN_FROM, ABASIN_ALT.bands).forEach(b => { const x = band(b, dir) || bandAny(b, dir); if (x) { min += (x.norm_min || 0) + (band(b, dir) ? x.delay_min || 0 : 0); if (band(b, dir)) have++; } });
    keystoneSegs(dir).forEach(([rk, key, d]) => { const x = segOf(rk, key, d) || asEmpty(segAny(rk, key, d)); min += x ? x.minutes || 0 : 10; });
    const delay = Math.max(0, min - M.base);
    return { minutes: r1(min), delay: r1(delay), pct: delay / M.base, nodata: !have, via: "Keystone" };
  }
  if (M.eldora) { const [r] = eldoraRead(dir); if (!r) return { minutes: M.base, delay: 0, pct: 0, nodata: true };
    return { minutes: r.minutes, delay: Math.max(0, r.delay_min || 0), pct: (r.delay_min || 0) / (r.free_min || M.base) }; }
  let delay = headSum(dir, x => x.stale ? 0 : Math.max(0, x.delay_min || 0)), have = 0;
  BAND_KEYS.slice(MAIN_FROM, M.bands).forEach(b => { const x = band(b, dir); if (x) { delay += x.delay_min || 0; have++; } });
  if (M.seg) { const s = segOf(M.seg[0], M.seg[1], dir); if (s) delay += Math.max(0, s.delay_min || 0); }
  return { minutes: M.base + delay, delay: r1(delay), pct: delay / M.base, nodata: !have };
}
const EV_ROUTE = r => String(r || "").replace(/[\s-]/g, "").toUpperCase();
// Milepost ranges. COtrip lists many closures at one milepost with no end; those count as a point.
const overlaps = (a, b, c, d) => { if (a == null) return false; if (b == null) b = a; return Math.max(Math.min(a, b), c) <= Math.min(Math.max(a, b), d); };
const started = e => !e.began || Date.parse(e.began) <= Date.now();
// COtrip repeats a closure under several classes (road closure, road report); count each one once.
const closures = () => { const seen = new Set(); return (D.events || []).filter(e => started(e) && (e.class === "roadClosures" || /road closed/i.test(e.title || ""))).filter(e => { const k = `${EV_ROUTE(e.route)}|${e.title}|${num(e.mp_start)}|${e.began}`; if (seen.has(k)) return false; seen.add(k); return true; }); };
const plannedClosures = () => { const seen = new Set(); return (D.events || []).filter(e => !started(e) && (e.class === "roadClosures" || /road closed/i.test(e.title || ""))).filter(e => { const k = e.title + e.began; if (seen.has(k)) return false; seen.add(k); return true; }).sort((a, b) => Date.parse(a.began) - Date.parse(b.began)); };
function closuresOn(events, dir, skip) {
  const want = dir === "W" ? /westbound|both/i : /eastbound|both/i;
  return closures().filter(e => !(skip && skip(e)) && events.some(([rt, a, b]) => EV_ROUTE(e.route) === rt && overlaps(num(e.mp_start), num(e.mp_end), a, b)) && (EV_ROUTE(e.route) !== "I70" || want.test(e.title || "")));
}
// A-Basin's other way while Loveland Pass is closed (Nov 29): I-70 through the tunnel to Silverthorne, then US 6 through
// Dillon and Keystone (CDOT mileposts: Silverthorne 208.7, A-Basin 219.9). A-Basin reads Closed only when COtrip has both
// ways closed. Through Keystone, the drive is timed stretch by stretch and its delay is against A-Basin's usual drive over
// the pass, so the extra distance (about 25 minutes) shows as delay, the same as History and the forecasts.
const ABASIN_ALT = { bands: 8, events: [["I70", 205, 260], ["US6", 208.7, 219.9], ["US6", 275, 285], ["I25", 209, 213]] };
// Floyd Hill roadwork with a live detour timed by the logger (Dec 3, Ian): the way reads as a detour, not Closed. Only
// when every closure on it is that roadwork and the detour reading is fresh; otherwise it stays Closed.
function detourFor(k, dir) {
  const d = (D.detour || {})[dir], list = shutOn(k, dir);
  if (!d || !fresh(d.at) || !list.length || !planned(list)) return null;
  return list.every(e => EV_ROUTE(e.route) === "I70" && num(e.mp_start) >= 243.5 && (num(e.mp_end) || num(e.mp_start)) <= 247.5) ? { ...d, list } : null;
}
// ---- Ways around a closure (Dec 4, Ian): if the usual way is shut and roads we already time get around it, offer them ----
// Three swaps. East of Floyd Hill: Clear Creek Canyon (US 6), or 6th Ave to Golden and then the canyon. Eisenhower tunnel
// stretch, for Copper: Loveland Pass and Keystone. Eldora: Coal Creek Canyon or Black Hawk in place of Boulder Canyon.
// (A-Basin through the tunnel and Keystone while the pass is shut is viaKeystone above.)
const mpIn = (e, a, b) => { const x = num(e.mp_start), y = num(e.mp_end); return x != null && Math.min(x, y == null ? x : y) > a && Math.max(x, y == null ? x : y) < b; };
const i70On = (dir, test) => closures().filter(e => EV_ROUTE(e.route) === "I70" && i70Dir(e, dir) && test(e));
const CANYON_LEGS = ["coors>i25i70", "i25i70>x261", "x261>golden", "golden>floyd"].map(key => ["canyon", key]);
const PREFIX_WAYS = [
  { via: "Clear Creek Canyon", road: "US 6", row: "canyon", legs: CANYON_LEGS },
  { via: "6th Ave and Clear Creek Canyon", road: "US 6", row: "6th Ave and canyon", legs: [["sixth", "coors>i25"], ["sixth", "i25>us6"], ["sixth", "us6>golden"], ["canyon", "golden>floyd"]] },
];
// 6th Ave shut (Dec 5): I-25 to I-70, then I-70 to exit 260 (CDOT's golden_us6 band), in place of 6th Ave.
const I25_WAY = { via: "I-25 and I-70", road: "I-70", row: "I-25 and I-70", legs: [["canyon", "coors>i25i70"], ["canyon", "i25i70>x261"], ["band", "golden_us6"]] };
const TUNNEL_WAY = { via: "Loveland Pass and Keystone", road: "US 6", row: "Loveland Pass", legs: [["pass", "x216>abasin"], ["pass", "abasin>keystone"], ["dillon", "silverthorne>keystone", true]] };
const ELDORA_WAYS = [["eldora_coal", "Coal Creek Canyon"], ["eldora_119", "Black Hawk (CO 119)"]];
const other = dir => dir === "W" ? "E" : "W";
// What COtrip (or TomTom) says is blocking one timed stretch. The golden freeway stretch is I-70, which SEG_EV leaves to the bands.
const legShut = (rk, key, dir) => {
  const l = segShut(rk, key, dir).slice();
  if (key === "i25i70>x261") l.push(...i70On(dir, e => overlaps(num(e.mp_start), num(e.mp_end), 265.5, 274)));
  return l;
};
function altLegs(list, dir) {
  const out = [];
  for (const [rk, key, flip] of list) {
    if (rk === "band") { const b = bandLeg(key, dir); if (!b || i70Shut(key, dir).length) return null; out.push({ ...b, rk, at: (D.i70_stretches || {}).at, stale: !band(key, dir) }); continue; }
    const d = flip ? other(dir) : dir, r = (D.roads || {})[rk] || {};
    if (r.closed || legShut(rk, key, d).length || (r[d] || {}).detour) return null;
    const x = segOf(rk, key, d) || asEmpty(segAny(rk, key, d)); if (!x) return null;
    out.push({ ...x, rk, at: x.est ? x.at : segAt(rk, d) });
  }
  return out;
}
const legSum = (l, f) => l.reduce((a, x) => a + (f(x) || 0), 0);
const bandLeg = (key, dir) => { const b = band(key, dir), x = b || bandAny(key, dir); return x ? { key, free_min: x.norm_min, delay_min: b ? b.delay_min || 0 : 0, minutes: (x.norm_min || 0) + (b ? b.delay_min || 0 : 0) } : null; };
// One swap: the usual stretches it replaces, and the fastest open way in their place (null when there's none).
function swapFor(usual, ways, dir) {
  if (usual.some(x => !x)) return null;
  const open = ways.map(w => ({ ...w, got: altLegs(w.legs, dir) })).filter(w => w.got);
  if (!open.length) return null;
  const w = open.reduce((a, b) => legSum(b.got, x => x.minutes) < legSum(a.got, x => x.minutes) ? b : a);
  return { ...w, freeExtra: legSum(w.got, x => x.free_min) - legSum(usual, x => x.free_min), altDelay: legSum(w.got, x => x.delay_min), usualDelay: legSum(usual, x => x.delay_min) };
}
function eldoraAlt(dir) {
  const [read, rd] = eldoraRead(dir), r = (D.roads || {}).eldora_boulder || {}, u = read || r[dir] || r.W;
  const list = [...new Set([...closuresOn(MTS.eldora.events, dir), ...((u || {}).segs || []).flatMap(x => legShut("eldora_boulder", x.key, dir))])];
  if (!u || !(list.length || r.closed)) return null;
  const open = ELDORA_WAYS.map(([rk, via]) => { const o = (D.roads || {})[rk] || {}, d = o[dir] && fresh(o[dir].at) ? dir : o.W && fresh(o.W.at) ? "W" : o[dir] ? dir : "W", x = o[d];
    if (!x || o.closed || x.detour || (x.segs || []).some(sg => legShut(rk, sg.key, dir).length)) return null;
    const live = fresh(x.at), got = (x.segs || []).map(sg => { const y = live ? sg : tileOf(rk, sg.key, d) || asEmpty(sg); return { ...y, rk, at: y.est ? y.at : x.at }; });
    return { via, row: via, rk, got }; }).filter(Boolean);
  if (!open.length) return { shut: list };
  const w = open.reduce((a, b) => legSum(b.got, x => x.minutes) < legSum(a.got, x => x.minutes) ? b : a);
  const free = legSum(w.got, x => x.free_min), delay = legSum(w.got, x => x.delay_min), uf = u.free_min || MTS.eldora.base, ud = read ? Math.max(0, u.delay_min || 0) : 0;
  return { alt: true, ...w, list, closed: !!r.closed, usual: "Boulder Canyon", freeExtra: free - uf, altDelay: delay, extra_min: r1(free + delay - uf - ud), stale: w.got.some(x => x.stale), swaps: [] };
}
function altFor(k, dir) {
  if (MTS[k].eldora) { const e = eldoraAlt(dir); return e && e.alt ? e : null; }
  const swaps = [], gone = [];
  // East of Floyd Hill. The usual way is 6th Ave to exit 260, then I-70 (Dec 5). I-70 shut between exit 244 and exit 260:
  // the canyon ways, in place of 6th Ave and I-70 to Floyd Hill. Otherwise 6th Ave (or I-25 to it) shut: I-25 and I-70.
  const east = i70On(dir, e => mpIn(e, 244.5, 276) && overlaps(num(e.mp_start), num(e.mp_end), 244, 260));
  const six = [...new Set([...HEAD_LEGS.flatMap(([rk, key]) => segShut(rk, key, dir)), ...closures().filter(e => EV_ROUTE(e.route) === "US6" && overlaps(num(e.mp_start), num(e.mp_end), 275, 285))])];
  if (east.length) { const s = swapFor([...headParts(dir), bandLeg("us6_floyd", dir)], PREFIX_WAYS, dir); if (s) { swaps.push({ ...s, at: "east", bands: ["us6_floyd"], usual: "I-70" }); gone.push(...east, ...six); } }
  else if (six.length) { const s = swapFor(headParts(dir), [I25_WAY], dir); if (s) { swaps.push({ ...s, at: "east", bands: [], usual: "6th Ave" }); gone.push(...six); } }
  // Copper only: I-70 shut between exit 216 and Silverthorne.
  if (k === "copper") { const t = i70On(dir, e => mpIn(e, 205.2, 215.9));
    if (t.length) { const s = swapFor([bandLeg("x216_silverthorne", dir)], [TUNNEL_WAY], dir); if (s) { swaps.push({ ...s, at: "tunnel", usual: "I-70" }); gone.push(...t); } } }
  if (!swaps.length) return null;
  const skip = e => gone.includes(e);
  if (shutOn(k, dir, skip).length) return null;   // something else still blocks it, so it's Closed
  const sum = f => swaps.reduce((a, w) => a + f(w), 0);
  return { alt: true, via: swaps.map(w => w.via).join(", then "), row: swaps.map(w => w.row).join(" and "), usual: [...new Set(swaps.map(w => w.usual))].join(" and "), list: gone, skip, swaps,
    freeExtra: sum(w => w.freeExtra), altDelay: sum(w => w.altDelay), extra_min: r1(sum(w => w.freeExtra + w.altDelay - w.usualDelay)), stale: swaps.some(w => w.got.some(x => x.stale)) };
}
// The way the page offers while the usual one is shut: a tracked alternate, or the logger's Floyd Hill US 40 detour.
function wayFor(k, dir) {
  const d = detourFor(k, dir), a = altFor(k, dir);
  return d && a ? (a.extra_min < d.extra_min ? a : d) : a || d;
}
const closedFor = (k, dir) => { if (wayFor(k, dir)) return []; if (MTS[k].eldora) { const e = eldoraAlt(dir); if (e && e.shut) return e.shut; } return shutOn(k, dir); };
// COtrip says closed while CDOT's own sensors there read near normal: say so rather than pick one.
function sensorsDisagree(list, dir) {
  if (planned(list)) return "";
  for (const e of list) {
    if (EV_ROUTE(e.route) !== "I70" || !i70Dir(e, dir) || !e.began) continue;
    const key = BAND_KEYS.find(b => overlaps(num(e.mp_start), num(e.mp_end), I70_MP[b][0] + 0.01, I70_MP[b][1] - 0.01));
    const x = key && band(key, dir), at = (D.i70_stretches || {}).at;
    if (x && x.delay_min != null && x.delay_min < 3 && Date.parse(at) - Date.parse(e.began) >= 20 * 6e4)
      return `CDOT's I-70 times there still read near normal (${plusMin(x.delay_min)} min at ${fmtTime(at)}), so it may have reopened or be only partly closed. Check COtrip.`;
  }
  return "";
}
const altWhy = (w, dir) => w.list.length ? closedLine(w.list) : `TomTom finds no way through ${w.usual}.`;
const altLine = (w, k, dir) => `Take ${w.via}: ${plusMin(tripNow(k, dir).delay)} min over a clear ${w.usual}${w.stale ? " (some stretches have no live reading)" : ""}.`;
const detourLine = d => { const u = reopens(d.list); return `+${Math.round(d.extra_min)} min by the US 40 detour at Floyd Hill. I-70 closed for roadwork${u ? ` until ${fmtTime(u)}` : ""}`; };
function shutOn(k, dir, skip) {
  const on = closuresOn(MTS[k].events, dir, skip);
  if (k !== "abasin" || !on.length) return on;
  const alt = closuresOn(ABASIN_ALT.events, dir, skip);
  return alt.length ? [...new Set([...on, ...alt])] : [];
}
const viaKeystone = (k, dir, skip) => k === "abasin" && closuresOn(MTS.abasin.events, dir, skip).length > 0 && !closuresOn(ABASIN_ALT.events, dir, skip).length;
// The Keystone way's stretches: [band key or [route, stretch, direction it's read in]]. The pass route runs I-70 to Keystone,
// so Keystone to A-Basin (going up) is its eastbound reading.
const keystoneSegs = dir => [["dillon", "silverthorne>keystone", dir], ["pass", "abasin>keystone", dir === "W" ? "E" : "W"]];
// Why a road is closed. COtrip's stated cause when it gives one; otherwise a closure it also lists as road work is
// roadwork. Anything else says the cause isn't posted, never a guess. With several, the unplanned one leads.
const CAUSE = [["crash", /crash|accident|collision|jack.?kni|roll.?over|vehicle|semi|fire|police/i, "crash or incident"],
  ["weather", /avalanche|snow|weather|wind|\bic[ey]|visibility|rock|mud|flood|safety/i, "weather or safety"],
  ["unknown", null, "cause not posted"], ["seasonal", /seasonal/i, "for the season"], ["work", /construction|road ?work|bridge|maintenance|paving|blasting/i, "roadwork"]];
function causeOf(e) {
  const text = `${e.why || ""} ${String(e.title || "").replace(/^[^:]*:/, "")}`;
  const hit = ["seasonal", "work", "crash", "weather"].map(id => CAUSE.find(c => c[0] === id)).find(c => c[1].test(text));
  if (hit) return hit;
  const twin = (D.events || []).some(o => o.class === "roadWork" && o.began === e.began && EV_ROUTE(o.route) === EV_ROUTE(e.route) && num(o.mp_start) === num(e.mp_start));
  return CAUSE.find(c => c[0] === (twin || e.class === "roadWork" ? "work" : "unknown"));
}
const leadCause = list => CAUSE.find(c => list.some(e => causeOf(e)[0] === c[0])) || CAUSE[2];
const planned = list => list.length > 0 && leadCause(list)[0] === "work";
// When it's due to reopen, only if every closure in the set has a time still ahead.
function reopens(list) { const t = list.map(e => e.until && Date.parse(e.until) > Date.now() ? e.until : null); return list.length && t.every(Boolean) ? t.sort().pop() : null; }
const causeWords = list => { const c = leadCause(list); return c[0] === "work" ? "for roadwork" : c[0] === "crash" ? "for a crash or incident" : c[0] === "weather" ? "for weather or safety" : c[0] === "seasonal" ? "for the season" : "(cause not posted)"; };
const shutShort = list => { const u = reopens(list), c = leadCause(list)[2]; return u ? `${c}, until ${fmtTime(u)}` : c; };
// Roadwork signs are orange; everything else stays red.
const signColor = list => planned(list) ? "#D9660B" : TONE.r;

// One line for a set of closures: "I-70 eastbound closed at 3 points since 5:12 PM (COtrip)."
function closedLine(list) {
  const ways = [...new Set(list.map(e => String(e.title || "").split(":")[0].trim()).filter(Boolean))];
  const first = list.map(e => e.began).filter(Boolean).sort()[0];
  const u = reopens(list);
  return `${ways.join(" and ") || "Road"} closed ${causeWords(list)}${list.length > 1 ? ` at ${list.length} points` : ""}${first ? ` since ${fmtTime(first)}` : ""}${u ? `, due to reopen ${fmtTime(u)}` : ""} (COtrip).`;
}
const tractionFor = k => (D.events || []).filter(e => started(e) && e.class === "chainLaws" && !/commercial/i.test(e.title || "") && MTS[k].events.some(([rt, a, b]) => EV_ROUTE(e.route) === rt && overlaps(num(e.mp_start), num(e.mp_end), a, b)));

// ---- Snow and status ------------------------------------------------------------------------------------
const snowOf = k => { const s = (D.snow || {})[k] || {}, f = (D.forecast24 || {})[k] || {};
  return { new24: num(s.new24_in) || 0, depth: num(s.depth_in), temp: num(s.temp_f), fc24: num(f.snow_in) || 0, gust: num(f.gust_max_mph), tmin: num(f.temp_min_f), tmax: num(f.temp_max_f) }; };
// People counted in a base-area webcam frame (latest, if from the last 2 hours).
const CAMS_FOR_CROWD = ["abasin", "copper", "winterpark"];
const camOf = k => { const c = Object.entries((D.crowd || {})[k] || {}).filter(([src, v]) => src.startsWith("camera:") && (Date.now() - Date.parse(v.snapshot_time)) / 36e5 <= 2);
  if (!c.length) return null; return { n: c.reduce((a, [, v]) => a + (num(v.value) || 0), 0), cams: c.length, at: c.map(([, v]) => v.snapshot_time).sort().pop() }; };
const PARK_WORD = { "empty": "Empty", "mostly-open": "Mostly open", "filling-up": "Filling up", "filling": "Filling up", "mostly-full": "Mostly full", "full": "Full", "all-lots-full": "All lots full" };
const parkOf = k => { const v = ((D.crowd || {})[k] || {}).parking; if (!v || (Date.now() - Date.parse(v.snapshot_time)) / 36e5 > 2) return null; return { word: PARK_WORD[String(v.value).toLowerCase()] || v.value, level: num(v.level), at: v.snapshot_time }; };
const statusOf = k => (((D.status || {}).resorts) || {})[k] || {};
const isOpen = k => statusOf(k).open !== false;
// Crowd now (Nov 28): one level per mountain from cameras (x3, against the mountain's own normal), parking (x2),
// the last mile with the weather taken off (x1) and lifts open. The raw last mile is only a fallback.
// Crowd is only read while the lifts can draw a crowd: from 1.5 hours before they open to half an hour after they close.
// Outside that, traffic on the last mile is people driving home, not lift lines, so the level is "Lifts closed".
const liftsShut = k => { const { iso, hour, minute } = nowParts(), t = hour + minute / 60; return t < liftOpen(k, iso) - 1.5 || t >= MTS[k].close + 0.5; };
const crowdWord = cr => !cr ? "No reading" : cr.closed ? "Lifts closed" : cr.level ? CROWD_WORD[cr.level] : "No reading";
const crowdOf = k => { if (liftsShut(k)) return { level: 0, closed: true }; const n = (D.crowd_now || {})[k];
  if (n && n.at && (Date.now() - Date.parse(n.at)) / 36e5 <= 1) { const rd = (n.signals || {}).road || {};
    return n.level ? { level: n.level, ratio: num(rd.ratio), at: n.at, now: n } : null; }
  const c = ((D.crowd || {})[k] || {}).last_mile; if (!c) return null; const age = (Date.now() - Date.parse(c.snapshot_time)) / 36e5;
  return age > 3 ? null : { level: num(c.level), ratio: num(c.value), at: c.snapshot_time }; };
const pctUp = r => Math.round((r - 1) * 100);
// One line on what is driving the level, for the "Crowd now" box.
function crowdWhy(cr) {
  if (cr && cr.closed) return "Lifts closed for the day";
  if (!cr || !cr.level) return "No reading yet";
  const n = cr.now; if (!n) return `${CROWD_WORD[cr.level]}, last mile ${cr.ratio > 1.02 ? pctUp(cr.ratio) + "% slower" : "moving freely"}`;
  const s = n.signals || {}, lead = (n.why || [])[0], cam = s.cameras, pk = s.parking, rd = s.road;
  const wt = s.waits;
  const txt = lead === "lift waits" && wt ? `${wt.avg} min average lift wait`
    : lead === "cameras" && cam ? `${cam.n} ${cam.n === 1 ? "person" : "people"} on camera${cam.mode === "normal" ? `, normal ${cam.normal}` : ""}`
    : lead === "parking" && pk ? `lots ${(PARK_WORD[String(pk.word).toLowerCase()] || pk.word).toLowerCase()}`
    : rd ? (rd.weather ? "road slow both ways: weather" : rd.corrected > 1.02 ? `last mile +${pctUp(rd.corrected)}% after weather` : "last mile moving freely") : "";
  return `${CROWD_WORD[cr.level]}${txt ? ", " + txt : ""}`;
}
function quality(s) {
  if (s.new24 + s.fc24 < 1) return "Old snow";
  const cold = s.tmax != null && s.tmax <= 30 ? "cold and light" : s.tmax != null && s.tmax >= 36 ? "warm and heavy" : "medium density";
  return `${cold[0].toUpperCase() + cold.slice(1)}${s.tmin != null ? `, ${Math.round(s.tmin)} to ${Math.round(s.tmax)}°F` : ""}${s.gust >= 40 ? `; gusts ${Math.round(s.gust)} may scour` : ""}`;
}

// ---- Scoring: one set of weights, shown factor by factor ---------------------------------------------------
function scoreNow(k, dir) {
  const s = snowOf(k), t = tripNow(k, "W"), cl = closedFor(k, "W").length > 0, cr = crowdOf(k);
  const f = { snow: Math.min(40, (s.new24 + 0.5 * s.fc24) >= 1 ? 6 * (s.new24 + 0.5 * s.fc24) : 0), drive: -Math.min(15, t.delay * 0.5),
    wind: -Math.min(20, Math.max(0, (s.gust || 0) - 35)), roads: -(s.fc24 >= 6 ? 6 : s.fc24 >= 3 ? 3 : 0) - (tractionFor(k).length ? 3 : 0),
    closure: cl ? -40 : 0, crowd: cr && cr.level ? -(cr.level - 1) * 3 : 0 };
  const score = Math.max(0, Math.min(100, Math.round(50 + Object.values(f).reduce((a, b) => a + b, 0))));
  return { k, score, f, s, t, closed: cl, crowd: cr };
}
const ranked = () => MKEYS.filter(isOpen).map(k => scoreNow(k)).sort((a, b) => b.score - a.score || a.t.minutes - b.t.minutes);

// ---- The verdict ---------------------------------------------------------------------------------------
function verdictNow() {
  const { iso, hour } = nowParts(), dow = pyDow(iso), morning = hour < S.flip, info = dayInfo(iso);
  const weekend = dow >= 5 || (dow === 4 && hour >= 12), offDay = isOffDay(iso), busy = weekend || offDay, R = ranked(), top = R[0];
  if (!top) return { level: "n", line: "Nothing's open yet.", why: "None of your mountains are open.", top: null };
  const up = tripNow("copper", "W").delay, home = tripNow("copper", "E").delay, prof = dayProfile(iso);
  const shutW = closedFor("copper", "W"), shutE = closedFor("copper", "E"), canyon = !!((D.roads || {}).canyon || {}).closed || legShut("canyon", "golden>floyd", "W").length > 0;
  const tags = info.tags || [], texas = tags.some(t => /Texas/.test(t));
  const easeAfter = (byHour, from, lim) => Object.keys(byHour).map(Number).filter(h => h > from && byHour[h] < lim)[0];
  // The hours ahead to Copper from the nowcast (today's road, fading toward typical), the same numbers the planner draws.
  const ahead = d => Object.fromEntries(hourly("copper", iso, d, hour).vals.map((x, h) => [h, x]).filter(([h]) => h > hour));
  const out = (level, line, why) => ({ level, line, why, top, prof });
  const first = wayFor("copper", morning ? "W" : "E"), det = first && !first.alt ? first : null;
  if (det) { const u = reopens(det.list); return out("a", "Detour at Floyd Hill.", `I-70 ${morning ? "westbound" : "eastbound"} is closed for roadwork${u ? ` until ${fmtTime(u)}` : ""}, not a crash or storm. US 40 around it adds about ${Math.round(det.extra_min)} minutes.`); }
  const way = wayFor("copper", morning ? "W" : "E");
  if (way && way.alt) { const d = morning ? "W" : "E", t = tripNow("copper", d), x = sensorsDisagree(way.list, d);
    return out("a", `Take ${way.via}.`, `${altWhy(way, d)} ${morning ? "Copper" : "Home from Copper"} is ${hm(t.minutes)} that way, ${plusMin(t.delay)} min over a clear ${way.usual}.${x ? " " + x : ""}`); }
  // Scheduled roadwork reads as roadwork, not as a crash or storm.
  const sched = morning ? shutW : shutE;
  if (planned(sched) && !(morning && canyon)) { const u = reopens(sched), way = morning ? "westbound" : "eastbound";
    return out("r", `${way.replace(/^./, c => c.toUpperCase())} is closed for roadwork.`, `Scheduled I-70 work, not a crash or storm${u ? `, due to reopen ${fmtTime(u)}` : ""}. Check COtrip for the detour before you leave.`); }
  if (morning && shutW.length && canyon) return out("r", "Keep your ass at home.", "I-70 westbound is closed and so is Clear Creek Canyon. There's no way up right now.");
  if (morning && shutW.length) return out("r", "The way up is closed.", `${closedLine(shutW)} None of the roads timed here get around it.`);
  if (!morning && busy && shutE.length) return out("r", "Order another round.", "I-70 eastbound is closed. Nobody's getting back to Denver for a while.");
  if (morning && up >= 40) return out("r", `Keep your ass at home until traffic breaks around ${clock(Math.max(hour + 2, easeAfter(ahead("W"), hour, 10) || 12))}.`, `I-70 westbound is already ${Math.round(up)} minutes slow to Copper.`);
  if (!morning && busy && home >= 30) return out("a", `Après until ${clock(easeAfter(ahead("E"), hour, 15) || 21)} or sit in it.`, `I-70 eastbound is ${Math.round(home)} minutes slow and should loosen up around then.`);
  if (morning && up >= 20) return out("a", "Go now or go after lunch.", `I-70 westbound is ${Math.round(up)} minutes slow and it's still building.`);
  const snowyRoads = tractionFor(top.k).length > 0;
  if (top.s.new24 >= 6 && snowyRoads) return out("g", "Powder day. Drive like your skis depend on it.", `${top.s.new24}" new at ${MTS[top.k].name}, but the roads are snowy.`);
  if (top.s.new24 >= 6) return out("g", "Clear roads, deep snow. Full send.", `${top.s.new24}" new at ${MTS[top.k].name} and I-70 is moving.`);
  if (top.s.fc24 >= 6) return out("a", "It's about to dump. Plan to leave early.", `${top.s.fc24}" forecast at ${MTS[top.k].name} in the next 24 hours.`);
  if (morning && offDay && hour >= 7 && up < 12) return out("g", "Roads are empty. Go now.", tags.join(". "));
  if (morning && offDay) return out("a", prof.leave === "No rush going up" ? "Everybody's off, but the roads should be fine." : `${texas ? "Half of Texas is on I-70" : "Everybody's off this week"}. ${prof.leave} or keep your ass at home.`, tags.join(". "));
  if (!busy && top.s.new24 >= 3) return out("g", "Fresh snow on a weekday. Call in sick.", `${top.s.new24}" new at ${MTS[top.k].name} and nobody else is up there.`);
  if (!busy) return out("g", "Empty roads, empty lifts.", "A regular weekday. Nothing to fight through.");
  return out("g", top.s.new24 >= 1 ? "Roads are fine. Go get it." : "Clear roads, old snow. Groomer day.", `${MTS[top.k].name} is the pick.` + (morning ? ` ${prof.leave === "No rush going up" ? "No rush heading up." : prof.leave + " to beat the usual rush."}` : ""));
}

// ---- Week: score each mountain each day ---------------------------------------------------------------------
function weekDays() { const o = D.outlook || {}, { iso, hour } = nowParts(); return (o.days || []).filter(d => d > iso || (d === iso && hour < S.flip)).slice(0, 7); }
function dayScore(k, iso) {
  const days = ((D.outlook || {}).resorts || {})[k] || [], i = days.findIndex(d => d.date === iso), d = days[i], prev = days[i - 1];
  if (!d) return null;
  const before = prev ? prev.snow || 0 : snowOf(k).new24, during = d.snow || 0, fresh = before + 0.5 * during, prof = dayProfile(iso, k);
  const drivePeak = prof.upPeak;
  const f = { snow: Math.min(40, fresh >= 1 ? 6 * fresh : 0), drive: -Math.min(15, drivePeak * 0.5), wind: -Math.min(20, Math.max(0, (d.gust || 0) - 35)),
    roads: -(before + during >= 6 ? 6 : before + during >= 3 ? 3 : 0), closure: 0, crowd: -(crowdEst(iso) - 1) * 3 };
  const score = Math.max(0, Math.min(100, Math.round(50 + Object.values(f).reduce((a, b) => a + b, 0))));
  const src = prev && before > during ? prev : d;
  return { k, iso, score, f, snow: before + during, during, before, gust: d.gust, lo: src.lo, hi: src.hi, mid: src.snow, rangeDay: src.date, n: src.n, agree: d.n >= 3 && d.hi - d.lo <= Math.max(2, 0.6 * (d.snow || 0)), drivePeak, tmin: d.tmin, tmax: d.tmax };
}
// Crowd forecast until the crowd log has a season: an estimate from how busy the drive up is expected to be.
const crowdEst = iso => { const p = dayProfile(iso).upPeak; return Math.min(4, 1 + (p >= 8) + (p >= 18) + (p >= 28)); };

// ---- Collapsible modules ------------------------------------------------------------------------------------
// Text of an HTML snippet, so the phone header can skip a right-hand label that only repeats the summary.
const plain = h => String(h || "").replace(/<[^>]*>/g, "").replace(/&amp;/g, "&").replace(/\s+/g, " ").trim();
function mod(id, title, summary, body, opts = {}) {
  const closed = UI.closed.has(id);
  const head = opts.call
    ? `<button class="mhead" data-tog="${id}" aria-expanded="${!closed}"><span class="ttl" style="display:flex;flex-direction:column;gap:10px">${opts.kick}${title}</span><span class="pip k"></span></button>`
    : isPhone() ? `<button class="mhead" data-tog="${id}" aria-expanded="${!closed}"><span class="ttl"><span class="sg" style="display:block;font-size:20px;font-weight:600">${title}</span>${summary ? `<span class="sum">${summary}</span>` : ""}</span>${opts.right && plain(opts.right) !== plain(summary) ? opts.right : ""}<span class="pip"></span></button>`
    : `<div class="mhead" style="align-items:center"><span class="ttl"><span class="sg" style="display:block;font-size:20px;font-weight:600">${title}</span></span>${opts.right || ""}</div>`;
  return `<section class="card${opts.cls ? " " + opts.cls : ""}${closed ? " closed" : ""}" id="m-${id}" aria-label="${esc(opts.label || id)}">${head}<div class="mbody">${body}</div></section>`;
}

// ---- Bars --------------------------------------------------------------------------------------------------
function barsHTML(vals, { H = 90, base = 90, nowH = -1, sel = -1, logged = () => false, scale = null, ticks, closed = () => false, seen = () => false, around = () => null, key = "h" } = {}) {
  scale = scale || Math.min(60, Math.max(15, Math.ceil(Math.max(0, ...vals.filter(v => v != null), ...vals.map((v, h) => (around(h) || {}).a || 0)) * 1.2 / 15) * 15));
  const cells = vals.map((v, h) => { const w = closed(h) && around(h);
    // Closed, with the way around timed: still striped red, but as tall as that drive.
    if (w) return `<i data-${key}="${h}" class="stripe" style="height:${Math.max(6, Math.min(H - 20, Math.round(w.a / scale * (H - 20))))}px;color:${TONE.r};${h === sel ? "outline:2px solid #0E1A24;outline-offset:1px;" : ""}" title="${clock(h)}: closed (COtrip), +${Math.round(w.a)} min by ${w.av}"></i>`;
    if (closed(h) && seen(h)) return `<i data-${key}="${h}" class="stripe" style="height:${H - 26}px;color:${TONE.a}" title="${clock(h)}: COtrip listed it closed, but TomTom saw traffic moving through${v != null ? ` (+${Math.round(v)} min)` : ""}"></i>`;
    if (closed(h)) return `<i data-${key}="${h}" class="stripe" style="height:${H - 26}px;color:${TONE.r}" title="${clock(h)}: closed (COtrip)${v != null ? `, +${Math.round(v)} min on the open stretches` : ""}"></i>`;
    if (v == null) return `<i style="height:2px;background:#CBD3DB" title="${clock(h)}: no data"></i>`;
    const t = tone(v / base), lg = logged(h); const ht = Math.max(3, Math.min(H - 20, Math.round(v / scale * (H - 20))));
    return `<i data-${key}="${h}" class="${lg ? "" : "hatch"}" style="height:${ht}px;background:${TONE[t]};color:${TONE[t]};${h === sel ? "outline:2px solid #0E1A24;outline-offset:1px;" : ""}" title="${clock(h)}: +${Math.round(v)} min${lg ? " (logged)" : " (forecast)"}"></i>`; }).join("");
  const now = nowH >= 0 ? `<span class="nowline" style="left:${(nowH + 0.5) / 24 * 100}%"></span><span class="nowtag" style="left:${(nowH + 0.5) / 24 * 100}%">Now</span>` : "";
  const ax = `<div class="axis" style="margin-top:6px"><span style="left:0">12a</span><span style="left:25%">6a</span><span style="left:50%">12p</span><span style="left:75%">6p</span><span style="left:100%">12a</span>${ticks || ""}</div>`;
  return `<div style="display:grid;grid-template-columns:30px minmax(0,1fr);column-gap:8px"><div style="height:${H - 20}px;margin-top:20px;display:flex;flex-direction:column;justify-content:space-between;font-size:12px;color:#4B5966;text-align:right"><span>+${scale}</span><span>+${scale / 2}</span><span>0</span></div><div><div class="bars" style="--bh:${H - 20}px;height:${H}px;padding-top:20px;background-image:linear-gradient(#E6EAEE 1px,transparent 1px);background-size:100% ${(H - 20) / 2}px;background-position:0 20px">${cells}${now}</div>${ax}</div></div>`;
}

// ---- Map details: one card for every road, stop and closure sign, the same words on both maps ------------------
// COtrip is the authority on closures. Each line-map stretch is matched to COtrip by road and milepost, or by place
// where mileposts don't fit (6th Ave and the Eldora roads, as on the classic page): [road, mp from, mp to, lon/lat box].
const SEG_EV = {
  "canyon|coors>i25i70": [["I25", 212, 215]], "sixth|coors>i25": [["I25", 209, 213]],
  "sixth|i25>us6": [["US6", 0, 0, [-105.17, -104.99, 39.70, 39.77]]], "sixth|us6>golden": [["US6", 0, 0, [-105.26, -105.15, 39.70, 39.77]]],
  "canyon|x261>golden": [["CO58", 0, 99]], "canyon|golden>floyd": [["US6", 257.1, 271.5]],
  "berthoud|empire>winterpark": [["US40", 231.5, 258.5]],
  "pass|x216>abasin": [["US6", 221, 229.9]], "pass|abasin>keystone": [["US6", 216, 221]], "dillon|silverthorne>keystone": [["US6", 208.7, 216]],
  "eldora_boulder|i25i70>boulder": [["US36", 36, 60]], "eldora_boulder|boulder>nederland": [["CO119", 0, 0, [-105.53, -105.27, 39.95, 40.04]]],
  "eldora_coal|golden>coal": [["CO93", 0, 0, [-105.26, -105.19, 39.74, 39.92]]], "eldora_coal|coal>nederland": [["CO72", 0, 0, [-105.53, -105.15, 39.80, 39.99]]],
  "eldora_119|golden>blackhawk": [["US6", 0, 0, [-105.40, -105.19, 39.70, 39.80]], ["CO119", 0, 0, [-105.53, -105.39, 39.74, 39.80]]],
  "eldora_119|blackhawk>nederland": [["CO119", 0, 0, [-105.53, -105.39, 39.80, 39.95]], ["CO72", 0, 0, [-105.53, -105.39, 39.80, 39.99]]],
};
const I70_MP = { i25_golden: [266, 276], golden_us6: [260, 266], us6_floyd: [244, 260], floyd_idaho: [240, 244], idaho_empire: [232, 240], empire_georgetown: [228, 232], georgetown_216: [216, 228], x216_silverthorne: [205, 216], silverthorne_copper: [195, 205] };
// A closure or law counts for a direction when its title names that direction, both, or neither.
const evDirOK = (e, dir) => { const t = e.title || ""; return /both directions/i.test(t) || !/westbound|eastbound/i.test(t) || (dir === "W" ? /westbound/i : /eastbound/i).test(t); };
const i70Dir = (e, dir) => (dir === "W" ? /westbound|both/i : /eastbound|both/i).test(e.title || "");
const evOn = (e, m) => m.some(([rt, a, b, box]) => EV_ROUTE(e.route) === rt && (box ? e.lat != null && +e.lon >= box[0] && +e.lon <= box[1] && +e.lat >= box[2] && +e.lat <= box[3] : overlaps(num(e.mp_start), num(e.mp_end), a, b)));
const segShut = (rk, key, dir) => { const m = SEG_EV[rk + "|" + key]; return m ? closures().filter(e => evDirOK(e, dir) && evOn(e, m)) : []; };
// I-70 closures under way only in the direction not being shown. They must not drop off the page with the toggle.
const otherShut = dir => closures().filter(e => EV_ROUTE(e.route) === "I70" && !i70Dir(e, dir) && i70Dir(e, dir === "W" ? "E" : "W") && overlaps(num(e.mp_start), num(e.mp_end), 195, 276));
const otherBanner = dir => { const l = otherShut(dir); return l.length ? `<div role="status" style="padding:12px 14px;border-radius:10px;background:${planned(l) ? "#FFF1E3;border:1px solid #F2C79A;color:#7A3D00" : "#FDECEC;border:1px solid #F0B4B4;color:#8A1C1C"};font-size:14px"><b>Closed now ${dir === "W" ? "heading home" : "going up"}:</b> ${esc(closedLine(l))} ${dir === "W" ? "Westbound" : "Eastbound"} is not closed there.${(w => w && w.alt ? " " + esc(altLine(w, "copper", other(dir))) : "")(wayFor("copper", other(dir)))}</div>` : ""; };
const i70Shut = (key, dir) => closures().filter(e => EV_ROUTE(e.route) === "I70" && i70Dir(e, dir) && overlaps(num(e.mp_start), num(e.mp_end), ...I70_MP[key]));
const lawsOn = (m, dir) => (D.events || []).filter(e => started(e) && e.class === "chainLaws" && !/commercial/i.test(e.title || "") && evDirOK(e, dir) && evOn(e, m));
const surfOn = m => [...new Set((D.conditions || []).filter(c => m.some(([rt, a, b, box]) => !box && EV_ROUTE(c.route) === rt && overlaps(num(c.mp_start), num(c.mp_end), a, b)))
  .flatMap(c => String(c.condition || "").split(/[;,]/).map(s => s.replace(/^\s*\d+[a-z]?(?:-\d+[a-z]?)?\s*-?\s*/i, "").trim().toLowerCase())).filter(s => s && s !== "dry"))].slice(0, 4);
const mins = m => m == null ? "" : m < 59.5 ? `${Math.max(1, Math.round(m))} min` : hm(m);
const dirWord = dir => dir === "W" ? "westbound" : "eastbound";
const NODE_NAME = { "1200,420": "Coors Field", "1200,340": "I-25 and I-70", "1080,340": "Golden freeway, exit 265", "980,420": "US 6, exit 260", "980,340": "Golden",
  "1130,420": "I-25 and 6th Ave", "980,250": "CO 93 and Coal Creek", "900,300": "Black Hawk", "860,420": "Floyd Hill, exit 244", "760,420": "Idaho Springs", "650,420": "Empire, exit 232",
  "560,420": "Georgetown", "420,420": "Exit 216, Loveland Pass", "180,420": "Silverthorne, exit 205", "1200,140": "Boulder", "800,140": "Nederland", "60,420": "Copper",
  "650,290": "Winter Park", "330,340": "A-Basin", "740,140": "Eldora", "260,520": "Keystone" };
// Junctions off I-70: the TomTom route that reaches them from Coors Field, the node in its stretch names, and how it gets there.
const NODE_ROUTE = { "980,340": ["sixth", "golden", "6th Ave"], "1130,420": ["sixth", "i25", "I-25"], "900,300": ["eldora_119", "blackhawk", "Golden and Clear Creek Canyon"],
  "800,140": ["eldora_boulder", "nederland", "US 36 and Boulder Canyon"], "1200,140": ["eldora_boulder", "boulder", "US 36"], "980,250": ["eldora_coal", "coal", "I-70, Golden and CO 93"] };
const STOP_DEST = { "60,420": "copper", "650,290": "winterpark", "330,340": "abasin", "740,140": "eldora" };

// The info for one card. A stretch: what it takes now, versus an empty road, the other way, and what COtrip says.
function stretchTip(name, dir, now, other, src, m, shut) {
  return { name, sub: `${dirWord(dir)[0].toUpperCase() + dirWord(dir).slice(1)}, ${src}`, now, other, shut, laws: m ? lawsOn(m, dir) : [], surf: m ? surfOn(m) : [] };
}
function i70Tip(key, name, dir) {
  const b = band(key, dir), o = band(key, dir === "W" ? "E" : "W"), m = [["I70", ...I70_MP[key]]];
  const at = (D.i70_stretches || {}).at;
  const t = stretchTip(name.replace(/^I-70, /, "I-70, "), dir, b ? { min: (b.norm_min || 0) + (b.delay_min || 0), free: b.norm_min, delay: b.delay_min || 0 } : null,
    o ? (o.delay_min || 0) : null, `CDOT sensors${at ? ", " + fmtTime(at) : ""}`, m, i70Shut(key, dir));
  if (!b && at && bandAny(key, dir)) t.note = `No CDOT reading since ${fmtTime(at)}.`;
  return t;
}
function altTip(rk, key, name, dir) {
  const r = (D.roads || {})[rk] || {}, own = segOf(rk, key, dir), s = own || (rk.startsWith("eldora") ? segOf(rk, key, "W") : null), o = segOf(rk, key, dir === "W" ? "E" : "W");
  const at = s ? (s.est ? s.at : (own ? r[dir] : r.W).at) : [segAt(rk, dir), segAt(rk, "W")].filter(Boolean).sort().pop(), shut = segShut(rk, key, dir);
  const t = stretchTip(name, dir, s ? { min: s.minutes, free: s.free_min, delay: s.delay_min || 0 } : null, o ? (o.delay_min || 0) : null,
    `${s && s.est ? "TomTom flow estimate" : "TomTom"}${at ? ", " + fmtTime(at) : ""}`, SEG_EV[rk + "|" + key], shut);
  if (r.closed && !shut.length) t.shutNote = "TomTom finds no way through. COtrip lists no closure, so check before going.";
  if (!s && at) t.note = `No TomTom reading since ${fmtTime(at)}. Side roads are timed ${ttHours()}.`;
  else if (s && s.est) { const last = segAt(rk, dir); t.note = `Estimated from TomTom's live flow data${last ? `; last timed ${fmtTime(last)}` : ""}. Timed readings run ${ttHours()}.`; }
  else if (rk.startsWith("eldora") && s && !own) t.note = "Eldora is timed in the ski direction only.";
  const km = tileShut(key, dir);
  if (km) t.tileNote = shut.length ? `TomTom's flow data shows it closed too (${km.toFixed(1)} km).` : `TomTom's flow data shows ${km.toFixed(1)} km closed. COtrip lists no closure, so check before going.`;
  return t;
}
// The stretches on a trip, from Coors Field out: [name, now, free, delay].
const SEG_NAME = { "i25i70>x261": "I-70, I-25 to the Golden freeway", "x261>us6": "I-70, exit 265 to US 6", "us6>floyd": "I-70, US 6 to Floyd Hill", golden_us6: "I-70, exit 265 to US 6" };
function tripParts(k, dir) {
  const M = MTS[k], out = [], nm = key => ((MAP.alts.find(a => a[6] === key) || [])[4]) || key;
  const w = wayFor(k, dir), alt = w && w.alt ? w : null, swap = at => alt && alt.swaps.find(x => x.at === at);
  const legPart = x => [SEG_NAME[x.key] || nm(x.key), x.minutes, x.free_min, x.delay_min || 0, x.stale && x.at, x.est && x.at, x.key];
  if (M.eldora && alt) return alt.got.map(legPart);
  if (M.eldora) { const [r] = eldoraRead(dir); (r && r.segs || []).forEach(s => out.push([nm(s.key), s.minutes, s.free_min, s.delay_min || 0])); return out; }
  const east = swap("east"), tun = swap("tunnel");
  if (east) out.push(...east.got.map(legPart));
  if (!east) out.push(...headParts(dir).map(x => [x.name, x.minutes, x.free_min, x.delay_min || 0, x.stale && x.at, x.est && x.at, x.key]));
  const kv = viaKeystone(k, dir, alt && alt.skip);
  BAND_KEYS.slice(MAIN_FROM, kv ? ABASIN_ALT.bands : M.bands).forEach(b => { if (east && east.bands.includes(b)) return; if (tun && b === "x216_silverthorne") { out.push(...tun.got.map(legPart)); return; } const x = band(b, dir); if (x) out.push([MAP.i70.find(p => p[5] === b)[4].replace(/^I-70, /, "I-70 "), (x.norm_min || 0) + (x.delay_min || 0), x.norm_min, x.delay_min || 0]); });
  if (kv) { keystoneSegs(dir).forEach(([rk, key, d]) => { const s = segOf(rk, key, d) || asEmpty(segAny(rk, key, d)); if (s) out.push([key === "abasin>keystone" ? (dir === "W" ? "US 6, Keystone to A-Basin" : "US 6, A-Basin to Keystone") : nm(key), s.minutes, s.free_min, s.delay_min || 0, s.stale && segAt(rk, d), s.est && s.at, key]); }); return out; }
  if (M.seg) { const s = segOf(M.seg[0], M.seg[1], dir) || asEmpty(segAny(M.seg[0], M.seg[1], dir)); if (s) out.push([nm(M.seg[1]), s.minutes, s.free_min, s.delay_min || 0, s.stale && segAt(M.seg[0], dir), s.est && s.at, M.seg[1]]); }
  return out;
}
function destTip(k, dir) {
  const t = tripNow(k, dir), shut = closedFor(k, dir), parts = tripParts(k, dir);
  const det = t.detour, alt = t.alt;
  const slow = parts.filter(p => p[3] >= 1).sort((a, b) => b[3] - a[3]).slice(0, 2);
  return { name: MTS[k].name, sub: `${dir === "W" ? "From Coors Field" : "Back to Coors Field"}, ${alt ? `via ${alt.via}` : t.via ? `via ${t.via} (Loveland Pass closed)` : MTS[k].way}`, shut,
    now: t.nodata ? null : { min: t.minutes, free: t.minutes - t.delay, delay: t.delay }, laws: tractionFor(k), surf: roadCond(k) && roadCond(k) !== "Dry" ? [roadCond(k).toLowerCase()] : [],
    slow: slow.map(p => `${p[0]} ${plusMin(p[3])}`), note: [det && detourLine(det) + ".", alt && `${altLine(alt, k, dir)} ${altWhy(alt, dir)} ${sensorsDisagree(alt.list, dir)}`, destNote(k, dir, parts)].filter(Boolean).join(" ") };
}
// What the card should say about readings it couldn't use: Eldora's drive up standing in for the drive home, or side roads
// with no reading since the evening (counted as an empty road).
function destNote(k, dir, parts) {
  if (MTS[k].eldora) { const [r, d] = eldoraRead(dir); if (!r) { const at = [segAt("eldora_boulder", dir), segAt("eldora_boulder", "W")].filter(Boolean).sort().pop(); return at ? `No TomTom reading since ${fmtTime(at)}. Side roads are timed ${ttHours()}.` : ""; }
    return d !== dir ? "Eldora is timed in the ski direction only; this is the drive up." : ""; }
  const old = parts.filter(p => p[4]), at = old.map(p => p[4]).sort().pop(), est = parts.filter(p => p[5]);
  const tshut = parts.filter(p => p[6] && tileShut(p[6], dir)).map(p => p[0]);
  return [old.length ? `No TomTom reading on ${old.map(p => p[0]).join(" or ")} since ${fmtTime(at)}, so ${old.length > 1 ? "they count" : "it counts"} as an empty road. Side roads are timed ${ttHours()}.` : "",
    est.length ? `${est.map(p => p[0]).join(" and ")} ${est.length > 1 ? "are" : "is"} estimated from TomTom's flow data (${fmtTime(est[0][5])}); timed readings run ${ttHours()}.` : "",
    tshut.length && !closedFor(k, dir).length ? `TomTom's flow data shows part of ${tshut.join(" and ")} closed. COtrip lists no closure on this way, so check before going.` : ""].filter(Boolean).join(" ");
}
// A stop on I-70: the drive from Coors Field to it (going up) or from it to Coors Field (going home).
function stopTip(x, y, dir) {
  const id = `${x},${y}`, name = NODE_NAME[id] || "Junction";
  if (STOP_DEST[id]) return destTip(STOP_DEST[id], dir);
  if (id === "1200,420") return { name, sub: "Every trip starts and ends here" };
  const i = id === "1200,340" ? -1 : MAP.i70.findIndex(p => Math.min(p[0], p[2]) === x && (p[0] < p[2] ? p[1] : p[3]) === y);
  if (i < 0 && id !== "1200,340") {
    const nr = NODE_ROUTE[id], r = nr && (D.roads || {})[nr[0]]; if (!r) return { name };
    const wSegs = (r.W || {}).segs || [], upTo = wSegs.findIndex(s => s.key.endsWith(">" + nr[1])); if (upTo < 0) return { name };
    const keys = new Set(wSegs.slice(0, upTo + 1).map(s => s.key)), useDir = (r[dir] || {}).segs && fresh((r[dir] || {}).at) ? dir : "W", segs = ((r[useDir] || {}).segs || []).filter(s => keys.has(s.key));
    if (!fresh((r[dir] || {}).at)) { const ts = [...keys].map(key => tileOf(nr[0], key, dir));
      if (ts.every(Boolean)) { const m = ts.reduce((a, s) => a + s.minutes, 0), f = ts.reduce((a, s) => a + s.free_min, 0);
        return { name, sub: `${dir === "W" ? "From" : "To"} Coors Field by ${nr[2]}, TomTom flow estimate, ${fmtTime(ts[0].at)}`, now: { min: m, free: f, delay: Math.max(0, m - f) }, note: `Estimated from TomTom's live flow data. Timed readings run ${ttHours()}.` }; } }
    if (!fresh((r[useDir] || {}).at)) { const at = [(r[dir] || {}).at, (r.W || {}).at].filter(Boolean).sort().pop();
      return { name, sub: `${dir === "W" ? "From" : "To"} Coors Field by ${nr[2]}`, now: null, note: at ? `No TomTom reading since ${fmtTime(at)}. Side roads are timed ${ttHours()}.` : "" }; }
    if (segs.length < keys.size) return { name, sub: `${dir === "W" ? "From" : "To"} Coors Field by ${nr[2]}`, now: null };
    const m = segs.reduce((a, s) => a + s.minutes, 0), f = segs.reduce((a, s) => a + (s.free_min || s.minutes), 0);
    return { name, sub: `${useDir === "W" ? "From" : "To"} Coors Field by ${nr[2]}`, now: { min: m, free: f, delay: Math.max(0, m - f) }, note: useDir !== dir ? "Timed in the ski direction only; this is the drive up." : "" };
  }
  // Exit 260 and everything west of it: 6th Ave, then I-70 (Ian's way). The I-25 and I-70 junction and exit 265 are
  // only on I-25 direct, so they're timed that way.
  const six = i >= MAIN_FROM - 1;
  let min = 0, free = 0, have = 0;
  if (six) headParts(dir).forEach(x => { min += x.minutes; free += x.free_min || x.minutes; have += x.stale ? 0 : 1; });
  else { const st = stubOrEmpty(dir); if (st) { min += st.minutes; free += st.free_min || st.minutes; have += st.stale ? 0 : 1; } }
  MAP.i70.slice(six ? MAIN_FROM : 0, i + 1).forEach(p => { const b = band(p[5], dir); if (b) { min += (b.norm_min || 0) + (b.delay_min || 0); free += b.norm_min || 0; have++; } });
  const by = six ? "6th Ave and I-70" : "I-25 and I-70";
  return { name, sub: dir === "W" ? `From Coors Field by ${by}` : `To Coors Field by ${by}`, now: have ? { min, free, delay: Math.max(0, min - free) } : null };
}
function signTip(list, dir) {
  const ways = [...new Set(list.map(e => String(e.title || "").split(":")[0].trim()))];
  return { name: `${ways.join(" and ")} closed ${causeWords(list)}`, sub: "COtrip", shut: list, signOnly: true };
}
// One card, as HTML. The same for the line map and the real map.
function tipHTML(t) {
  const out = [`<div class="mt-h">${esc(t.name)}</div>`];
  if (t.sub) out.push(`<div class="mt-s">${esc(t.sub)}</div>`);
  const shut = t.shut || [];
  if (shut.length) {
    out.push(`<div class="mt-big" style="color:${TONE_T.r}">Closed</div><div class="mt-s">${esc(shutShort(shut).replace(/^./, c => c.toUpperCase()))}</div>`);
    shut.slice(0, 3).forEach(e => out.push(`<div class="mt-l"><span class="mt-d" style="background:${signColor([e])}"></span><span>${esc(String(e.title || "").replace(/^[^:]*:\s*/, ""))}${num(e.mp_start) != null ? ` Milepost ${Math.round(num(e.mp_start))}${num(e.mp_end) && Math.round(num(e.mp_end)) !== Math.round(num(e.mp_start)) ? " to " + Math.round(num(e.mp_end)) : ""}.` : ""}${e.began ? ` Since ${esc(fmtTime(e.began))}.` : ""}</span></div>`));
    if (shut.length > 3) out.push(`<div class="mt-s">+${shut.length - 3} more</div>`);
  } else if (t.now) {
    const p = t.now.free ? t.now.delay / t.now.free : 0, c = TONE_T[tone(p)];
    out.push(`<div class="mt-big">${mins(t.now.min)} <span style="color:${c}">${t.now.delay < 1 ? "normal" : plusMin(t.now.delay) + " min"}</span></div>`);
    const bits = [];
    if (t.now.free != null && t.now.delay >= 1) bits.push(`${mins(t.now.free)} on an empty road, ${Math.round(p * 100)}% slower`);
    if (t.other != null) bits.push(`other way ${t.other < 1 ? "normal" : plusMin(t.other) + " min"}`);
    if (bits.length) out.push(`<div class="mt-s">${esc(bits.join(", ").replace(/^./, c => c.toUpperCase()))}</div>`);
  } else if (!t.signOnly && t.now !== undefined) out.push(`<div class="mt-s">No reading right now</div>`);
  if (t.slow && t.slow.length && !shut.length) out.push(`<div class="mt-l"><span class="mt-d" style="background:${TONE.a}"></span><span>Slowest: ${esc(t.slow.join(", "))}</span></div>`);
  if (t.shutNote) out.push(`<div class="mt-l"><span class="mt-d" style="background:${TONE.a}"></span><span>${esc(t.shutNote)}</span></div>`);
  if (t.tileNote) out.push(`<div class="mt-l"><span class="mt-d" style="background:${shut.length ? TONE.r : TONE.a}"></span><span>${esc(t.tileNote)}</span></div>`);
  if (t.laws && t.laws.length) out.push(`<div class="mt-l"><span class="mt-d" style="background:${TONE.a}"></span><span>Traction law${t.laws.length > 1 ? "s" : ""} in effect (COtrip)</span></div>`);
  if (t.surf && t.surf.length) out.push(`<div class="mt-l"><span class="mt-d" style="background:#1F5FA8"></span><span>Road: ${esc(t.surf.join(", "))} (CDOT)</span></div>`);
  if (t.note) out.push(`<div class="mt-s">${esc(t.note)}</div>`);
  return out.join("");
}

// The floating card. A mouse shows it on hover; a tap pins it until the next tap.
let MTIPS = [], MT_PIN = null;
function mtipEl() { let e = $("mtip"); if (!e) { e = document.createElement("div"); e.id = "mtip"; e.setAttribute("role", "tooltip"); document.body.append(e); } return e; }
function placeTip(e, x, y, above) {
  const w = e.offsetWidth, h = e.offsetHeight, pad = 8;
  let l = above ? x - w / 2 : x + 14, tp = above ? y - h - 14 : y + 14;
  if (l + w > innerWidth - pad) l = above ? innerWidth - pad - w : x - w - 14; if (l < pad) l = pad;
  if (tp + h > innerHeight - pad) tp = y - h - 14; if (tp < pad) tp = above ? y + 18 : pad;
  e.style.left = Math.round(l) + "px"; e.style.top = Math.round(tp) + "px";
}
function lightTip(i) { document.querySelectorAll(".lmap .hl").forEach(x => x.classList.remove("hl")); if (i != null) document.querySelectorAll(`.lmap [data-mv="${i}"]`).forEach(x => x.classList.add("hl")); }
function showTip(i, x, y, pin) {
  const t = MTIPS[i]; if (!t) return hideTip(true); const e = mtipEl();
  if (e.dataset.i !== String(i)) { e.innerHTML = tipHTML(t); e.dataset.i = i; }
  e.style.display = "block"; placeTip(e, x, y, pin); lightTip(i); MT_PIN = pin ? i : null;
}
function hideTip(force) { if (MT_PIN != null && !force) return; const e = $("mtip"); if (e) { e.style.display = "none"; e.dataset.i = ""; } lightTip(null); MT_PIN = null; }
document.addEventListener("pointermove", ev => { if (ev.pointerType !== "mouse" || MT_PIN != null) return; const t = ev.target.closest && ev.target.closest(".lmap [data-mt]"); t ? showTip(+t.dataset.mt, ev.clientX, ev.clientY, false) : hideTip(); });
document.addEventListener("pointerup", ev => {
  if (ev.pointerType === "mouse") return; const t = ev.target.closest && ev.target.closest(".lmap [data-mt]");
  if (t && String(MT_PIN) !== t.dataset.mt) showTip(+t.dataset.mt, ev.clientX, ev.clientY, true); else hideTip(true);
});
addEventListener("scroll", () => hideTip(true), { passive: true });
document.addEventListener("keydown", ev => { if (ev.key === "Escape") hideTip(true); });
document.addEventListener("focusin", ev => { const t = ev.target.closest && ev.target.closest(".lmap [data-mt]"); if (!t) return; const r = t.getBoundingClientRect(); showTip(+t.dataset.mt, r.left + r.width / 2, r.top, true); });
document.addEventListener("focusout", ev => { if (ev.target.closest && ev.target.closest(".lmap [data-mt]")) hideTip(true); });

// ---- The line map ---------------------------------------------------------------------------------------------
function lineMap(phone, dir) {
  const M = MAP, P = new Set(M.primary);
  const tfD = (x, y) => [x, y - 96], tfP = (x, y) => [10 + (y - 110) * 0.70, 40 + (1215 - x) * 0.50];
  const tf = phone ? tfP : tfD, k = phone ? 0.9 : 1, W = phone ? 340 : 1300, H = phone ? 672 : 480;
  // Every road, stop and sign gets a card (tipHTML); a wide invisible stroke on top makes the thin lines easy to hit.
  const tips = []; MTIPS = tips; hideTip(true); const tipOf = t => (tips.push(t), tips.length - 1);
  const segTone = (rk, key) => { if (((D.roads || {})[rk] || {}).closed || segShut(rk, key, dir).length) return "r"; const s = segOf(rk, key, dir) || (rk.startsWith("eldora") ? segOf(rk, key, "W") : null);
    if (!s) return "n"; return tone((s.delay_min || 0) / Math.max(1, s.free_min || 1)); };
  const bandTone = key => { const b = band(key, dir); return b ? tone(b.pct) : "n"; };
  const out = [`<svg class="lmap" viewBox="0 0 ${W} ${H}" width="100%" role="group" aria-label="Line map of every route from Coors Field, ${dir === "W" ? "westbound" : "eastbound"}. Hover or tap a road for details." style="display:block"><g fill="none" stroke-linecap="round" stroke-linejoin="round">`];
  const hits = [], seen = {};
  const path = (x1, y1, x2, y2, t, w, tipKey, tip, est) => { const a = tf(x1, y1), b = tf(x2, y2), d = `M${a[0].toFixed(1)} ${a[1].toFixed(1)}L${b[0].toFixed(1)} ${b[1].toFixed(1)}`;
    const i = tipKey in seen ? seen[tipKey] : (seen[tipKey] = tipOf(tip()));
    out.push(`<path d="${d}" stroke="${TONE[t]}" stroke-width="${(t === "n" ? Math.min(w, 5) : w) * k}"${t === "n" ? ` stroke-dasharray="${(6 * k).toFixed(1)} ${(7 * k).toFixed(1)}" stroke-linecap="butt"` : ""}${est && t !== "n" ? ` stroke-opacity="${TILE_FADE}"` : ""} data-mv="${i}"></path>`);
    hits.push(`<path d="${d}" stroke="transparent" stroke-width="${(phone ? 20 : 16).toFixed(0)}" data-mt="${i}" style="cursor:pointer;pointer-events:stroke"></path>`); };
  const segEst = (rk, key) => { const s = segOf(rk, key, dir) || (rk.startsWith("eldora") ? segOf(rk, key, "W") : null); return !!(s && s.est) && !((D.roads || {})[rk] || {}).closed && !segShut(rk, key, dir).length; };
  M.alts.forEach(([x1, y1, x2, y2, name, rk, key]) => path(x1, y1, x2, y2, segTone(rk, key), P.has(name) ? 9 : 5, rk + "|" + key, () => altTip(rk, key, name, dir), segEst(rk, key)));
  M.i70.forEach(([x1, y1, x2, y2, name, key]) => path(x1, y1, x2, y2, i70Shut(key, dir).length ? "r" : bandTone(key), P.has(name) ? 9 : 5, "i70|" + key, () => i70Tip(key, name, dir)));
  out.push(`</g><g fill="none" stroke-linecap="round">${hits.join("")}</g><g fill="#FFFFFF" stroke="#0E1A24">`);
  M.stops.forEach(([x, y, t]) => { const p = tf(x, y), r = (t === 1 ? 8 : t === 2 ? 6 : 3.6) * k, i = tipOf(stopTip(x, y, dir));
    out.push(`<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="${r.toFixed(1)}" stroke-width="${2 * k}" data-mv="${i}"></circle><circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="${Math.max(r + 4, 11).toFixed(1)}" fill="transparent" stroke="none" data-mt="${i}" style="cursor:pointer"></circle>`); });
  out.push(`</g><g style="pointer-events:none">`);
  const fs = { 0: 13, 1: 11.5, 2: 11.5, 3: 11 }, fill = { 0: "#0E1A24", 1: "#4B5966", 2: "#2C3A47", 3: "#4B5966" };
  const COND = "font-family:'IBM Plex Sans Condensed','IBM Plex Sans',sans-serif";
  const txt = (x, y, t, tier, an, rot) => { t = String(t).replace(/ \u00b7 /g, ", "); const X = +(+x).toFixed(1), Y = +(+y).toFixed(1);
    if (tier === 2 && !rot) { const w = 6.4 * t.length + 14, l = an === "start" ? X : an === "middle" ? X - w / 2 : X - w;
      out.push(`<rect x="${l.toFixed(1)}" y="${(Y - 13).toFixed(1)}" width="${w.toFixed(1)}" height="18" rx="4" fill="#EEF1F4"></rect><text x="${(l + 7).toFixed(1)}" y="${Y}" font-size="11.5" font-weight="600" fill="#4B5966" style="${COND}">${esc(t)}</text>`); return; }
    out.push(`<text x="${X}" y="${Y}" text-anchor="${an}" font-size="${phone && tier === 3 ? 11 : fs[tier]}" fill="${fill[tier]}"${tier === 0 ? ' font-weight="600"' : ""}${rot ? ` transform="rotate(-90 ${x} ${y})"` : ""} style="${COND}">${esc(t)}</text>`); };
  if (phone) M.phoneLabels.forEach(([x, y, t, tier, an, rot]) => txt(x, y, t, tier, an, rot));
  else M.labels.forEach(([x, y, t, tier, dx, dy, an]) => { const q = tfD(x + dx, y + dy); txt(q[0], q[1], t, tier, an, 0); });
  out.push(`</g>`);
  // Closure signs where COtrip lists a closure: on I-70 at the closure's milepost, on a side road at its stretch.
  // Signs that would overlap become one sign that lists every closure there.
  const signs = [];
  const addSign = (x, y, list) => { const p = tf(x, y), near = signs.find(s => Math.hypot(s.p[0] - p[0], s.p[1] - p[1]) < 18 * k);
    if (near) list.forEach(e => { if (!near.list.includes(e)) near.list.push(e); }); else signs.push({ p, list: list.slice() }); };
  closures().filter(e => EV_ROUTE(e.route) === "I70" && (i70Dir(e, "W") || i70Dir(e, "E")) && overlaps(num(e.mp_start), num(e.mp_end), 195, 276)).forEach(e => {
    const a = num(e.mp_start), b = num(e.mp_end) == null ? a : num(e.mp_end), mp = Math.max(195, Math.min(276, (Math.max(Math.min(a, b), 195) + Math.min(Math.max(a, b), 276)) / 2));
    const key = BAND_KEYS.find(kk => mp >= I70_MP[kk][0] && mp <= I70_MP[kk][1]), pc = M.i70.find(q => q[5] === key); if (!pc) return;
    const [x1, y1, x2, y2] = pc, wE = x1 < x2, wx = wE ? x1 : x2, wy = wE ? y1 : y2, ex = wE ? x2 : x1, ey = wE ? y2 : y1, f = (mp - I70_MP[key][0]) / (I70_MP[key][1] - I70_MP[key][0]);
    addSign(wx + (ex - wx) * f, wy + (ey - wy) * f, [e]); });
  const altDone = new Set();
  M.alts.forEach(([, , , , , rk, key]) => { const id = rk + "|" + key; if (altDone.has(id)) return; altDone.add(id);
    const list = segShut(rk, key, dir); if (!list.length) return;
    const pc = M.alts.filter(q => q[5] === rk && q[6] === key).sort((a, b) => Math.hypot(b[2] - b[0], b[3] - b[1]) - Math.hypot(a[2] - a[0], a[3] - a[1]))[0];
    addSign((pc[0] + pc[2]) / 2, (pc[1] + pc[3]) / 2, list); });
  signs.forEach(s => { const i = tipOf(signTip(s.list, dir)), r = 9 * k;
    out.push(`<g data-mt="${i}" data-mv="${i}" tabindex="0" role="button" aria-label="${esc(signTip(s.list, dir).name)}" transform="translate(${s.p[0].toFixed(1)} ${s.p[1].toFixed(1)})" style="cursor:pointer;outline:none"><circle r="${(r + 5).toFixed(1)}" fill="transparent"></circle><circle r="${r.toFixed(1)}" fill="${signColor(s.list)}" stroke="#FFFFFF" stroke-width="${(2 * k).toFixed(1)}"></circle><rect x="${(-5 * k).toFixed(1)}" y="${(-1.6 * k).toFixed(1)}" width="${(10 * k).toFixed(1)}" height="${(3.2 * k).toFixed(1)}" rx="1" fill="#FFFFFF"></rect></g>`); });
  const best = dest();
  (phone ? Object.entries(M.phoneDest).map(([kk, p]) => [kk, p[0], p[1]]) : M.dest.map(([kk, x, y]) => [kk, ...tfD(x, y)])).forEach(([kk, cx, cy]) => {
    const t = tripNow(kk, dir), shut = closedFor(kk, dir).length > 0, lab = MTS[kk].name, tm = shut ? "Closed" : hm(t.minutes), wbox = 26 + 7.4 * lab.length + 8 * tm.length, on = kk === best, i = tipOf(destTip(kk, dir));
    out.push(`<g data-mt="${i}" data-mv="${i}" data-dest="${kk}" tabindex="0" role="button" aria-label="${esc(lab)} ${tm}. Make it your destination" style="cursor:pointer;outline:none"><rect x="${(cx - wbox / 2).toFixed(1)}" y="${(cy - 14).toFixed(1)}" width="${wbox.toFixed(1)}" height="28" rx="6" fill="${on ? "#0E1A24" : "#FFFFFF"}" stroke="${on ? "#0E1A24" : "#C5CDD5"}" stroke-width="1"></rect>` +
      `<text x="${(cx - wbox / 2 + 12).toFixed(1)}" y="${(cy + 4.5).toFixed(1)}" font-size="13" font-weight="600" fill="${on ? "#FFFFFF" : "#0E1A24"}" style="pointer-events:none">${esc(lab)} <tspan fill="${on ? "#FFFFFF" : shut ? TONE_T.r : t.nodata ? TONE_T.n : TONE_T[tone(t.pct)]}" font-weight="400">${tm}</tspan></text></g>`);
  });
  out.push(`</svg>`);
  return out.join("");
}

// ---- The real map: the same stretches and the same colors as the line map, on a street map ----------------------
let LMAP = null, LEAFLET = null;
function loadLeaflet() {
  if (LEAFLET) return LEAFLET;
  LEAFLET = new Promise((ok, no) => { const c = document.createElement("link"); c.rel = "stylesheet"; c.href = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.css"; document.head.append(c);
    const s = document.createElement("script"); s.src = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.js"; s.onload = ok; s.onerror = no; document.head.append(s); });
  return LEAFLET;
}
// Only the latest draw goes ahead (two renders close together would both draw into one box, which Leaflet refuses).
let MAPGEN = 0;
async function drawRealMap() {
  const gen = ++MAPGEN, box = $("realmap"); if (LMAP) { LMAP.remove(); LMAP = null; } if (!box) return;
  try { await loadLeaflet(); } catch (e) { if (gen === MAPGEN && $("realmap")) $("realmap").innerHTML = `<p class="small muted" style="padding:16px">The map couldn't load. The line map has the same information.</p>`; return; }
  if (gen !== MAPGEN || !$("realmap")) return;
  if (LMAP) { LMAP.remove(); LMAP = null; }
  { const el = $("realmap"); if (el._leaflet_id) { el._leaflet_id = undefined; el.innerHTML = ""; } }
  const dir = curDir(), G = GEO, touchy = matchMedia("(pointer: coarse)").matches;
  LMAP = L.map("realmap", { scrollWheelZoom: false, dragging: !touchy, tap: false, zoomControl: true, attributionControl: true });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 13, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' }).addTo(LMAP);
  if (touchy) { const c = LMAP.getContainer(); c.addEventListener("touchstart", ev => { ev.touches.length > 1 ? LMAP.dragging.enable() : LMAP.dragging.disable(); }, { passive: true }); }
  const tipOpt = { sticky: true, className: "mtipL", direction: "top", offset: [0, -10] };
  // The colored line, plus a wide invisible one on top that carries the card, so thin roads are easy to hover or tap.
  const line = (pts, t, tip, w, est) => { L.polyline(pts, { color: TONE[t], weight: w, opacity: est && t !== "n" ? TILE_FADE : 0.95, interactive: false }).addTo(LMAP);
    L.polyline(pts, { color: "#000", opacity: 0, weight: 18 }).bindTooltip(tipHTML(tip), tipOpt).on("click", e => e.target.openTooltip(e.latlng)).addTo(LMAP); };
  const altName = key => ((MAP.alts.find(a => a[6] === key) || [])[4]) || key;
  Object.entries(G.alts).forEach(([k, pts]) => { const [rk, key] = k.split("|"); const s = segOf(rk, key, dir) || (rk.startsWith("eldora") ? segOf(rk, key, "W") : null), closed = ((D.roads || {})[rk] || {}).closed || segShut(rk, key, dir).length > 0;
    const t = closed ? "r" : s ? tone((s.delay_min || 0) / Math.max(1, s.free_min || 1)) : "n"; line(pts, t, altTip(rk, key, altName(key), dir), 4, s && s.est && !closed); });
  Object.entries(G.bands).forEach(([key, lines]) => { const b = band(key, dir), sh = i70Shut(key, dir).length > 0, t = sh ? "r" : b ? tone(b.pct) : "n", nm = (MAP.i70.find(p => p[5] === key) || [])[4] || "I-70";
    lines.forEach(pts => line(pts, t, i70Tip(key, nm, dir), 6)); });
  // Closure signs at the spot COtrip gives, for every closure on these roads in this direction.
  const signAt = {};
  closures().filter(e => e.lat != null && e.lon != null && ((EV_ROUTE(e.route) === "I70" && (i70Dir(e, "W") || i70Dir(e, "E")) && overlaps(num(e.mp_start), num(e.mp_end), 195, 276)) ||
    Object.keys(SEG_EV).some(id => evDirOK(e, dir) && evOn(e, SEG_EV[id])))).forEach(e => { const key = (+e.lat).toFixed(3) + "," + (+e.lon).toFixed(3); (signAt[key] = signAt[key] || []).push(e); });
  Object.values(signAt).forEach(list => L.marker([+list[0].lat, +list[0].lon], { zIndexOffset: 1000, keyboard: false, icon: L.divIcon({ className: "", html: `<div class="closeicon" style="background:${signColor(list)}"></div>`, iconSize: [20, 20], iconAnchor: [10, 10] }) })
    .bindTooltip(tipHTML(signTip(list, dir)), { className: "mtipL", direction: "top", offset: [0, -12] }).on("click", e => e.target.openTooltip()).addTo(LMAP));
  const best = dest();
  Object.entries(G.pins).forEach(([k, p]) => { const nm = k === "coors" ? "Coors Field" : MTS[k].name, t = k === "coors" ? null : tripNow(k, dir);
    L.circleMarker(p, { radius: k === "coors" ? 6 : 7, color: k === best ? "#1F5FA8" : "#0E1A24", weight: 2, fillColor: "#F3F5F7", fillOpacity: 1 }).addTo(LMAP)
      .bindTooltip(t ? `${nm} ${closedFor(k, dir).length ? "Closed" : hm(t.minutes)}` : nm, { permanent: true, direction: k === "coors" ? "right" : "top", className: "pinlab" })
      .on("click", () => { if (k !== "coors" && MTS[k]) { setDest(k); render(); } }); });
  LMAP.fitBounds(L.latLngBounds(Object.values(G.pins)).pad(0.06));
}

// ---- Today ---------------------------------------------------------------------------------------------------
// Built from the approved boards (Today, Phone, Today, Desktop). Markup and spacing follow the mockups.
const isPhone = () => matchMedia("(max-width: 899px)").matches;
const curDir = () => UI.dir || (nowParts().hour < S.flip ? "W" : "E");
// Your destination: what you picked this visit, else the page's best pick.
const dest = () => { const R = ranked(); return UI.dest && isOpen(UI.dest) ? UI.dest : (R[0] || {}).k || "copper"; };
// One active mountain across Today and History: picking it anywhere (picker, Mountains, Ways list, either map, History) sets the
// destination, and the Mountains section opens on it. UI.openM is null to follow the destination, "" when the person collapsed it.
const openMtn = () => UI.openM == null ? dest() : UI.openM;
function setDest(k) { UI.dest = k; UI.openM = null; UI.histM = null; UI.selHour = null; UI.weekHour = null; if (!CAMS) loadCams(); }
const passLabel = () => [["ikon", "Ikon"], ["epic", "Epic"], ["indy", "Indy"]].filter(([k]) => S.passes[k]).map(x => x[1]).join(", ") || "No pass";
const seasonWord = iso => { const m = +iso.slice(5, 7), d = +iso.slice(8, 10); return m >= 5 && m <= 10 ? "off-season" : (m === 11 || (m === 12 && d < 15)) ? "early season" : m >= 3 && m <= 4 ? "spring" : "midwinter"; };
const PIP = (cls = "") => `<span class="pip${cls ? " " + cls : ""}" aria-hidden="true"></span>`;
const HEADBTN = `display:flex;align-items:center;gap:12px;width:100%;min-height:44px;padding:0;border:0;background:none;color:#0E1A24;font:inherit;text-align:left;cursor:pointer`;
const TXT_T = t => TONE_T[t] || "#4B5966";
const plusMin = d => d < 1 ? "+0" : "+" + Math.round(d);

// Road surface along a mountain's route, from CDOT's latest reports.
function roadCond(k) {
  const rows = (D.conditions || []).filter(c => MTS[k].events.some(([rt, a, b]) => EV_ROUTE(c.route) === rt && overlaps(num(c.mp_start), num(c.mp_end), a, b)));
  if (!rows.length) return null;
  const txt = rows.map(c => (c.condition || "").toLowerCase()).join(" ");
  return /snow/.test(txt) ? "Snowy" : /ic[ey]/.test(txt) ? "Icy" : /wet|rain/.test(txt) ? "Wet" : /dry/.test(txt) ? "Dry" : null;
}
const liftsDelta = k => { const a = ((PREV.snap || {}).lifts || {})[k], b = statusOf(k).lifts; if (!a || !b) return 0; return (parseInt(b) || 0) - (parseInt(a) || 0); };
// Flags for one mountain, in the mockup's chip styles.
function flagChips(r, { crowd = true, short = false } = {}) {
  const k = r.k, s = r.s, out = [], cr = r.crowd, { iso } = nowParts();
  if (crowd && !(cr && cr.closed)) out.push(`<span class="chip" style="border-color:#CFC4F7;color:#5B3FC4">Crowd ${crowdWord(cr).toLowerCase()}</span>`);
  if (s.gust >= 35) out.push(`<span class="chip" style="${s.gust >= 50 ? "border-color:#F4B8B1;color:#B42318" : "border-color:#F2D9A6;color:#8F5A00"}">Gusts ${Math.round(s.gust)}${short ? "" : " mph"}</span>`);
  const rc = roadCond(k); if (rc) out.push(`<span class="chip"${rc === "Snowy" || rc === "Icy" ? ' style="border-color:#F2D9A6;color:#8F5A00"' : ""}>${rc}${short ? "" : " roads"}</span>`);
  if (tractionFor(k).length) out.push(`<span class="chip" style="border-color:#F2D9A6;color:#8F5A00">Traction law</span>`);
  if (r.closed) out.push(`<span class="chip" style="border-color:#F4B8B1;color:#B42318">Closure on the way</span>`);
  const pk = parkOf(k); if (pk) out.push(`<span class="chip"${pk.level >= 3 ? ' style="border-color:#F2D9A6;color:#8F5A00"' : ""}>Parking: ${esc(pk.word.toLowerCase())}</span>`);
  if (k === "abasin") out.push(`<span class="chip">${iso >= "2027-01-02" && iso <= "2027-05-02" ? (pyDow(iso) >= 5 ? "Parking reservation required" : "No reservation needed today") : "No parking reservation until Jan 2"}</span>`);
  return out.join(" ");
}
const meterBig = (lvl, w = 10, h = 16) => `<span style="display:inline-flex;gap:2px;vertical-align:middle" aria-hidden="true">${[1, 2, 3, 4].map(i => `<span style="width:${w}px;height:${h}px;border-radius:2px;background:${lvl && i <= lvl ? "#6B4FD8" : "#DDD6FB"}"></span>`).join("")}</span>`;

// The road right now on the chart's scale, if the reading is under 40 minutes old: the mountain's own drive (I-70 legs
// plus side road, the logger's mts_now, same math as its history), or Eldora's route.
function liveDelay(k, dir) {
  const w = wayFor(k, dir);
  if (w && w.alt) return tripNow(k, dir).delay;
  const x = roadDelay(k, dir);
  return x == null || !w ? x : x + w.extra_min;
}
function roadDelay(k, dir) {
  const M = MTS[k];
  if (M.eldora) { const r = ((D.roads || {}).eldora_boulder || {})[dir]; return r && r.delay_min != null && r.at && Date.now() - Date.parse(r.at) < 40 * 6e4 ? Math.max(0, r.delay_min) : null; }
  const m = D.mts_now || {}; if (m.at && Date.now() - Date.parse(m.at) <= 40 * 6e4 && (m[k] || {})[dir] != null) return m[k][dir];
  const x = D.i70 || {}; if (x[dir] == null || !x.at || Date.now() - Date.parse(x.at) > 40 * 6e4) return null;
  return x[dir] * M.bands / 9;
}
// Eldora has no hourly history yet: the rough pattern for Boulder Canyon from the logger, else an empty road.
const eldoraTypical = (iso, h) => ((((((D.model.routes || {}).eldora_boulder || {}).generic) || {})[pyDow(iso)] || {})[h] || 0) * liftFor(iso);
// How much of the gap between the road now and a typical day is left n hours later: 61% after 1, 37% after 2, 22% after 3.
const FADE_H = 2, fadeLeft = n => Math.exp(-n / FADE_H);
// Drive by departure hour to one mountain: logged hours so far today, the live reading for this hour, then a nowcast:
// typical for the hour plus today's gap from typical, fading out over about three hours. While the way is closed, the gap
// starts from the worse of now and the last logged hour, since a closure doesn't shorten the drive and the backup releases on reopening.
function hourly(k, iso, dir, hour, usualOnly) {
  const M = MTS[k], day = loggedDay(iso), vals = [], logged = [], live = [];
  const isToday = iso === nowParts().iso, shut = isToday && closedFor(k, dir).length > 0;
  // A detour adds its extra to every hour until the posted reopening, and doesn't carry into the hours after.
  const det = isToday && !usualOnly ? wayFor(k, dir) : null, back = det ? reopens(det.list) : null;
  const openAt = !det ? hour : back ? hour + (Date.parse(back) - Date.now()) / 36e5 : 24;
  const now = isToday ? roadDelay(k, dir) : null;
  const typ = h => expected(iso, dir, h, k);
  const past = h => { if (h >= hour) return null; const w = !usualOnly && loggedAround(day, dir, h, k); return w ? w.a : loggedAt(day, dir, h, null, k); };
  let anchor = now;
  if (shut) { const prev = past(hour - 1); if (prev != null) anchor = Math.max(anchor == null ? 0 : anchor, prev); }
  const gap = anchor == null ? 0 : anchor - typ(hour);
  for (let h = 0; h < 24; h++) {
    const p = past(h);
    if (p != null) { vals.push(r1(p)); logged.push(true); live.push(false); continue; }
    const on = det && h >= hour && h < openAt;
    if (h === hour && on && det.alt) { vals.push(tripNow(k, dir).delay); logged.push(true); live.push(true); continue; }
    // A tracked way around: its longer empty road all those hours, its own delay now fading like the rest.
    const add = !on ? 0 : det.alt ? det.freeExtra + det.altDelay * fadeLeft(h - hour) : det.extra_min;
    if (h === hour && now != null) { vals.push(r1(now + add)); logged.push(true); live.push(true); continue; }
    vals.push(r1(Math.max(0, typ(h) + (h >= hour ? gap * fadeLeft(h - hour) : 0)) + add)); logged.push(false); live.push(false);
  }
  return { vals, logged, live, base: M.base, shut, nowcast: anchor != null };
}
// Hours ahead that sit within 2 minutes of the best (or worst), as one contiguous range from the best (or worst) hour.
function rangeAt(vals, hrs, pick, hour) {
  if (!hrs.length) return null;
  const target = pick === "min" ? Math.min(...hrs.map(h => vals[h])) : Math.max(...hrs.map(h => vals[h]));
  const near = h => Math.abs(vals[h] - target) <= 2;
  const start = hrs.find(near); let end = start; while (hrs.includes(end + 1) && near(end + 1)) end++;
  const a = start === hour ? "Now" : clock(start).replace(" AM", start < 12 && end >= 12 ? " AM" : "").replace(" PM", "");
  const lbl = start === end ? (start === hour ? "Now" : clock(start)) : end >= 23 ? `After ${start === hour ? "now" : clock(start).replace("12 PM", "noon")}` : `${start === hour ? "Now" : a}–${clock(end + 1)}`;
  return { start, end, val: target, lbl: lbl.replace(/^(\d+)–(\d+) (AM|PM)$/, "$1–$2 $3") };
}
const homeEnd = hour => Math.min(24, Math.max(20, hour + 3));   // last hour (exclusive) the home direction looks ahead to

const pinNow = () => { const { iso, hour } = nowParts(); return `${iso} ${hour}`; };
function renderToday() {
  const { iso, hour } = nowParts();
  // A tapped hour or window holds only until the clock moves to the next hour, so the planner never sticks on a past hour.
  if (UI.pinAt && UI.pinAt !== pinNow()) { UI.selHour = null; UI.win = null; UI.pinAt = null; }
  const v = verdictNow(), dir = curDir(), R = ranked(), phone = isPhone();
  const offSeason = S.season === "off" || (S.season === "auto" && !MKEYS.some(isOpen));
  if (offSeason) return `<section class="card" style="background:#FFFFFF;border-color:#CBD3DB"><span class="kick" style="color:#1F5FA8">Off-season</span><h1 class="sg" style="margin:0;font-size:28px;line-height:1.1;font-weight:600">The lifts are closed. See you next winter.</h1><p style="margin:0;color:#4B5966">The logger keeps running, so the traffic model keeps learning. Switch modes in settings.</p></section>`;
  const call = renderCall(iso, hour, v, dir, phone), news = renderNews(phone), roads = renderRoads(dir, phone), plan = renderPlanner(iso, dir, hour, phone), g70 = renderGoi70Full(iso, phone), mts = renderMountains(R, dir, phone);
  const foot = `<footer style="font-size:12px;color:#4B5966;padding:4px 4px 0">Updated ${fmtTime(D.updated)}, next about ${fmtTime(new Date(Date.parse(D.updated) + 15 * 6e4).toISOString())}. Sources: CDOT COtrip, TomTom, USDA SNOTEL, NWS and 4 models, resort lift reports. <a href="#data">About this dashboard</a></footer>`;
  if (phone) return `${call}${news}${plan}${roads}${mts}${foot}`;
  return `${call}${news}${plan}${roads}${mts}${foot}`;
}

function renderCall(iso, hour, v, dir, phone) {
  const info = dayInfo(iso), k = dest(), M = MTS[k], t = tripNow(k, dir), cr = crowdOf(k);
  const kickTxt = `${info.type !== "typical" ? (info.tags[0] || info.type).replace(/[:;(].*$/, "") + " " : ""}${dayLong(iso)}, ${dir === "W" ? "Going up" : "Heading home"}`;
  // Leave: now, or the best hour ahead in this direction's window; the line under it says how long it stays clear.
  const H = hourly(k, iso, dir, hour), win = [...Array(24).keys()].filter(h => h >= hour && (dir === "W" ? h < S.flip : h < homeEnd(hour)));
  const green = h => tone(H.vals[h] / H.base) === "g";
  let leave = "Now", leaveSub = "";
  const shut = closedFor(k, dir), kp = v.prof ? dayProfile(iso, k) : null;   // the destination's own rush, not Copper's
  if (shut.length) { leave = "Wait"; leaveSub = reopens(shut) ? `until about ${fmtTime(reopens(shut))}` : "until it reopens"; }
  else if (kp && dir === "W" && kp.leaveH != null && kp.leaveH > hour) { leave = clock(kp.leaveH); leaveSub = "before the rush"; }
  else if (win.length && green(hour)) { const bad = win.find(h => !green(h)); leaveSub = bad != null ? `clear until ${clock(bad)}` : dir === "W" ? "clear all morning" : "clear all evening"; }
  else if (win.length) { const ok = win.find(h => green(h)); if (ok != null) { leave = clock(ok); leaveSub = `${plusMin(t.delay)} min if you go now`; } else leaveSub = `${plusMin(t.delay)} min now`; }
  // What the road has done so far in this direction today (logged).
  const day = loggedDay(iso), from = dir === "W" ? 5 : S.flip, seen = [];
  const wasShut = [];
  for (let h = from; h < hour; h++) { if (loggedClosed(day, dir, h, k)) { wasShut.push(h); continue; } const l = loggedAt(day, dir, h, null, k); if (l != null) seen.push([h, l]); }
  let recap = "";
  if (seen.length) { const w = seen.reduce((a, b) => b[1] > a[1] ? b : a); let calm = seen.length; while (calm > 0 && seen[calm - 1][1] < 3) calm--;
    recap = `${dir === "W" ? "This morning" : "This afternoon"} (logged): worst ${plusMin(w[1])} min at ${clock(w[0])}${calm < seen.length ? `, near an empty road since ${clock(seen[calm][0]).replace(/:00/, "").replace(" AM", "").replace(" PM", "")}` : ""}.`; }
  if (wasShut.length) { const w = wasShut.map(h => loggedAround(day, dir, h, k)).filter(Boolean).sort((a, b) => b.a - a.a)[0];
    recap += `${recap ? " " : ""}COtrip had the way closed around ${wasShut.map(clock).join(", ")}${w ? `; ${w.av} ran ${plusMin(w.a)} min` : ""}.`; }
  const fact = (lbl, big, sub, bigc, subc, btn) => `<div style="min-width:0">${btn ? `<button data-pick style="padding:0;border:0;background:none;color:inherit;font:inherit;text-align:left;cursor:pointer" aria-label="Change destination">` : ""}<div style="font-size:14px;color:#4B5966">${lbl}${btn ? ` <span aria-hidden="true">▾</span>` : ""}</div><div style="font-size:${phone ? 26 : 32}px;font-weight:600;line-height:1.15;letter-spacing:-0.01em;color:${bigc || "#0E1A24"}">${big}</div><div style="font-size:14px;color:${subc || "#4B5966"}">${sub}</div>${btn ? "</button>" : ""}</div>`;
  const sn = snowOf(k), crSub = cr && cr.closed ? "lifts closed" : cr && cr.level ? (MKEYS.filter(isOpen).every(kk => (crowdOf(kk) || {}).level === cr.level) ? `all ${MKEYS.filter(isOpen).length} mountains` : `at ${esc(M.short || M.name)}`) : "no reading yet";
  const crBig = cr && cr.closed ? "Closed" : cr && cr.level ? CROWD_WORD[cr.level] : "n/a";
  const leaveC = leave === "Wait" ? TXT_T("r") : (leaveSub.startsWith("clear") || leaveSub === "before the rush") ? TXT_T("g") : "#0E1A24";
  const facts = `${otherBanner(dir)}<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:${phone ? "18px 16px" : "24px 32px"}">
    ${fact("Leave", leave, leaveSub || "&nbsp;", leaveC)}
    ${shut.length ? fact(`Drive to ${esc(M.name)}`, "Closed", `${shutShort(shut).replace(/^./, c => c.toUpperCase())} (COtrip)`, TXT_T("r"), TXT_T("r"), true) : fact(`Drive to ${esc(M.name)}`, hm(t.minutes), t.alt ? `via ${t.alt.via}, ${plusMin(t.delay)} min over a clear ${t.alt.usual}` : t.detour ? `+${Math.round(t.detour.extra_min)} min by US 40 detour${reopens(t.detour.list) ? `, until ${fmtTime(reopens(t.detour.list))}` : ""}` : `${plusMin(t.delay)} min over empty road${t.via ? ` via ${t.via}` : ""}`, "#0E1A24", TXT_T(tone(t.pct)), true)}
    ${fact("Crowd", crBig, crSub, "#5B3FC4")}
    ${fact("New snow", `${r1(sn.new24)} in`, sn.fc24 >= 0.5 ? `${r1(sn.fc24)} in more in the next 24 h` : "none in the next 24 h")}</div>`;
  const recapP = recap ? `<p style="margin:0;font-size:14px;color:#4B5966">${esc(recap)}</p>` : "";
  const head = `<div style="display:flex;flex-direction:column;gap:${phone ? 10 : 12}px"><div style="font-size:14px;color:#4B5966">${esc(kickTxt.replace(", ", ", ").replace(", Going up", ", going up").replace(", Heading home", ", heading home"))}</div><h1 style="margin:0;font-size:${phone ? 36 : 56}px;line-height:1.05;font-weight:600;letter-spacing:-0.025em">${esc(v.line)}</h1><p style="margin:0;font-size:${phone ? 16 : 19}px;line-height:1.45;color:#4B5966;max-width:46ch">${esc(v.why)}</p></div>`;
  if (!phone) return `<section aria-label="Today's call" style="display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:40px;align-items:end;padding:12px 0 4px"><div style="grid-column:span 7;display:flex;flex-direction:column;gap:14px">${head}${recapP}</div><div style="grid-column:span 5">${facts}</div></section>`;
  return `<section aria-label="Today's call" style="display:flex;flex-direction:column;gap:16px;padding:4px 0 0">${head}${facts}${dirSwitch(dir, true)}${recapP}</section>`;
}

// "Your drive": the stretches of today's route, each sized by its minutes and coloured by its delay (approved Dec 1).
function routeStrip(k, dir, phone, shut) {
  let parts = tripParts(k, dir); if (dir === "E" && !MTS[k].eldora) parts = parts.slice().reverse();
  if (!parts.length) return `<p style="margin:0;color:#4B5966">No stretch readings for this route right now.</p>`;
  const M = MTS[k], t = tripNow(k, dir), { hour, minute } = nowParts(), now = hour + minute / 60;
  const ends = dir === "W" ? ["Coors Field", M.name] : [M.name, "Coors Field"];
  const leaveTxt = `leave ${clock(now)}`, arrTxt = shut && shut.length ? "closed now" : `arrive ${clock(now + t.minutes / 60)}`;
  const col = p => { const tn = p[4] ? "n" : tone(p[2] ? p[3] / p[2] : 0); return p[4] ? ["#A3ADB7", "#4B5966", "no recent reading"] : [TONE[tn], TXT_T(tn), null]; };
  const lbl = p => { const [, , txt] = col(p); return txt || `${mins(p[1])}${p[3] >= 0.5 ? `, +${r1(p[3])}` : ""}${p[5] ? ", est." : ""}`; };
  const nm = p => esc(String(p[0]).replace(/^I-70 /, "I-70, "));
  if (phone) {
    const dot = (fill) => `<span style="justify-self:center;width:14px;height:14px;border-radius:50%;box-sizing:border-box;border:2px solid #0E1A24;background:${fill}"></span>`;
    return `<div style="display:grid;grid-template-columns:14px minmax(0,1fr) auto;column-gap:12px;align-items:center">${dot("#FFFFFF")}<span style="font-weight:600">${ends[0]}</span><span style="color:#4B5966">${leaveTxt}</span>
      ${parts.map(p => { const [c, tc] = col(p); return `<span style="justify-self:center;width:6px;height:44px;border-radius:3px;background:${c}${p[4] ? ";opacity:.6" : p[5] ? `;opacity:${TILE_FADE}` : ""}"></span><span style="font:500 14px 'IBM Plex Sans Condensed','IBM Plex Sans',sans-serif">${nm(p)}</span><span style="font-size:14px;color:${tc};text-align:right">${lbl(p)}</span>`; }).join("")}
      ${dot("#0E1A24")}<span style="font-weight:600">${esc(ends[1])}</span><span style="color:#4B5966">${arrTxt}</span></div>`;
  }
  return `<div class="row" style="justify-content:space-between;align-items:baseline"><div><span style="font-size:16px;font-weight:600">${esc(ends[0])}</span> <span style="color:#4B5966">${leaveTxt}</span></div><div><span style="font-size:16px;font-weight:600">${esc(ends[1])}</span> <span style="color:#4B5966">${arrTxt}</span></div></div>
    <div style="display:flex;gap:3px">${parts.map(p => { const [c, tc] = col(p); return `<div style="flex:${Math.max(4, p[1] || 1).toFixed(1)} 1 0;min-width:0;display:flex;flex-direction:column;gap:8px"><div style="height:14px;border-radius:3px;background:${c}${p[4] ? ";opacity:.6" : p[5] ? `;opacity:${TILE_FADE}` : ""}"></div><div style="font:500 13px/1.3 'IBM Plex Sans Condensed','IBM Plex Sans',sans-serif">${nm(p)}</div><div style="font-size:13px;color:${tc}">${lbl(p)}</div></div>`; }).join("")}</div>`;
}

function dirSwitch(dir, phone) {
  const sw = (d, n) => `<button data-dir="${d}" aria-pressed="${dir === d}" style="height:${phone ? 40 : 36}px;padding:0 ${phone ? 0 : 18}px;border:0;border-radius:6px;background:${dir === d ? "#0E1A24" : "transparent"};color:${dir === d ? "#FFFFFF" : "#4B5966"};font:${dir === d ? 600 : 500} 14px 'IBM Plex Sans';cursor:pointer;white-space:nowrap">${n}</button>`;
  return `<div role="group" aria-label="Direction" style="display:${phone ? "grid" : "inline-grid"};grid-template-columns:repeat(2,minmax(0,1fr));gap:2px;background:#EEF1F4;border-radius:8px;padding:3px">${sw("W", "Going up")}${sw("E", "Heading home")}</div>`;
}

// One collapsible phone module in the mockup's header style.
function pmod(id, title, sum, body, label, gap = 12) {
  const closed = UI.closed.has(id);
  return `<section class="card${closed ? " closed" : ""}" id="m-${id}" style="display:flex;flex-direction:column;gap:${gap}px;padding:16px" aria-label="${esc(label)}"><button data-tog="${id}" aria-expanded="${!closed}" style="${HEADBTN}"><span style="flex:1;min-width:0"><span class="sg" style="display:block;font-size:20px;font-weight:600">${title}</span><span style="display:block;font-size:12px;color:#4B5966;margin-top:2px">${sum}</span></span>${PIP()}</button><div class="mbody" style="display:flex;flex-direction:column;gap:${gap}px">${body}</div></section>`;
}

function powderPick() {
  const thr = S.alerts.powderIn || 6, days = weekDays().slice(0, 3); let best = null;
  MKEYS.filter(isOpen).forEach(k => days.forEach(iso => { const d = dayScore(k, iso); if (d && d.snow >= thr * 0.7 && (!best || d.snow > best.snow)) best = d; }));
  return best;
}
function renderNews(phone) {
  const best = powderPick(), parts = [];
  if (best) {
    const q = [best.tmax != null && best.tmax <= 30 ? "Cold and light" : best.tmax != null && best.tmax >= 36 ? "Warm and heavy" : "Medium density", best.tmin != null && best.tmax != null ? `, ${Math.round(best.tmin)} to ${Math.round(best.tmax)}°F` : "", best.gust >= 35 ? `; gusts to ${Math.round(best.gust)} mph` : ""].join("");
    const body = `${esc(MTS[best.k].name)} ${r1(best.snow)} in (models ${r1(best.lo || 0)} to ${r1(best.hi || 0)}). ${q}. ${esc(dayProfile(best.iso, best.k).leave)}.`;
    const link = `<a href="#week" data-goweek="${best.iso}" style="font-size:14px;font-weight:600${phone ? ";margin-top:4px" : ""}">Plan ${dayLong(best.iso)} ›</a>`;
    parts.push(`<div class="row" style="align-items:flex-start;gap:12px;padding:12px${phone ? "" : " 16px"};border-radius:14px;background:#EAF2FB;border:1px solid #CBD3DB"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#1F5FA8" stroke-width="1.8" aria-hidden="true" style="flex:none;margin-top:2px"><path d="M12 2v20M4.9 6.5l14.2 11M19.1 6.5 4.9 17.5M9 3.5l3 2.5 3-2.5M9 20.5l3-2.5 3 2.5"></path></svg>
      <div style="display:flex;flex-direction:column;gap:2px;min-width:0;flex:1">${phone ? "" : `<div class="row" style="justify-content:space-between;align-items:baseline">`}<span style="font-weight:600">Powder alert, ${dayLong(best.iso)}</span>${phone ? "" : `${link}</div>`}<span style="font-size:14px;color:#2C3A47">${body}</span>${phone ? link : ""}</div></div>`);
  }
  // Since you last looked: lift counts and snow forecasts that moved.
  const prev = PREV.snap, ch = [];
  if (prev && prev.at) {
    MKEYS.forEach(k => weekDays().slice(0, 3).forEach(iso => { const a = ((prev.snow || {})[k] || {})[iso], d = dayScore(k, iso); if (a != null && d && Math.abs(d.during - a) >= 1) ch.push([`${dayLong(iso)} at ${MTS[k].name}`, `${Math.round(a)} → ${Math.round(d.during)} in`, "#1F5FA8"]); }));
    MKEYS.forEach(k => { const a = (prev.lifts || {})[k], b = statusOf(k).lifts; if (a && b && a !== b) { const x = parseInt(a) || 0, y = parseInt(b) || 0; ch.push([`Lifts${phone ? " open" : ""}, ${MTS[k].name}`, `${x} → ${y}`, y >= x ? "#1E7B45" : "#B42318"]); } });
  }
  if (!best && !ch.length) return "";
  const since = prev && prev.at ? `Since ${fmtSince(prev.at)}` : "Since your last visit";
  parts.push(`<div class="row" style="justify-content:space-between"><span class="kick">${esc(since)}</span>${ch.length ? `<button data-dismiss style="height:32px;border:0;background:none;color:#4B5966;font:500 12px 'IBM Plex Sans';cursor:pointer">Dismiss</button>` : ""}</div>`);
  parts.push(ch.length ? `<ul style="margin:0;padding:0;list-style:none;display:flex;flex-direction:column;${phone ? "gap:8px" : ""};font-size:14px">${ch.slice(0, 6).map(([a, b, c]) => `<li class="row" style="justify-content:space-between;${phone ? "" : "padding:8px 0;border-top:1px solid #CBD3DB"}"><span>${esc(a)}</span><span style="color:${c};font-weight:600">${esc(b)}</span></li>`).join("")}</ul>`
    : `<p style="margin:0;font-size:14px;color:#4B5966">${prev ? "No changes in lifts or snow forecasts." : "Changes in lifts and snow forecasts show here next time."}</p>`);
  const sum = `${best ? `Powder alert for ${dayLong(best.iso)}, ` : ""}${ch.length ? `${ch.length} change${ch.length > 1 ? "s" : ""} ${prev ? since.toLowerCase().replace(/^since /, "since ") : ""}` : "no changes"}`;
  if (phone) return pmod("new", "What's new", esc(sum), parts.join(""), "What's new");
  return `<section class="card" style="display:flex;flex-direction:column;gap:12px;padding:16px 16px 12px" aria-label="What's new">${parts.join("")}</section>`;
}
const fmtSince = iso => { const d = new Date(iso), today = nowParts().iso, p = parts(d), di = `${p.year}-${p.month}-${p.day}`;
  return `${fmtTime(iso)}${di === today ? " today" : di === addDays(today, -1) ? " yesterday" : " " + dayMed(di)}`; };

function renderRoads(dir, phone) {
  const ways = [["copper", "I-70", "to Copper"], ["winterpark", "Berthoud Pass", "to Winter Park"], ["abasin", "Loveland Pass", "to A-Basin"], ["eldora", "Boulder Canyon", "to Eldora"]]
    .map(([k, nm, to]) => { const t = tripNow(k, dir), cl = closedFor(k, dir); return { k, nm: t.alt ? (k === "eldora" ? t.alt.row : `${nm.replace(" Pass", "")} via ${t.alt.row}`) : t.via ? `${t.via} (pass closed)` : nm, to, t, cl, c: cl.length ? "r" : tone(t.pct) }; });
  const allClear = ways.every(w => w.c === "g");
  const mode = UI.mapMode, mt = (m, n) => `<button data-mapmode="${m}" aria-pressed="${mode === m}" style="height:${phone ? 36 : 32}px;padding:0 16px;border:0;border-radius:6px;background:${mode === m ? "#0E1A24" : "transparent"};color:${mode === m ? "#FFFFFF" : "#4B5966"};font:${mode === m ? 600 : 500} 14px 'IBM Plex Sans',sans-serif;cursor:pointer">${n}</button>`;
  const toggle = `<div role="group" aria-label="Map type" style="display:inline-grid;grid-template-columns:1fr 1fr;gap:2px;background:#EEF1F4;border-radius:8px;padding:3px">${mt("line", "Line")}${mt("real", "Map")}</div>`;
  const map = mode === "real" ? `<div id="realmap" style="height:${phone ? 460 : 520}px;border-radius:8px;overflow:hidden;background:#F3F5F7"></div>` : (phone ? lineMap(phone, dir) : `<div style="overflow-x:auto"><div style="min-width:900px">${lineMap(phone, dir)}</div></div>`);
  const time = w => w.cl.length ? "Closed" : hm(w.t.minutes), dl = w => w.cl.length ? shutShort(w.cl) : w.t.alt ? `${plusMin(w.t.delay)} min, way around` : w.t.detour ? `${plusMin(w.t.delay)} min, detour${reopens(w.t.detour.list) ? ` until ${fmtTime(reopens(w.t.detour.list))}` : ""}` : `${plusMin(w.t.delay)} min`;
  const bar = w => w.t.nodata && !w.cl.length ? "background:repeating-linear-gradient(180deg,#A3ADB7 0 5px,transparent 5px 9px)" : `background:${TONE[w.c]}`;
  const lg = (c, l, dash) => `<span style="display:inline-flex;align-items:center;gap:6px"><span style="width:20px;${dash ? `border-top:3px dashed ${c}` : `height:4px;border-radius:2px;background:${c}`}"></span>${l}</span>`;
  const legend = `<div style="display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13px;color:#4B5966">${lg(TONE.g, "Clear")}${lg(TONE.a, phone ? "Slow" : "Slow, 12 to 30% over")}${lg(TONE.r, phone ? "Jammed" : "Jammed, over 30%")}${lg("#A3ADB7", "No recent reading", true)}</div>`;
  const list = `<div style="display:${phone ? "flex;flex-direction:column;gap:8px" : "grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px"}">${ways.map(w => `<button data-dest="${w.k}" aria-label="Make ${esc(MTS[w.k].name)} your destination" style="display:flex;align-items:center;gap:12px;padding:12px 14px;min-height:56px;border:${w.k === dest() ? "1.5px solid #0E1A24" : "1px solid #CBD3DB"};border-radius:8px;background:#FFFFFF;color:#0E1A24;font:inherit;text-align:left;cursor:pointer;min-width:0"><span style="width:4px;align-self:stretch;border-radius:2px;${bar(w)}"></span><span style="flex:1;min-width:0"><span style="display:block;font-weight:600">${esc(w.nm)}</span><span style="display:block;font-size:13px;color:#4B5966">${esc(w.to)}</span></span><span style="text-align:right"><span style="display:block;font-size:18px;font-weight:600">${time(w)}</span><span style="display:block;font-size:13px;color:${w.cl.length ? TXT_T("r") : TXT_T(w.c)}">${dl(w)}</span></span></button>`).join("")}</div>`;
  // Footer: closures, traction laws, road surface, planned closures.
  const tr = (D.events || []).filter(e => started(e) && e.class === "chainLaws" && !/commercial/i.test(e.title || "")).length;
  const shut = closures().filter(e => /I70|US6|US40|CO119|CO72|US36|I25|CO58|CO93/.test(EV_ROUTE(e.route))).length, plan = plannedClosures().filter(e => EV_ROUTE(e.route) === "I70");
  const byCond = {}; ways.forEach(w => { const c = roadCond(w.k); if (c && c !== "Dry") (byCond[c] = byCond[c] || []).push(MTS[w.k].name); });
  const list3 = a => a.length > 1 ? a.slice(0, -1).join(", ") + " and " + a[a.length - 1] : a[0];
  const condTxt = Object.entries(byCond).map(([c, a]) => `${c} roads toward ${list3(a)}.`).join(" ");
  const now = closures().filter(e => /I70|US6|US40|CO119|CO72|US36|I25|CO58|CO93/.test(EV_ROUTE(e.route))), work = now.filter(e => causeOf(e)[0] === "work").length;
  const first = shut || tr ? `${shut ? `${work && work < shut ? `${work} for roadwork, ${shut - work} other, ` : ""}${shut} closure${shut > 1 ? "s" : ""}` : "No closures"}${tr ? `, ${tr} traction law${tr > 1 ? "s" : ""}` : ""} (COtrip).` : "No closures or traction laws (COtrip).";
  const planTxt = plan.length ? ` Planned: ${esc(plan[0].title.replace(/\.$/, ""))} ${esc(causeWords([plan[0]]))} from ${esc(fmtDayTime(plan[0].began))}${plan.length > 1 ? ` (+${plan.length - 1} more nights)` : ""}.` : "";
  const foot = `<p style="margin:0;font-size:14px;color:#4B5966">${first} ${esc(condTxt)}${planTxt} <a href="https://www.cotrip.org/travelAlerts" target="_blank" rel="noopener">All conditions ›</a></p>`;
  const title = dir === "W" ? "Every way up" : "Every way home", sub = `All the alternates at once. ${phone ? "Tap" : "Hover over"} any road, stop or closure for details.`;
  if (phone) {
    const sum = `${allClear ? `<span style="color:#1E7B45;font-weight:600">${otherShut(dir).length ? (dir === "W" ? "Clear going up" : "Clear heading home") : "All clear"}</span>, ` : ""}${ways.map(w => `${w.nm.replace(" Pass", "")} ${time(w)}`).join(", ")}`;
    return pmod("roads", title, sum, `<div class="row" style="justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">${legend}${toggle}</div>${map}${list}${foot}`, "Every way", 16);
  }
  return `<section class="card" style="display:flex;flex-direction:column;gap:18px" aria-label="Every way"><div class="row" style="justify-content:space-between;align-items:flex-start;gap:16px"><div><h2 style="margin:0;font-size:20px;font-weight:600">${title}</h2><div style="font-size:14px;color:#4B5966;margin-top:2px">${sub}</div></div>${toggle}</div>${legend}${map}${list}${foot}</section>`;
}

// The hours "ahead" in this direction's window (up: until the switch hour; home: until 8 PM, or 3 hours ahead in the
// evening so a late backup still shows where it clears); a closed hour now is never a candidate.
const aheadHours = (dir, hour, shut) => [...Array(24).keys()].filter(h => h >= hour && !(shut && h === hour) && (dir === "W" ? h >= 5 && h < Math.max(S.flip, hour + 1) : h >= S.flip && h < homeEnd(hour)));
// Best hour ahead: going up, the Best-time rule (latest hour before the rush); heading home, the quietest hour ahead.
function bestAhead(vals, ahead, dir) { if (!ahead.length) return null; return dir === "W" ? bestLeave(Object.fromEntries(ahead.map(h => [h, vals[h]]))) : ahead.reduce((a, h) => vals[h] < vals[a] - 0.5 ? h : a, ahead[0]); }
function renderPlanner(iso, dir, hour, phone) {
  const k = dest(), M = MTS[k], H = hourly(k, iso, dir, hour), vals = H.vals, base = H.base;
  // Closed this way (COtrip): the hour now reads Closed and can't be the best; the hours ahead assume it reopens.
  const shut = closedFor(k, dir);
  // The hour planned for: the bar you tapped, else now (tap it again to go back to now).
  const sel = UI.selHour != null ? UI.selHour : hour;
  // Best and worst ahead stay inside this direction's window (up: until the switch hour; home: until 8 PM, or 3 hours ahead
  // in the evening so a late backup still shows where it clears). Best follows the Best-time rule.
  // With a posted reopening time, no hour before it can be best or worst.
  const back = shut.length ? reopens(shut) : null, openAt = back ? (Date.parse(back) - Date.now()) / 36e5 + hour : null;
  const cur = vals[sel] || 0, ahead = aheadHours(dir, hour, shut.length > 0).filter(h => openAt == null || h >= Math.ceil(openAt)), bh = bestAhead(vals, ahead, dir);
  const best = bh == null ? null : { start: bh, end: bh, val: vals[bh], lbl: bh === hour ? "Now" : clock(bh) };
  let worst = ahead.length ? rangeAt(vals, ahead, "max", hour) : null, flat = !best || !worst || worst.val - Math.min(...ahead.map(h => vals[h])) < 2;
  if (best && worst && best.start === worst.start) { const q = ahead.reduce((a, h) => vals[h] < vals[a] ? h : a, ahead[0]); if (q !== best.start) { best.start = best.end = q; best.val = vals[q]; best.lbl = q === hour ? "Now" : clock(q); } else flat = true; }
  const from = dir === "W" ? "Coors" : M.name;
  const pick = `<button data-pick style="padding:0;border:0;background:none;font:inherit;color:#4B5966;cursor:pointer" aria-label="Change destination">${dir === "W" ? "for" : "from"} ${esc(M.name)} <span style="color:#1F5FA8">▾</span></button>`;
  const cmpOn = !!UI.compare;
  const stat = (kick, big, sub, c) => `<div><div class="kick">${kick}</div><div class="sg" style="font-size:${phone ? 20 : 26}px;font-weight:600">${big}</div><div style="font-size:12px;color:${c}">${sub}</div></div>`;
  const way = iso === nowParts().iso ? wayFor(k, dir) : null, det = way && !way.alt ? way : null;
  const altBox = way && way.alt ? `<div style="padding:10px 12px;border-radius:12px;background:#FFF1E3;border:1px solid #F2C79A;font-size:13px;color:#7A3D00"><b>${esc(altLine(way, k, dir))}</b> ${esc(altWhy(way, dir))} ${esc(sensorsDisagree(way.list, dir))} ${way.list.length && reopens(way.list) ? "" : "No reopening time is posted, so the hours ahead assume this way."}</div>` : "";
  const detBox = altBox || (det ? `<div style="padding:10px 12px;border-radius:12px;background:#FFF1E3;border:1px solid #F2C79A;font-size:13px;color:#7A3D00"><b>${esc(detourLine(det))} (COtrip, TomTom).</b> Not a crash or storm. The extra is an estimate against I-70 at 65 mph.</div>` : "");
  const shutNow = shut.length > 0 && sel === hour;
  const shutDis = shut.length ? sensorsDisagree(shut, dir) : "";
  const shutBox = shut.length ? `<div style="padding:10px 12px;border-radius:12px;background:#FBE3E0;border:1px solid #F4B8B1;font-size:13px;color:#7A1A10"><b style="color:#B42318">${esc(closedLine(shut))}</b> ${planned(shut) ? "Scheduled work, not a crash or storm. The hours ahead assume it reopens." : "The hours ahead assume it reopens; expect the backup to clear for a while after it does."} ${esc(shutDis)}</div>` : "";
  const stats = [shutNow ? stat(`At ${clock(sel)}`, "Closed", shutShort(shut), TXT_T("r")) : stat(`At ${clock(sel)}`, hm(base + cur), `${plusMin(cur)} min${H.live[sel] ? " now" : ""}`, TXT_T(tone(cur / base))),
    stat("Best ahead", best ? best.lbl : back ? `After ${fmtTime(back).replace(":00", "")}` : "n/a", best ? `${plusMin(best.val)} min` : "", TXT_T(tone((best || {}).val / base))),
    stat("Worst ahead", !ahead.length ? "n/a" : flat ? "None" : worst.lbl, !ahead.length ? "closed until then" : flat ? "every hour about the same" : `${plusMin(worst.val)} min`, flat ? "#4B5966" : TXT_T(tone(worst.val / base)))];
  const Hpx = phone ? 96 : 150, SC = Math.min(60, Math.max(15, Math.ceil(Math.max(...vals) * 1.2 / 15) * 15));
  const bars = vals.map((m, h) => { const p = m / base, c = TONE[tone(p)], fut = !H.logged[h], lv = H.live[h], ring = h === sel ? "outline:2px solid #0E1A24;outline-offset:" + (phone ? 1 : 2) + "px;" : "";
    return `<div data-ph="${h}" class="${fut ? "hatch" : ""}" title="${clock(h)}: ${plusMin(m)} min${fut ? " (forecast)" : lv ? " (now)" : " (logged)"}" style="flex:1;height:${Math.max(3, Math.round(Math.min(m, SC) / SC * Hpx))}px;border-radius:2px 2px 0 0;color:${c};background-color:${c};opacity:${h < 5 && !M.eldora ? 0.55 : 1};${ring}cursor:pointer"></div>`; }).join("");
  const { minute } = nowParts(), nowX = ((hour + minute / 60) / 24 * 100).toFixed(1);
  const chart = `<div style="display:grid;grid-template-columns:${phone ? 28 : 34}px minmax(0,1fr);column-gap:8px">
    <div style="height:${Hpx}px;display:flex;flex-direction:column;justify-content:space-between;font-size:12px;color:#4B5966;text-align:right;margin-top:14px"><span>+${SC}</span><span>+${SC / 2}</span><span>0</span></div>
    <div style="position:relative;padding-top:14px"><div style="position:relative;height:${Hpx}px;display:flex;align-items:flex-end;gap:${phone ? 3 : 4}px;border-bottom:1px solid #A3ADB7;background-image:linear-gradient(#E6EAEE 1px,transparent 1px);background-size:100% 50%">${bars}<div style="position:absolute;left:${nowX}%;top:-14px;bottom:0;width:2px;background:#0E1A24;pointer-events:none"></div><span style="position:absolute;left:${nowX}%;top:-20px;transform:translateX(-50%);font-size:12px;font-weight:600;color:#FFFFFF;background:#0E1A24;border-radius:4px;padding:1px 6px;white-space:nowrap">${phone ? "Now" : "Now " + clock(hour + minute / 60).replace(/ (AM|PM)$/, "")}</span></div></div>
    <div></div><div class="row" style="justify-content:space-between;font-size:12px;color:#4B5966;margin-top:6px">${phone ? "<span>12a</span><span>6a</span><span>12p</span><span>6p</span><span>12a</span>" : "<span>12 AM</span><span>6 AM</span><span>Noon</span><span>6 PM</span><span>12 AM</span>"}</div></div>`;
  // Compare: each open mountain at the planned hour, and its best hour ahead, in one strip. Tap one to make it the destination.
  const cmp = cmpOn ? `<div style="display:grid;grid-template-columns:repeat(${phone ? 2 : 4},minmax(0,1fr));gap:6px">${MKEYS.filter(isOpen).map(kk => {
      const h2 = hourly(kk, iso, dir, hour), v2 = h2.vals[sel] || 0, x2 = h2.shut && sel === hour, b2 = bestAhead(h2.vals, aheadHours(dir, hour, h2.shut), dir);
      const bt = b2 == null ? "" : `best ${b2 === hour ? "now" : clock(b2)}${b2 === hour ? "" : `, ${plusMin(h2.vals[b2])}`}`;
      return `<button data-dest="${kk}" style="display:flex;flex-direction:column;gap:1px;padding:8px 10px;border-radius:12px;border:1px solid ${kk === k ? "#1F5FA8" : "#CBD3DB"};background:${kk === k ? "#FFFFFF" : "none"};color:#0E1A24;text-align:left;cursor:pointer;font:inherit"><span style="font-size:12px;font-weight:600">${esc(MTS[kk].short)}</span><span class="sg" style="font-size:16px;font-weight:600">${x2 ? `<span style="color:${TXT_T("r")}">Closed</span>` : `${hm(h2.base + v2)} <span style="font-size:12px;color:${TXT_T(tone(v2 / h2.base))}">${plusMin(v2)}</span>`}</span><span style="font-size:11px;color:#4B5966">${x2 ? esc(closedLine(closedFor(kk, dir)).replace(/ \(COtrip\)\.$/, "").replace(/ since .*$/, "")) : bt}</span></button>`; }).join("")}</div>` : "";
  const noteP = `Solid bars are logged (this hour is the latest reading), lighter bars are forecast. The forecast starts from the road right now and fades toward a typical ${dayLong(iso)} over about three hours${baseType(iso) !== "typical" ? `, scaled up for the ${baseType(iso) === "break" ? "school break" : "holiday"}` : ""}. Height is minutes over an empty road, on a scale that fits the day (up to 60); green under 12%, amber 12 to 30%, red over 30%.${M.eldora ? " Eldora has no hourly history yet, so it fades toward a rough Boulder Canyon pattern." : ` Before 5 AM is I-70 sensors only.`}`;
  const note = `<p style="margin:0;font-size:12px;color:#4B5966;display:flex;align-items:center;gap:8px"><span class="ki kl" tabindex="0" role="button" style="display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;border-radius:50%;border:1px solid #C5CDD5;color:#1F5FA8;font-size:11px;flex:none" aria-label="About the chart">i<span class="tt">${esc(noteP)}</span></span>${UI.selHour != null ? `Planning ${clock(sel)}. Tap it again to go back to now.` : "Tap any bar to plan that hour."}</p>`;
  const titleTxt = shutNow && UI.selHour == null ? `${dir === "W" ? "Way up" : "Way home"} <span style="color:#B42318">closed</span>` : dir === "W" ? `Leave Coors at ${clock(sel)}` : `Head home at ${clock(sel)}`;
  const strip = routeStrip(k, dir, phone, shut);
  const g70t = M.eldora ? "" : g70Track(iso, dir, phone, g70Live(iso, hour));
  const g70l = D.goi70 && !M.eldora ? `<p style="margin:0;font-size:14px;color:#4B5966">GoI70: ${esc(g70Sum(iso, g70Live(iso, hour)))}. <a href="${esc((D.goi70 || {}).url || "https://goi70.com/travel")}" target="_blank" rel="noopener">Their forecast</a></p>` : "";
  const live = (D.roads && Object.values(D.roads).map(r => (r[dir] || {}).at).filter(Boolean).sort().pop()) || D.updated;
  const dTitle = `Your drive ${dir === "W" ? "to" : "home from"} ${esc(M.name)}`, dSub = `Each stretch sized by its minutes. Live at ${fmtTime(live)}.${tripParts(k, dir).some(p => p[5]) ? " Faded stretches are estimates from TomTom's flow data." : ""}`;
  const cmpBtn = `<button data-compare style="flex:none;height:32px;padding:0 12px;border-radius:6px;border:1px solid ${cmpOn ? "#0E1A24" : "#CBD3DB"};background:#FFFFFF;color:#0E1A24;font:500 13px 'IBM Plex Sans',sans-serif;cursor:pointer;white-space:nowrap">${cmpOn ? "Hide compare" : "Compare mountains"}</button>`;
  if (phone) {
    const sum = back && !ahead.length ? `Closed until ${fmtTime(back)}, ${leadCause(shut)[2]}` : `${shutNow ? "Closed now" : `${hm(base + cur)}, ${plusMin(cur)} min`}, best ${best ? (best.lbl === "Now" ? "now" : best.lbl.replace("–", " to ")) : "n/a"}, ${flat ? "no slow hour ahead" : `worst ${worst.lbl.replace(/^Now/, "now").replace("–", " to ")}, ${plusMin(worst.val)}`}`;
    const body = `${strip}<div style="height:1px;background:#CBD3DB"></div>
      <div class="row" style="justify-content:space-between;align-items:baseline"><div style="font-size:16px;font-weight:600">${titleTxt}</div>${pick}</div>
      ${shutBox}${detBox}<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px">${stats.join("")}</div>${chart}${g70t}<div class="row" style="justify-content:flex-end">${cmpBtn}</div>${cmp}${note}`;
    return pmod("plan", dTitle, sum, body, "Your drive", 16);
  }
  return `<section class="card" style="display:flex;flex-direction:column;gap:18px" aria-label="Your drive">
    <div class="row" style="justify-content:space-between;align-items:flex-start;gap:16px"><div><h2 style="margin:0;font-size:20px;font-weight:600">Your drive ${dir === "W" ? "to" : "home from"} <button data-pick style="padding:0;border:0;background:none;font:inherit;color:inherit;cursor:pointer" aria-label="Change destination">${esc(M.name)} <span style="font-size:15px" aria-hidden="true">▾</span></button></h2><div style="font-size:14px;color:#4B5966;margin-top:2px">${dSub}</div></div>${dirSwitch(dir, false)}</div>
    ${strip}<div style="height:1px;background:#CBD3DB;margin:4px 0"></div>${shutBox}${detBox}
    <div style="display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:32px;align-items:start"><div style="grid-column:span 9;display:flex;flex-direction:column;gap:12px"><div class="row" style="justify-content:space-between"><div style="font-size:16px;font-weight:600">If you leave later: ${titleTxt.charAt(0).toLowerCase() + titleTxt.slice(1)}</div>${cmpBtn}</div>${chart}${g70t}${note}</div>
    <div style="grid-column:span 3;display:flex;flex-direction:column;gap:18px;padding-top:36px">${stats.join("")}</div></div>${cmp}</section>`;

}

// Crowd by hour for one mountain: estimated from the expected drive up until the crowd log has a season.
function crowdStrip(k, iso, hour, phone) {
  const hs = [8, 9, 10, 11, 12, 13, 14, 15], src = h => Math.max(5, Math.min(10, h - 2));
  const vals = hs.map(h => Math.max(0, expected(iso, "W", src(h)))), typ = hs.map(h => { const s = (D.model.slots || {})[`${pyDow(iso)}-${String(src(h)).padStart(2, "0")}00-W`]; return s ? s.median : 0; });
  const mx = Math.max(4, ...vals, ...typ), sv = vals.reduce((a, b) => a + b, 0), st = typ.reduce((a, b) => a + b, 0), dn = dayLong(iso), dt = dayInfo(iso).type;
  const usual = `a usual ${dt === "holiday" ? "holiday " : ""}${dn}`;
  const verdict = sv > st * 1.15 + 2 ? [`Busier than ${usual}`, "#8F5A00"] : sv < st * 0.85 - 2 ? [`Quieter than ${usual}`, "#1E7B45"] : [`About like ${usual}`, "#5B3FC4"];
  const Hh = phone ? 36 : 32, inner = Hh - 2;
  return `<div class="row" style="justify-content:space-between;align-items:baseline;gap:8px"><span class="kick">Crowd today by hour</span><span style="font-size:12px;font-weight:600;color:${verdict[1]};text-align:right">${verdict[0]}</span></div>
    <div style="display:flex;gap:4px">${hs.map((h, i) => `<div style="display:flex;flex-direction:column;align-items:center;gap:4px;flex:1"><div style="position:relative;width:100%;height:${Hh}px;display:flex;align-items:flex-end;${h === hour ? "outline:2px solid #0E1A24;outline-offset:1px;border-radius:3px" : ""}"><div class="${h < hour ? "" : "hatch"}" style="width:100%;height:${Math.max(3, Math.round(vals[i] / mx * inner))}px;border-radius:3px 3px 0 0;${h < hour ? "background:#6B4FD8" : "color:#6B4FD8"}"></div><span style="position:absolute;left:-1px;right:-1px;bottom:${Math.round(typ[i] / mx * inner) + 4}px;height:2px;background:#0E1A24;opacity:.85"></span></div><span style="font-size:11px;color:#4B5966">${clockS(h)}</span></div>`).join("")}</div>
    <span style="font-size:12px;color:#4B5966;margin-top:-6px">White tick is ${usual}. Lighter hours are forecast. Estimated from traffic into the base area until the crowd log has a season.</span>`;
}
const LOTS_ROAD = { copper: "CO 91 into the lots", abasin: "US 6 into the lots", winterpark: "US 40 into the lots", eldora: "Eldora Rd into the lots" };
const EV_NAME = (key, k) => ({ waits: "Lift waits", cameras: "Base-area cameras", parking: "Parking", last_mile: LOTS_ROAD[k], lifts: "Lifts open" })[key] || null;
const WAIT_FEEDS = ["copper", "eldora", "winterpark", "abasin"];
function evNow(key, k, n) {
  const s = n.signals || {};
  if (key === "waits") { const w = s.waits; return w ? `${w.avg} min average, ${w.detail}` : WAIT_FEEDS.includes(k) ? "reads 7 AM to 5 PM" : "no wait feed found yet"; }
  if (key === "cameras") { const c = s.cameras; if (!c) return CAMS_FOR_CROWD.includes(k) ? "counts from 7 AM to 5 PM" : "no usable camera yet";
    return `${c.n} ${c.n === 1 ? "person" : "people"}${c.cams > 1 ? ` on ${c.cams} cameras` : ""}${c.counts > 1 && c.latest !== c.n ? ` (middle of the last ${c.counts} counts; latest ${c.latest})` : ""}, ${CROWD_WORD[c.level].toLowerCase()}${c.mode === "normal" ? ` for ${MTS[k].name} (normal ${c.normal})` : `, provisional scale until day 3 (day ${Math.min(3, (c.days || 0) + 1)})`}`; }
  if (key === "parking") { const p = s.parking; return p ? `Lots ${(PARK_WORD[String(p.word).toLowerCase()] || p.word).toLowerCase()}, ${fmtTime(p.at)}` : k === "abasin" ? "reads from 6 AM to 6 PM" : "no public lot status"; }
  if (key === "last_mile") { const r = s.road; if (!r) return "no reading yet"; if (!r.live) return "no live TomTom data, not counted";
    const raw = r.ratio > 1.02 ? `+${pctUp(r.ratio)}%` : "moving freely";
    if (!r.ref) return `${raw}, ${fmtTime(r.at)}`;
    return r.weather ? `${raw}, ${r.ref.name} slow both ways, counted as weather` : r.ratio > 1.02 ? `${raw}, +${pctUp(r.corrected)}% after ${r.ref.name}'s weather` : raw; }
  if (key === "lifts") { const l = n.lifts; return l ? `${l.open} of ${l.total}${(n.why || []).some(w => / lifts$/.test(w)) ? ", few open, raises the level" : ""}` : "no report"; }
  return "not collected yet";
}
function evidence(k, cr) {
  const order = ["waits", "cameras", "parking", "last_mile", "lifts"];
  if (cr && cr.closed) return `<div class="row" style="justify-content:space-between;gap:8px"><span class="kick">Crowd: what it's based on</span><a href="#crowds" data-crgo="${k}" style="font-size:12px;font-weight:600;white-space:nowrap">Lifts, waits and cams ›</a></div><p style="margin:0;font-size:12px;color:#4B5966">Lifts are closed, so there's no crowd reading. Lift waits, cameras and the road into the lots are read again from ${clock(liftOpen(k, nowParts().iso) - 1.5)}.</p>`;
  if (cr && cr.now) { const rows = ((D.sources || {}).crowd_sources || []).filter(c => c.status !== "skipped" && EV_NAME(c.key, k)).sort((a, b) => order.indexOf(a.key) - order.indexOf(b.key))
      .map(c => `<li style="display:flex;justify-content:space-between;gap:12px;padding:6px 0;border-top:1px solid #CBD3DB;font-size:12px"><span style="color:#4B5966;white-space:nowrap">${esc(EV_NAME(c.key, k))}</span><span style="text-align:right">${esc(evNow(c.key, k, cr.now))}</span></li>`).join("");
    return `<div class="row" style="justify-content:space-between;gap:8px"><span class="kick">Crowd: what it's based on</span><a href="#crowds" data-crgo="${k}" style="font-size:12px;font-weight:600;white-space:nowrap">Lifts, waits and cams ›</a></div><ul style="margin:0;padding:0;list-style:none">${rows}</ul><div style="font-size:11px;color:#4B5966;margin-top:4px">Lift waits and cameras count three times, parking twice, the last mile once. Slowdown the pass shows in the other direction is taken off as weather.</div>`; }
  const rows = ((D.sources || {}).crowd_sources || []).filter(c => c.status !== "skipped" && EV_NAME(c.key, k)).sort((a, b) => order.indexOf(a.key) - order.indexOf(b.key)).map(c => { const cam = c.key === "cameras" ? camOf(k) : null;
    const pk = c.key === "parking" ? parkOf(k) : null;
    const txt = c.key === "cameras" ? (cam ? `${cam.n} ${cam.n === 1 ? "person" : "people"} in view${cam.cams > 1 ? ` across ${cam.cams} cameras` : ""}, ${fmtTime(cam.at)}` : (CAMS_FOR_CROWD.includes(k) ? "counts from 7 AM to 5 PM" : "no usable camera yet"))
      : c.key === "parking" ? (pk ? `Lots ${pk.word.toLowerCase()}, ${fmtTime(pk.at)}` : k === "abasin" ? "reads from 6 AM to 6 PM" : "no public lot status")
      : c.key === "last_mile" ? (cr ? `${cr.ratio > 1.02 ? "+" + Math.round((cr.ratio - 1) * 100) + "%" : "moving freely"}, ${fmtTime(cr.at)}` : "no reading yet")
      : c.key === "lifts" ? (statusOf(k).lifts ? `${statusOf(k).lifts} open` : "no report")
      : c.key === "waits" ? (WAIT_FEEDS.includes(k) ? "no reading in the last hour" : "no wait feed found yet") : "not collected yet";
    return `<li style="display:flex;justify-content:space-between;gap:12px;padding:6px 0;border-top:1px solid #CBD3DB;font-size:12px"><span style="color:#4B5966">${esc(EV_NAME(c.key, k))}</span><span style="text-align:right">${esc(txt)}</span></li>`; }).join("");
  return `<div class="row" style="justify-content:space-between;gap:8px"><span class="kick">Crowd: what it's based on</span><a href="#crowds" data-crgo="${k}" style="font-size:12px;font-weight:600;white-space:nowrap">Lifts, waits and cams ›</a></div><ul style="margin:0;padding:0;list-style:none">${rows}</ul>`;
}
// Road cameras for a mountain: the logger picks them by road and milepost on that mountain's own approach and checks every
// view each run (dashboard.json "cam_picks"). A view COtrip marks unavailable, or whose picture is hours old, is skipped.
function camsBlock(k, phone) {
  const P = D.cam_picks; if (!P) return `<div style="font-size:12px;color:#4B5966">Cameras show after the next update.</div>`;
  const picks = P[k] || [];
  if (!picks.length) return `<div style="font-size:12px;color:#4B5966">COtrip has no cameras on ${esc(MTS[k].name)}'s roads${MTS[k].eldora ? " (Boulder Canyon, Coal Creek or CO 119 near Nederland)" : ""}.</div>`;
  const up = picks.map(c => ({ c, v: c.views.find(v => v.ok && !/surface|roadway/i.test(v.name)) || c.views.find(v => v.ok) })).filter(x => x.v).slice(0, 2);
  const dn = picks.filter(c => !c.views.some(v => v.ok)).map(c => c.name.replace(/\s*:.*$/, "").replace(/ at .*$/, ""));
  const note = dn.length ? `<div style="font-size:12px;color:#4B5966">Down: ${esc(dn.join(", "))} (COtrip).</div>` : "";
  if (!up.length) return `<div style="font-size:12px;color:#4B5966">No working COtrip camera near ${esc(MTS[k].name)} right now.</div>${note}`;
  return `<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px">${up.map(({ c, v }) =>
    `<figure style="margin:0"><a href="${esc(v.url)}" target="_blank" rel="noopener"><img loading="lazy" src="${esc(v.url)}" alt="${esc(c.name)}" style="width:100%;height:${phone ? 96 : 100}px;object-fit:cover;border-radius:10px;background:#F3F5F7;display:block"></a><figcaption style="font-size:12px;color:#4B5966;margin-top:4px">${esc(c.name.replace(/\s*:.*$/, ""))}${c.views.length > 1 ? `, ${esc(v.name.toLowerCase())}` : ""}</figcaption></figure>`).join("")}</div>${note}`;
}
function nextBigDay(k) { let b = null; weekDays().slice(0, 3).forEach(iso => { const d = dayScore(k, iso); if (d && d.during >= 1 && (!b || d.during > b.during)) b = d; }); return b; }
function snowBlock(r) {
  const s = r.s, nb = nextBigDay(r.k);
  return `<div class="kick">Snow</div><div style="display:grid;grid-template-columns:110px 1fr;gap:6px 12px"><span style="color:#4B5966">Base (SNOTEL)</span><span>${s.depth != null ? s.depth + " in" : "n/a"}${s.temp != null ? ", " + Math.round(s.temp) + "°F" : ""}</span>${nb ? `<span style="color:#4B5966">${dayLong(nb.iso)}</span><span>${r1(nb.during)} in${nb.lo != null ? `, range ${r1(nb.lo)}–${r1(nb.hi)}` : ""}</span>` : ""}<span style="color:#4B5966">Quality</span><span>${esc(quality(s))}</span></div>`;
}
function whyBlock(r, i, R) {
  const s = r.s, cr = r.crowd, rc = roadCond(r.k), f = r.f;
  const rows = [["Snow", f.snow / 40, `${r1(s.new24 + s.fc24)} in`], ["Drive", 1 + f.drive / 15, plusMin(r.t.delay)], ["Wind", 1 + f.wind / 20, s.gust != null ? Math.round(s.gust) + " mph" : "n/a"],
    ["Crowd", 1 + f.crowd / 9, cr && cr.closed ? "closed" : cr && cr.level ? CROWD_WORD[cr.level] : "n/a"], [`${rc && rc !== "Dry" ? rc : "Dry"} roads`, 1 + f.roads / 9, f.roads ? String(f.roads).replace("-", "−") : "0"]];
  if (r.closed) rows.push(["Closures", 0, "−40"]);
  const bar = ([n, v, t]) => `<div class="row" style="font-size:12px"><span style="width:76px;color:#4B5966">${n}</span><span style="flex:1;height:6px;border-radius:3px;background:#CBD3DB"><span style="display:block;width:${Math.round(Math.max(0.03, Math.min(1, v)) * 100)}%;height:6px;border-radius:3px;background:#4B5966"></span></span><span style="width:52px;text-align:right">${esc(t)}</span></div>`;
  let line;
  if (i === 0 && R[1]) line = R[1].score === r.score ? `Tied with ${MTS[R[1].k].name} at ${r.score}; ${MTS[r.k].name} wins on the shorter drive.` : `${r.score - R[1].score} point${r.score - R[1].score > 1 ? "s" : ""} ahead of ${MTS[R[1].k].name}.`;
  else { const worst = [["wind", f.wind, `Gusts to ${Math.round(s.gust || 0)} mph pull it down`], ["drive", f.drive, `the drive is ${Math.round(r.t.delay)} min slow`], ["roads", f.roads, `${(rc || "snowy").toLowerCase()} roads cost it`], ["closure", f.closure, "a closure on the way"]].sort((a, b) => a[1] - b[1])[0];
    const lf = statusOf(r.k).lifts, [lo, la] = String(lf || "").split(" of ").map(Number); const few = la && lo / la < 0.2 ? `only ${lo} of ${la} lifts open` : "";
    line = worst[1] < -1 ? `${worst[2][0].toUpperCase() + worst[2].slice(1)}${few ? "; " + few : ""}.` : few ? `${few[0].toUpperCase() + few.slice(1)}.` : `Less snow than ${MTS[R[0].k].name}.`; }
  return `<div class="kick">Why it ranks ${["first", "second", "third", "fourth"][i] || "#" + (i + 1)}</div>${rows.map(bar).join("")}<span style="font-size:12px;color:#4B5966">${esc(line)}</span>`;
}
function renderMountains(R, dir, phone) {
  const st = D.status || {}, { iso, hour } = nowParts(), dk = dest();
  const sub = r => `${esc(MTS[r.k].route)}${r.k === dk ? ", your destination" : ""}`;
  const lifts = k => { const d = liftsDelta(k); return `${esc(statusOf(k).lifts || "n/a")}${d ? ` <span style="color:${d > 0 ? "#1E7B45" : "#B42318"};font-size:12px">${d > 0 ? "+" : "−"}${Math.abs(d)}</span>` : ""}`; };
  if (!phone) {
    const rows = R.map((r, i) => { const M = MTS[r.k], on = openMtn() === r.k, t = tripNow(r.k, dir), cr = r.crowd;
      return `<tr style="background:${on ? "#FFFFFF" : "transparent"}"><td class="sg" style="font-weight:600;color:#4B5966">${i + 1}</td>
        <td><button data-m="${r.k}" aria-expanded="${on}" style="display:flex;align-items:center;gap:10px;min-height:44px;padding:0;border:0;background:none;color:#0E1A24;font:inherit;text-align:left;cursor:pointer"><span class="pip mid" style="${on ? "" : "background:#1F5FA8"}" aria-hidden="true"></span><span><span class="sg" style="display:block;font-size:18px;font-weight:600">${esc(M.name)}</span><span style="display:block;font-size:12px;color:#4B5966">${sub(r)}</span></span></button></td>
        <td>${r1(r.s.new24)} in</td><td style="color:#1F5FA8;font-weight:600">${r1(r.s.fc24)} in</td><td>${lifts(r.k)}</td>
        <td style="white-space:nowrap">${meterBig(cr && cr.level, 8, 12)} <span style="margin-left:6px;color:#5B3FC4">${crowdWord(cr)}</span></td>
        <td style="white-space:nowrap"><span class="sg" style="font-weight:600">${hm(t.minutes)}</span> <span style="color:${TXT_T(tone(t.pct))};font-size:12px">${plusMin(t.delay)}</span></td>
        <td><div style="display:flex;flex-wrap:wrap;gap:6px">${flagChips(r, { crowd: false, short: true })}</div></td>
        <td><div class="row" style="gap:8px"><span style="flex:1;height:6px;border-radius:3px;background:#CBD3DB"><span style="display:block;width:${r.score}%;height:6px;border-radius:3px;background:#4B5966"></span></span><span>${r.score}</span></div></td></tr>` +
        (on ? `<tr style="background:#FFFFFF"><td colspan="9" style="border-top:0;padding:0 10px 18px 50px"><div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:24px">
          <div style="display:flex;flex-direction:column;gap:8px">${evidence(r.k, cr)}${crowdStrip(r.k, iso, hour, false)}</div>
          <div style="display:flex;flex-direction:column;gap:8px"><div class="kick">Cameras</div>${camsBlock(r.k, false)}</div>
          <div style="display:flex;flex-direction:column;gap:8px">${snowBlock(r)}</div>
          <div style="display:flex;flex-direction:column;gap:8px">${whyBlock(r, i, R)}</div></div></td></tr>` : ""); }).join("");
    return `<section class="card" style="display:flex;flex-direction:column;gap:8px;padding:24px 24px 12px" aria-label="Mountains"><div class="row" style="justify-content:space-between"><h2 class="sg" style="margin:0;font-size:20px;font-weight:600">Mountains</h2><span style="font-size:12px;color:#4B5966">Tap a mountain for details, ${esc(passLabel())}, lift reports at ${esc((st.checked || "").replace(/^.*, /, ""))}, <a href="#" data-settings>change passes</a></span></div>
      <div style="overflow-x:auto"><table class="mt2" style="width:100%;border-collapse:collapse;min-width:1040px"><thead><tr><th style="width:40px">#</th><th>Mountain</th><th>New 24 h</th><th>Next 24 h</th><th>Lifts</th><th>Crowd now</th><th>Drive now</th><th>Flags</th><th style="width:150px">Score</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
  }
  const cards = R.map((r, i) => { const M = MTS[r.k], on = openMtn() === r.k, t = tripNow(r.k, dir), cr = r.crowd;
    const head = `<button data-m="${r.k}" aria-expanded="${on}" style="display:flex;align-items:baseline;gap:12px;width:100%;min-height:48px;padding:0;border:0;background:none;color:#0E1A24;font:inherit;text-align:left;cursor:pointer"><span style="flex:1;min-width:0"><span class="sg" style="display:block;font-size:20px;font-weight:600">${i + 1}.&nbsp;${esc(M.name)}</span><span style="display:block;font-size:12px;color:#4B5966">${sub(r)}</span><span style="display:block;font-size:12px;color:#4B5966;white-space:nowrap">${r1(r.s.new24)}&nbsp;in new, ${r1(r.s.fc24)}&nbsp;in next 24&nbsp;h</span></span><span style="text-align:right"><span class="sg" style="display:block;font-size:20px;font-weight:600">${hm(t.minutes)}</span><span style="display:block;font-size:12px;color:${TXT_T(tone(t.pct))}">${plusMin(t.delay)}</span></span><span class="pip" style="${on ? "" : "background:#1F5FA8"}" aria-hidden="true"></span></button>`;
    const chips = `<div style="display:flex;flex-wrap:wrap;gap:6px">${flagChips(r)}</div>`;
    const det = on ? `<div style="display:flex;flex-direction:column;gap:12px"><div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px"><div><div class="kick">New 24 h</div><div style="font-weight:600">${r1(r.s.new24)} in</div></div><div><div class="kick">Next 24 h</div><div style="font-weight:600;color:#1F5FA8">${r1(r.s.fc24)} in</div></div><div><div class="kick">Lifts</div><div style="font-weight:600">${lifts(r.k)}</div></div></div>
      <div class="row" style="justify-content:space-between;padding:10px 12px;border-radius:12px;background:#F4F1FE;border:1px solid #CFC4F7"><div><div class="kick" style="color:#5B3FC4">Crowd now</div><div style="font-weight:600">${esc(crowdWhy(cr))}</div></div>${meterBig(cr && cr.level)}</div>${chips}
      <div style="border-top:1px solid #CBD3DB;padding-top:12px;display:flex;flex-direction:column;gap:12px">${evidence(r.k, cr)}${crowdStrip(r.k, iso, hour, true)}<div class="kick">Cameras</div>${camsBlock(r.k, true)}${snowBlock(r)}${whyBlock(r, i, R)}</div></div>` : chips;
    return `<article class="card" style="padding:14px 16px;display:flex;flex-direction:column;gap:10px;border-color:${on ? "#1F5FA8" : "#CBD3DB"}">${head}${det}</article>`; }).join("");
  const closed = UI.closed.has("mtn"), order = R.map(r => MTS[r.k].name);
  const sum = `${order[0]} first${order.length > 1 ? ", then " + order.slice(1).join(", ") : ""}, ${esc(passLabel())}, lifts at ${esc((st.checked || "").replace(/^.*, /, ""))}`;
  return `<section id="m-mtn" class="${closed ? "closed" : ""}" style="display:flex;flex-direction:column;gap:10px" aria-label="Mountains"><div class="card" style="padding:12px 16px"><button data-tog="mtn" aria-expanded="${!closed}" style="${HEADBTN}"><span style="flex:1;min-width:0"><span class="sg" style="display:block;font-size:20px;font-weight:600">Mountains</span><span style="display:block;font-size:12px;color:#4B5966;margin-top:2px">${sum}</span></span>${PIP()}</button></div><div class="mbody" style="display:flex;flex-direction:column;gap:10px">${cards}</div></section>`;
}
let CAMS = null;
function factorBars(f, vals) {
  const rows = [["Snow", f.snow / 40, vals.snow], ["Drive", 1 + f.drive / 15, vals.drive], ["Wind", 1 + f.wind / 20, vals.wind], ["Crowd", 1 + f.crowd / 9, vals.crowd], ["Snowy roads", 1 + f.roads / 9, vals.roads], ["Closures", f.closure ? 0 : 1, vals.closure]];
  return rows.map(([n, v, t]) => `<div class="fac"><span class="muted">${n}</span><span class="tk"><i class="${v < 0.5 && n !== "Snow" ? "neg" : ""}" style="width:${Math.round(Math.max(0.03, Math.min(1, v)) * 100)}%"></i></span><b style="text-align:right">${esc(t)}</b></div>`).join("");
}
// Destination picker: every open mountain with its drive now; the page's best pick is marked.
function renderPicker() {
  const R = ranked(), dk = dest(), dir = curDir();
  return `<div class="row" style="justify-content:space-between"><h2 class="sg" style="margin:0;font-size:20px;font-weight:600">${dir === "W" ? "Where are you going?" : "Where are you coming from?"}</h2><button class="ibtn" data-close aria-label="Close">✕</button></div>
    <div style="display:flex;flex-direction:column">${R.map((r, i) => { const t = tripNow(r.k, dir);
      return `<button data-dest="${r.k}" class="row" style="padding:12px 4px;border:0;border-top:1px solid #CBD3DB;background:${r.k === dk ? "#FFFFFF" : "none"};color:#0E1A24;font:inherit;text-align:left;cursor:pointer;border-radius:${r.k === dk ? "12px" : "0"}"><span style="flex:1"><span style="display:block;font-weight:600">${esc(MTS[r.k].name)}${i === 0 ? ` <span style="font-size:12px;color:#1F5FA8;font-weight:500">best pick</span>` : ""}</span><span style="display:block;font-size:12px;color:#4B5966">${esc(MTS[r.k].route)}, score ${r.score}</span></span><span class="sg" style="font-size:18px;font-weight:600">${hm(t.minutes)} <span style="font-size:12px;color:${TXT_T(tone(t.pct))}">${plusMin(t.delay)}</span></span></button>`; }).join("")}</div>
    <p style="margin:0;font-size:12px;color:#4B5966">Your pick sets the call, the planner and the map for this visit. Next time the page starts on its best pick again.</p>`;
}

// ---- Week -----------------------------------------------------------------------------------------------------
// Built from the approved boards (Week, Phone, Week, Desktop).
const dayName = iso => { const d = new Date(iso + "T12:00:00Z"); return `${d.toLocaleDateString("en-US", { timeZone: "UTC", weekday: "short" })} ${d.getUTCDate()}`; };
const dayTagShort = iso => { const t = dayInfo(iso).type; return t === "holiday" ? "Holiday" : t === "break" ? "School break" : t === "disrupted" ? "Storm" : ""; };
const leaveShort = iso => { const p = dayProfile(iso); return p.upPeak >= 10 && p.leaveH != null ? `Leave by ${p.leaveH % 12 || 12}` : "No rush"; };
const crowdBars = (n, w = 4, h = 8) => `<span style="display:inline-flex;gap:1px">${[1, 2, 3, 4].map(i => `<span style="width:${w}px;height:${h}px;border-radius:1px;background:${i <= n ? "#6B4FD8" : "#DDD6FB"}"></span>`).join("")}</span>`;
const trafficSource = iso => { const cov = (D.model.coverage || {})[`${pyDow(iso)}-amW`], t = dayInfo(iso).type;
  const logged = t === "typical" ? cov && (cov.n || 0) > 0 : (((D.model.day_types || {})[t] || {}).days || []).some(d => d < nowParts().iso);
  return logged ? "Profile" : "Estimate"; };
function bestRuns(days, best) {
  const runs = []; days.forEach(iso => { const k = best[iso] ? best[iso].k : null; const last = runs[runs.length - 1]; if (last && last.k === k) last.to = iso; else runs.push({ k, from: iso, to: iso }); });
  const wd = iso => new Date(iso + "T12:00:00Z").toLocaleDateString("en-US", { timeZone: "UTC", weekday: "short" });
  return runs.filter(r => r.k).map(r => `${MTS[r.k].name} ${wd(r.from)}${r.to !== r.from ? " to " + wd(r.to) : ""}`).join(", ");
}

function renderWeek() {
  const days = weekDays(); if (!days.length) return `<div class="card"><p style="margin:0;color:#4B5966">The 7-day outlook fills in after the next forecast run.</p></div>`;
  const S2 = {}; MKEYS.forEach(k => days.forEach(iso => { S2[k + iso] = isOpen(k) ? dayScore(k, iso) : null; }));
  const best = {}; days.forEach(iso => { best[iso] = MKEYS.map(k => S2[k + iso]).filter(Boolean).sort((a, b) => b.score - a.score)[0] || null; });
  if (!UI.weekDay || !days.includes(UI.weekDay)) UI.weekDay = days.reduce((a, iso) => (best[iso] && (!best[a] || best[iso].score > best[a].score)) ? iso : a, days[0]);
  const sel = UI.weekDay, phone = isPhone(), b = best[sel] ? best[sel].k : MKEYS[0];
  // Everything under the grid is one mountain on one day: the square you tapped (or your destination), else the day's best.
  const mine = UI.dest && isOpen(UI.dest) && S2[UI.dest + sel] ? UI.dest : b;
  const grid = weekGrid(days, S2, best, sel, phone, mine);
  const call = weekCall(sel, mine, S2, phone, b), plan = weekPlanner(sel, mine, phone), crowd = weekCrowd(sel, mine, phone), g70 = renderGoi70Day(sel, phone), why = weekWhy(sel, S2, best, phone, mine), others = weekOthers(sel, S2, best, phone, mine);
  const foot = `<footer style="font-size:12px;color:#4B5966;padding:4px 4px 0">Snow: NWS plus 4 models. Traffic: the logger's model of past days like this one. Crowd: estimated from traffic until the crowd log has a season. <a href="#data">About this dashboard</a></footer>`;
  if (phone) return `${grid}${call}${why}${plan}${crowd}${others}${foot}`;
  // Desktop: side-by-side pairs in equal columns, each pair the same height (no tall column next to a short one).
  // A card without a partner spans the row.
  const pair = (a, z) => a && z ? a + z : (a || z) ? `<div style="grid-column:1 / -1;display:flex;flex-direction:column">${a || z}</div>` : "";
  const inner = h => h.replace(/^\s*<section[^>]*>/, "").replace(/<\/section>\s*$/, "");
  const pick = `<section class="card" style="display:flex;flex-direction:column;gap:14px" aria-label="${dayLong(sel)}'s pick">${inner(call)}${why ? `<div style="height:1px;background:#CBD3DB;margin:6px 0"></div>${inner(why)}` : ""}</section>`;
  return `${grid}${pick}<div style="display:grid;grid-template-columns:minmax(0,7fr) minmax(0,5fr);gap:20px;align-items:stretch">${plan}${crowd}</div>${others}${foot}`;
}
function weekKey(phone) {
  const sq = (bg, ring) => `<span style="width:12px;height:12px;border-radius:3px;background:${bg};${ring || ""}"></span>`;
  if (phone) return `<div style="display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;color:#4B5966;padding-top:4px"><span style="display:inline-flex;align-items:center;gap:6px">${sq("transparent", "border:2px solid #2E9D5B;box-sizing:border-box")}Best pick</span><span style="display:inline-flex;align-items:center;gap:6px"><span style="width:14px;height:4px;border-radius:2px;background:#C97F00"></span>Rush on the drive</span><span>Inches of new snow. Crowd, in <b style="color:#5B3FC4">violet</b> under the date, is one estimate for the day; none means light.</span></div>`;
  return `<div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px 18px;font-size:13px;color:#4B5966"><span style="display:inline-flex;align-items:center;gap:6px">${["#CFE1F4", "#9EC3EA", "#2F6FB8"].map(c => sq(c)).join("")}New snow</span><span style="display:inline-flex;align-items:center;gap:6px"><span style="color:#5B3FC4">Light</span>Crowd estimate for the day, under each date</span><span style="display:inline-flex;align-items:center;gap:6px"><span style="width:14px;height:4px;border-radius:2px;background:#C97F00"></span>Rush on the drive</span><span style="display:inline-flex;align-items:center;gap:6px">${sq("transparent", "border:3px solid #2E9D5B;box-sizing:border-box")}Best pick</span><span style="display:inline-flex;align-items:center;gap:6px">${sq("transparent", "outline:2px solid #0E1A24;outline-offset:-2px")}Shown below</span><span>Days 4 to 7 are rough guesses.</span></div>`;
}
// Seven-day grid, approved Dec 1: snow number on a blue ramp, the crowd word in violet (phone: only when busy),
// an amber bar only when the drive has a rush, the day's best in a green border, the square shown below in ink.
const snowTxt = n => n >= 6 ? "#FFFFFF" : "#0E1A24";
function weekGrid(days, S2, best, sel, phone, mine) {
  const cellData = (k, iso) => { const r = S2[k + iso]; if (!r) return null; const t = tone(r.drivePeak / MTS[k].base); return { r, t, snow: Math.round(r.snow), ring: best[iso] && best[iso].k === k, cr: crowdEst(iso) }; };
  const rushBar = (t, w) => t === "a" || t === "r" ? `<span title="Rush on the drive" style="display:inline-block;width:${w}px;height:4px;border-radius:2px;background:${TONE[t]}"></span>` : "";
  const cell = (k, iso, phone) => { const c = cellData(k, iso);
    if (!c) return `<span style="display:flex;align-items:center;justify-content:center;box-sizing:border-box;height:${phone ? 50 : 70}px;border-radius:8px;border:1px dashed #B7C1CB;font-size:12px;color:#4B5966">Closed</span>`;
    const me = iso === sel && k === mine, rush = c.t === "a" || c.t === "r", fg = snowTxt(c.snow), bg = snowBg(c.snow);
    // Every square is the same size: the border is always there, green for the day's best, grey on a dry day, else the fill.
    const edge = c.ring ? "#2E9D5B" : c.snow === 0 ? "#CBD3DB" : bg;
    const tag = !phone && c.ring ? `<span style="position:absolute;top:-3px;right:-3px;background:#2E9D5B;color:#FFFFFF;font-size:12px;font-weight:600;padding:0 6px;border-radius:0 8px 0 8px">Best</span>` : "";
    return `<button data-wcell="${k}|${iso}" aria-label="${esc(MTS[k].name)} ${dayName(iso)}: ${c.snow} in, crowd ${CROWD_WORD[Math.max(1, c.cr)].toLowerCase()}${rush ? ", rush on the drive" : ""}${c.ring ? ", best pick" : ""}${me ? ", shown below" : ""}" title="${esc(MTS[k].name)} ${dayName(iso)}: score ${c.r.score}" style="position:relative;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;box-sizing:border-box;min-width:0;height:${phone ? 50 : 70}px;padding:0;border:${phone ? 2 : 3}px solid ${edge};${me ? "outline:2px solid #0E1A24;outline-offset:2px;" : ""}border-radius:8px;background:${bg};color:${fg};font:inherit;cursor:pointer">${tag}<span style="font-size:${phone ? 19 : 22}px;font-weight:600;line-height:1;position:relative">${c.snow}<span style="position:absolute;left:100%;top:0">″</span></span>${rush ? rushBar(c.t, phone ? 18 : 22) : ""}</button>`; };
  // Crowd is one estimate for the whole day, so it's said once beside the date, not in all four squares (Dec 4, Ian).
  const dayCrowd = iso => crowdEst(iso) >= 2 ? CROWD_WORD[crowdEst(iso)] : "";
  if (phone) {
    const head = `<div></div>${MKEYS.map(k => `<span style="font-size:13px;font-weight:600;text-align:center">${esc(MTS[k].short)}</span>`).join("")}`;
    const rows = days.map(iso => { const on = iso === sel, tag = dayTagShort(iso), lv = leaveShort(iso), rush = /Leave/i.test(lv), cw = dayCrowd(iso);
      return `<button data-day="${iso}" aria-label="${dayName(iso)}${on ? ", selected" : ""}" style="display:flex;flex-direction:column;justify-content:center;line-height:1.2;padding:0;border:0;background:none;color:#0E1A24;font:inherit;text-align:left;cursor:pointer"><span style="font-weight:${on ? 600 : 500}${on ? ";text-decoration:underline;text-underline-offset:3px" : ""}">${dayName(iso)}</span>${cw ? `<span style="font-size:12px;font-weight:600;color:#5B3FC4">${cw}</span>` : ""}${tag ? `<span style="font-size:12px;color:#8F5A00">${tag}</span>` : ""}${rush ? `<span style="font-size:12px;color:#8F5A00">${lv}</span>` : ""}</button>${MKEYS.map(k => cell(k, iso, true)).join("")}`; }).join("");
    const body = `<div style="display:grid;grid-template-columns:72px repeat(4,minmax(0,1fr));gap:8px 6px;align-items:center">${head}${rows}</div>${weekKey(true)}`;
    const closed = UI.closed.has("days");
    return `<section class="card${closed ? " closed" : ""}" id="m-days" style="display:flex;flex-direction:column;gap:12px" aria-label="Seven days"><button data-tog="days" aria-expanded="${!closed}" style="${HEADBTN}"><span style="flex:1;min-width:0"><span style="display:block;font-size:18px;font-weight:600">Seven days</span><span style="display:block;font-size:14px;color:#4B5966;margin-top:2px">Tap a square for that mountain that day.</span></span>${PIP()}</button><div class="mbody">${body}</div></section>`;
  }
  const cols = `grid-template-columns:150px repeat(${days.length},minmax(0,1fr));gap:8px`;
  const heads = days.map((iso, i) => { const on = iso === sel, tag = dayTagShort(iso), lv = leaveShort(iso); return `<button data-day="${iso}" style="display:flex;flex-direction:column;align-items:center;gap:1px;padding:6px 4px;border-radius:8px;background:none;border:0;color:#0E1A24;line-height:1.3;font:inherit;cursor:pointer"><span style="font-weight:600${on ? ";text-decoration:underline;text-underline-offset:4px" : ""}">${dayName(iso)}</span><span style="font-size:13px;color:${/Leave/i.test(lv) ? "#8F5A00" : "#4B5966"}">${lv || "&nbsp;"}</span><span style="font-size:13px;color:#5B3FC4;font-weight:600;min-height:17px">${dayCrowd(iso) || `<span style="font-weight:400">Light</span>`}</span><span style="font-size:12px;color:${tag ? "#8F5A00" : "#4B5966"};min-height:17px">${tag || (i > 2 ? "Rough guess" : "")}</span></button>`; }).join("");
  const rows = MKEYS.map(k => `<div style="display:grid;${cols};align-items:center"><button data-dest="${k}" style="display:flex;flex-direction:column;line-height:1.3;padding:0;border:0;background:none;color:#0E1A24;font:inherit;text-align:left;cursor:pointer"><span style="font-size:16px;font-weight:600">${esc(MTS[k].name)}</span><span style="font-size:13px;color:#4B5966">${esc(MTS[k].way)}</span></button>${days.map(iso => cell(k, iso, false)).join("")}</div>`).join("");
  return `<section class="card" style="display:flex;flex-direction:column;gap:12px" aria-label="Seven days"><div><h2 style="margin:0;font-size:20px;font-weight:600">Seven days</h2><div style="font-size:14px;color:#4B5966;margin-top:2px">Best pick: ${esc(bestRuns(days, best))}. Tap a square to see that mountain that day.</div></div><div style="overflow-x:auto;padding:5px;margin:-5px"><div style="min-width:980px;display:flex;flex-direction:column;gap:8px"><div style="display:grid;${cols}"><span></span>${heads}</div>${rows}</div></div>${weekKey(false)}</section>`;
}
function weekVerdict(iso, b, S2) {
  const p = dayProfile(iso, b), r = S2[b + iso], info = dayInfo(iso), weekend = pyDow(iso) >= 5, off = isOffDay(iso);
  if (!r) return "Nothing's open that day.";
  if (r.snow >= 6 && !(weekend || off)) return "Powder on a weekday. Call in sick.";
  if ((weekend || off) && (info.type === "holiday" || info.type === "break")) return p.upPeak < 10 ? "Everybody's off, but the roads should be fine." : `Everybody's off. ${p.leave} or keep your ass at home.`;
  if (r.snow >= 6) return `Powder day incoming. ${p.leave === "No rush going up" ? "Set an alarm." : p.leave + "."}`;
  if (p.upPeak >= 25) return `${p.leave} or don't bother.`;
  if (!weekend && !off) return r.snow >= 3 ? "Fresh snow on a weekday. Call in sick." : "Empty roads, empty lifts.";
  return r.snow >= 1 ? "Should be a good one. Go get it." : "Old snow, normal traffic. Groomer day.";
}
// How sure the model is for one mountain on one day, as three small 4-step meters (details on hover or tap).
// Snow: days out plus whether the models agree. Traffic: how many past days like this one are logged. Crowd: still an estimate.
function weekConfidence(k, iso, r) {
  const out = Math.round((Date.parse(iso + "T12:00:00Z") - Date.parse(nowParts().iso + "T12:00:00Z")) / 864e5);
  const snow = r ? Math.max(1, Math.min(4, (out <= 1 ? 3 : out <= 3 ? 2 : 1) + (r.agree ? 1 : 0))) : 1;
  const snowWhy = `${out === 0 ? "today" : out === 1 ? "tomorrow" : out + " days out"}, ${r && r.n ? `${r.n} models ${r.agree ? "agree" : "disagree"}` : "few models"}`;
  const t = baseType(iso), dow = pyDow(iso), cov = D.model.coverage || {};
  const n = t === "typical" ? Math.min(((cov[`${dow}-amW`] || {}).n || 0), ((cov[`${dow}-pmE`] || {}).n || 0)) : (((D.model.day_types || {})[t] || {}).windows || 0);
  const traffic = MTS[k].eldora ? 1 : n >= 6 ? 4 : n >= 3 ? 3 : n >= 1 ? 2 : 1;
  const trafficWhy = MTS[k].eldora ? "no hourly history for Eldora yet" : `${n} ${t === "typical" ? dayLong(iso) : t} ${n === 1 ? "day" : "days"} logged${n < 6 ? " of 6" : ""}`;
  const m = (lbl, v, why) => `<span class="ki kl" tabindex="0" role="button" aria-label="${lbl} confidence ${v} of 4: ${esc(why)}" style="display:inline-flex;align-items:center;gap:6px"><span style="font-size:12px;color:#4B5966">${lbl}</span><span style="display:inline-flex;gap:2px">${[1, 2, 3, 4].map(i => `<span style="width:6px;height:${6 + i * 2}px;align-self:flex-end;border-radius:1px;background:${i <= v ? "#1F5FA8" : "#C5CDD5"}"></span>`).join("")}</span><span class="tt" role="tooltip">${esc(why)}</span></span>`;
  return `<div style="display:flex;flex-direction:column;gap:4px"><span class="kick">Confidence</span><div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px">${m("Snow", snow, snowWhy)}${m("Traffic", traffic, trafficWhy)}${m("Crowd", 1, "estimated from traffic until the crowd log has a season")}</div></div>`;
}
function weekCall(iso, b, S2, phone, bestK) {
  const line = weekVerdict(iso, b, S2), p = dayProfile(iso, b), lh = p.leaveH, r = S2[b + iso];
  const q = r ? (r.tmax != null && r.tmax <= 30 ? "cold and light" : r.tmax != null && r.tmax >= 36 ? "warm and heavy" : "medium density") : "";
  const peakH = Object.keys(p.up).map(Number).reduce((a, h) => p.up[h] > p.up[a] ? h : a, 5);
  const why = !r ? "" : `${r.snow >= 6 ? `Powder day: ${r1(r.snow)} in at ${MTS[b].name}, ${q}.` : r.snow >= 1 ? `${r1(r.snow)} in at ${MTS[b].name}, ${q}.` : `No new snow at ${MTS[b].name}.`} ${p.upPeak >= 5 ? `The drive up peaks at +${Math.round(p.upPeak)} min around ${clock(peakH)}.` : "The drive up should stay clear."}`;
  const homeH = Object.keys(p.home).map(Number).find(h => p.home[h] >= 15), homeAfter = Object.keys(p.home).map(Number).filter(h => p.home[h] >= 15).pop();
  const tags = dayTags(iso).filter(t => !/blackout/i.test(t)).map(t => `<span class="chip">${esc(t.replace(/:\s*/, " ").replace(/\s*\(.*\)$/, "").replace(/^School break Colorado$/, "Colorado school break"))}</span>`);
  ((D.model.pass_blackouts) || []).forEach(pb => (pb.dates || []).forEach(([a, z]) => { if (iso >= a && iso <= z) { const nm = (pb.pass || "").toLowerCase(), mine = nm.includes("ikon") ? S.passes.ikon : nm.includes("epic") ? S.passes.epic : false; tags.push(`<span class="chip" style="color:#4B5966">${esc(pb.pass.replace(" Base and Session", ""))} blackout${mine ? "" : " (not your pass)"}</span>`); } }));
  const big = phone ? 20 : 24, st = (k, v, s, c) => `<div><div class="kick">${k}</div><div style="font-size:${phone ? 22 : 30}px;font-weight:600;line-height:1.15">${v}</div><div style="font-size:12px;color:${c}">${s}</div></div>`;
  const stats = `<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;padding:${phone ? "10px 0" : "0"}">
    ${st("Go to", esc(phone ? MTS[b].short : MTS[b].name), `crowd ${CROWD_WORD[crowdEst(iso)].toLowerCase()}`, "#5B3FC4")}
    ${st("Leave", lh != null && p.upPeak >= 10 ? `By ${clock(lh)}` : "Any time", lh != null && p.upPeak >= 10 ? `${plusMin(p.up[lh] || 0)} min then` : "no rush", "#4B5966")}
    ${st("Home", homeH != null ? `By ${clock(homeH).replace("12 PM", "noon")}` : "Any time", homeAfter != null ? `or after ${clock(homeAfter + 1)}` : "no rush", "#4B5966")}</div>`;
  const chips = tags.length ? `<div style="display:flex;flex-wrap:wrap;gap:6px">${tags.join("")}</div>` : "";
  const conf = weekConfidence(b, iso, r);
  const kick = `<span class="kick">${dayLong(iso)}, ${esc(MTS[b].name)}${bestK && bestK !== b ? ` (the best pick is ${esc(MTS[bestK].name)})` : ", the best pick"}</span>`, h1 = `<h1 style="margin:0;font-size:${phone ? 28 : 40}px;line-height:1.1;font-weight:600;letter-spacing:-0.02em">${esc(line)}</h1>`;
  const whyP = why ? `<p style="margin:0;color:#2C3A47${phone ? "" : ";font-size:16px"}">${esc(why)}</p>` : "";
  if (!phone) return `<section class="card" style="display:flex;flex-direction:column;gap:16px" aria-label="${dayLong(iso)}'s call"><div style="display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:40px;align-items:end"><div style="grid-column:span 7;display:flex;flex-direction:column;gap:8px">${kick}${h1}${whyP}</div><div style="grid-column:span 5">${stats}</div></div>${conf}${chips}</section>`;
  const closed = UI.closed.has("wcall");
  return `<section class="card${closed ? " closed" : ""}" id="m-wcall" style="background:#FFFFFF;border-color:#CBD3DB;display:flex;flex-direction:column;gap:10px;padding:16px" aria-label="${dayLong(iso)}'s call"><button data-tog="wcall" aria-expanded="${!closed}" style="display:flex;align-items:flex-start;gap:12px;width:100%;min-height:44px;padding:0;border:0;background:none;color:#0E1A24;font:inherit;text-align:left;cursor:pointer"><span style="flex:1;min-width:0;display:flex;flex-direction:column;gap:10px">${kick}${h1}</span>${PIP("k")}</button><div class="mbody" style="display:flex;flex-direction:column;gap:10px">${whyP}${stats}${conf}${chips}</div></section>`;
}
function weekPlanner(iso, b, phone) {
  const dir = UI.weekDir, M = MTS[b], vals = [...Array(24).keys()].map(h => r1(expected(iso, dir, h, b))), p = dayProfile(iso, b);
  const win = dir === "W" ? [5, 6, 7, 8, 9, 10] : [11, 12, 13, 14, 15, 16, 17, 18];
  const worst = win.reduce((a, h) => vals[h] > vals[a] ? h : a, win[0]);
  const at = UI.weekHour != null ? UI.weekHour : dir === "W" ? (p.upPeak >= 10 && p.leaveH != null ? p.leaveH : win.reduce((a, h) => vals[h] < vals[a] ? h : a, win[0])) : win.reduce((a, h) => vals[h] < vals[a] - 0.5 ? h : a, win[0]);
  // Clear: before the road starts to build (up), or after it settles (home).
  const quiet = h => vals[h] < 3;
  let clear;
  if (dir === "W") { const firstBusy = [...Array(24).keys()].find(h => h >= 4 && !quiet(h)); clear = firstBusy == null ? ["All morning", 0] : [`Before ${firstBusy % 12 || 12}`, Math.max(0, ...[...Array(firstBusy).keys()].map(h => vals[h]).slice(-1))]; }
  else { const lastBusy = [...Array(24).keys()].filter(h => h >= 11 && !quiet(h)).pop(); clear = lastBusy == null ? ["All afternoon", 0] : [`After ${clock(lastBusy + 1).replace(":00", "").replace(/ (AM|PM)$/, "")}`, vals[Math.min(23, lastBusy + 1)]]; }
  const big = phone ? 20 : 24, st = (k, v, s, c) => `<div><div class="kick">${k}</div><div class="sg" style="font-size:${big}px;font-weight:600">${v}</div><div style="font-size:12px;color:${c}">${s}</div></div>`;
  const stats = [st(`At ${clock(at)}`, hm(M.base + vals[at]), `${plusMin(vals[at])} min`, TXT_T(tone(vals[at] / M.base))), st("Clear", clear[0], `${plusMin(clear[1])} min`, "#1E7B45"),
    st("Worst", vals[worst] < 1 ? "None" : clock(worst), `${plusMin(vals[worst])} min`, TXT_T(tone(vals[worst] / M.base)))];
  const mx = Math.min(60, Math.max(15, Math.ceil(Math.max(...vals) * 1.2 / 15) * 15)), Hp = phone ? 96 : 120;
  const bars = `<div style="display:grid;grid-template-columns:${phone ? 28 : 34}px minmax(0,1fr);column-gap:8px"><div style="height:${Hp}px;display:flex;flex-direction:column;justify-content:space-between;font-size:12px;color:#4B5966;text-align:right"><span>+${mx}</span><span>+${mx / 2}</span><span>0</span></div>
    <div style="position:relative;height:${Hp}px;display:flex;align-items:flex-end;gap:${phone ? 3 : 4}px;border-bottom:1px solid #A3ADB7;background-image:linear-gradient(#E6EAEE 1px,transparent 1px);background-size:100% 50%">${vals.map((m, h) => { const c = TONE[tone(m / M.base)];
    return `<div data-wh="${h}" title="${clock(h)}: ${plusMin(m)} min" style="flex:1;height:100%;display:flex;align-items:flex-end;cursor:pointer"><div class="hatch" style="width:100%;height:${Math.max(3, Math.round(Math.min(m, mx) / mx * Hp))}px;border-radius:2px 2px 0 0;color:${c};outline:${h === at ? "2px solid #0E1A24" : "none"};outline-offset:1px"></div></div>`; }).join("")}</div>
    <div></div><div class="row" style="justify-content:space-between;font-size:12px;color:#4B5966;margin-top:6px">${phone ? "<span>12a</span><span>6a</span><span>12p</span><span>6p</span><span>12a</span>" : "<span>12 AM</span><span>6 AM</span><span>Noon</span><span>6 PM</span><span>12 AM</span>"}</div></div>`;
  const src = trafficSource(iso), tag = (dayTags(iso)[0] || "").replace(/[:;(].*$/, "").trim();
  const other = dir === "W" ? "E" : "W", ov = [...Array(24).keys()].map(h => expected(iso, other, h, b)), ow = (other === "W" ? [5, 6, 7, 8, 9, 10] : [11, 12, 13, 14, 15, 16, 17, 18]);
  const owH = ow.reduce((a, h) => ov[h] > ov[a] ? h : a, ow[0]);
  const note = `Tap any bar to plan that hour. All forecast, so every bar is lighter. ${src === "Estimate" ? `Estimate: ${tag ? `no ${tag} logged yet` : `few ${dayLong(iso)}s logged yet`}.` : `From logged ${dayLong(iso)}s.`}${phone ? "" : ` ${other === "E" ? "Heading home" : "Going up"}, the worst is ${plusMin(ov[owH])} min around ${clock(owH)}.`}${M.eldora ? " Eldora uses a rough Boulder Canyon pattern until its route has a season logged." : ""}`;
  const g70w = M.eldora ? "" : g70Track(iso, dir, phone);
  const seg = (d, n) => `<button data-wdir="${d}" style="height:32px;padding:0 ${phone ? 12 : 14}px;border:0;border-radius:6px;background:${dir === d ? "#0E1A24" : "none"};color:${dir === d ? "#FFFFFF" : "#4B5966"};font:${dir === d ? 600 : 500} 12px 'IBM Plex Sans';cursor:pointer">${n}</button>`;
  const toggle = `<div role="group" aria-label="Direction" style="display:flex;gap:2px;background:#EEF1F4;border-radius:8px;padding:3px">${seg("W", phone ? "Up" : "Going up")}${seg("E", phone ? "Home" : "Heading home")}</div>`;
  const sum = `${dir === "W" ? (p.upPeak >= 10 ? `${p.leave}, ${plusMin(vals[at])} min` : "No rush going up") : `Best ${clock(at)}`}, worst ${clock(worst)}, ${plusMin(vals[worst])}`;
  if (phone) return pmod("wplan", `${dayLong(iso)} to ${esc(M.name)}`, esc(sum), `<div class="row" style="justify-content:space-between">${toggle}</div><div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px">${stats.join("")}</div>${bars}${g70w}<p style="margin:0;font-size:12px;color:#4B5966">${esc(note)}</p>`, `${dayLong(iso)} departure planner`);
  return `<section class="card" style="display:flex;flex-direction:column;gap:14px;padding:20px 24px" aria-label="${dayLong(iso)} departure planner"><div class="row" style="justify-content:space-between;flex-wrap:wrap;gap:12px"><h2 style="margin:0;font-size:20px;font-weight:600">${dayLong(iso)}, ${dir === "W" ? `Coors to ${esc(M.name)}` : `${esc(M.name)} to Coors`}</h2>${toggle}</div>
    <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px">${stats.join("")}</div><div style="display:flex;flex-direction:column;gap:10px">${bars}${g70w}</div><p style="margin:0;font-size:13px;color:#4B5966">${esc(note)}</p></section>`;
}
function weekCrowd(iso, b, phone) {
  const k = UI.crowdM || b, M = MTS[k], open = liftOpen(k, iso), close = M.close;
  // Arrivals estimate: the expected drive up about 2 hours earlier, on the 24-hour axis. Typical: the same weekday with no holiday lift.
  const src = h => Math.max(5, Math.min(10, h - 2)), lift = liftFor(iso);
  const fc = [...Array(24).keys()].map(h => h < Math.floor(open) - 1 || h > close ? 0 : Math.max(0, expected(iso, "W", src(h))) + 3);
  const ty = fc.map(v => v ? (v - 3) / lift + 3 : 0);
  const mx = Math.max(6, ...fc, ...ty), X = h => h * 10 + 5, Y = v => (80 - v / mx * 72).toFixed(1);
  const hrs = [...Array(24).keys()].filter(h => h >= Math.floor(open) - 1 && h <= close);
  const path = arr => hrs.map((h, i) => (i ? "L" : "M") + X(h) + " " + Y(arr[h])).join("");
  const line = path(fc), area = line + `L${X(hrs[hrs.length - 1])} 80L${X(hrs[0])} 80Z`, band = path(ty) + `L${X(hrs[hrs.length - 1])} 80L${X(hrs[0])} 80Z`;
  const peakV = Math.max(...fc), pk = hrs.filter(h => fc[h] >= peakV * 0.85), pa = pk[0], pz = pk[pk.length - 1] + 1;
  const quietH = hrs.find(h => h > pz && fc[h] < peakV * 0.5);
  const p = dayProfile(iso, b), driveH = Object.keys(p.up).map(Number).reduce((a, h) => p.up[h] > p.up[a] ? h : a, 5), lh = p.leaveH;
  const vs = fc.reduce((a, b) => a + b, 0) > ty.reduce((a, b) => a + b, 0) * 1.1 ? ["Busier than usual", "#8F5A00"] : ["About usual", "#5B3FC4"];
  const pct = h => (h * 10 / 2.4).toFixed(2) + "%", lab = h => h % 1 ? `${Math.floor(h) % 12 || 12}:30${h < 12 ? "a" : "p"}` : clockS(h);
  const peakTxt = `${pa % 12 || 12} to ${pz % 12 || 12}`, typTxt = `Typical ${isOffDay(iso) ? "holiday " : ""}${dayLong(iso)}`;
  const say = lh != null && p.upPeak >= 10 ? `Leave by ${lh % 12 || 12} and you are on the lift before the lines build at ${pa % 12 || 12}.` : `No real rush. Lines are longest from ${peakTxt}.`;
  const tabs = `<div role="tablist" aria-label="Mountain" style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px">${MKEYS.map(kk => { const on = kk === k; return `<button role="tab" aria-selected="${on}" data-cm="${kk}" style="min-height:36px;padding:0 4px;border-radius:999px;border:1px solid ${on ? "#6B4FD8" : "#C5CDD5"};background:${on ? "#EEEAFD" : "transparent"};color:${on ? "#0E1A24" : "#4B5966"};font:inherit;font-size:12px;font-weight:600;white-space:nowrap;cursor:pointer">${esc(MTS[kk].short)}</button>`; }).join("")}</div>`;
  const big = phone ? 20 : 22, st = (kk, v, s, c) => `<div><div class="kick">${kk}</div><div class="sg" style="font-size:${big}px;font-weight:600">${v}</div><div style="font-size:12px;color:${c}">${s}</div></div>`;
  const stats = `<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px">${st("Peak", peakTxt, vs[0], vs[1])}${st("Lift lines", "n/a", "no wait data yet", "#4B5966")}${st("Quiet", quietH != null ? `After ${quietH % 12 || 12}` : "Late", "shorter waits", "#4B5966")}</div>`;
  // Crowd by hour as cells (Dec 1, Ian: the area chart was impossible to read). Same cells and key as the Crowds tab: the
  // forecast and a usual day, lift hours only. Each hour steps down from the day's level by its share of the peak.
  const lvD = Math.max(1, crowdEst(iso)), tyRatio = ty.reduce((a, v) => a + v, 0) / (fc.reduce((a, v) => a + v, 0) || 1);
  const lvT = Math.max(1, Math.min(4, Math.round(lvD * tyRatio))), tyPk = Math.max(...ty) || 1;
  const cellHs = hrs.filter(h => h >= Math.floor(open) && h < Math.ceil(close));
  const lvAt = (arr, pkV, top) => h => arr[h] ? Math.max(1, Math.min(4, Math.round(top * arr[h] / pkV))) : null;
  const fL = lvAt(fc, peakV, lvD), tL = lvAt(ty, tyPk, lvT), ch = phone ? 22 : 26;
  const chart = `<div style="display:grid;grid-template-columns:${phone ? 44 : 64}px repeat(${cellHs.length},minmax(0,1fr));gap:${phone ? 3 : 4}px;align-items:center;font-size:12px;color:#4B5966"><span></span>${cellHs.map(h => `<span style="text-align:center">${clockS(h)}</span>`).join("")}
    <span style="color:#0E1A24;font-weight:600">${phone ? dayLong(iso).slice(0, 3) : dayLong(iso)}</span>${cellHs.map(h => lvCell(fL(h), ch)).join("")}
    <span>${phone ? "Usual" : `Usual ${dayLong(iso).slice(0, 3)}`}</span>${cellHs.map(h => lvCell(tL(h), ch)).join("")}</div>${lvKey()}`;
  const body = `${tabs}${stats}${chart}<p style="margin:0;font-weight:600">${esc(say)}</p><p style="margin:0;font-size:12px;color:#4B5966">Estimated from traffic into each base area. The usual day comes from past traffic until the crowd log has a full season.</p>`;
  const chip = `<span class="chip" style="border-color:#CFC4F7;color:#5B3FC4">Estimate</span>`;
  if (phone) return pmod("wcrowd", `Crowd ${dayLong(iso)}`, `${esc(M.short)}: peak ${peakTxt}`, `<div class="row" style="justify-content:space-between;align-items:baseline;gap:8px">${chip}</div>${body}`, `${dayLong(iso)} crowd forecast`);
  return `<section class="card" style="display:flex;flex-direction:column;gap:12px;padding:20px 24px" aria-label="${dayLong(iso)} crowd forecast"><div class="row" style="justify-content:space-between;align-items:baseline;gap:8px"><h2 class="sg" style="margin:0;font-size:22px;font-weight:600">Crowd ${dayLong(iso)}</h2>${chip}</div>${body}</section>`;
}
function weekWhy(iso, S2, best, phone, mk) {
  const b = (mk && S2[mk + iso]) || best[iso]; if (!b) return "";
  const rs = MKEYS.map(k => S2[k + iso]).filter(Boolean).sort((x, y) => y.score - x.score), rank = rs.findIndex(x => x.k === b.k) + 1, nxt = rank === 1 ? rs[1] : rs[0];
  const fact = (n, v, sub, c) => `<div><div style="font-size:14px;color:#4B5966">${n}</div><div style="font-size:20px;font-weight:600;color:${c || "#0E1A24"}">${esc(v)}</div><div style="font-size:13px;color:#4B5966">${esc(sub)}</div></div>`;
  const dt = tone(b.drivePeak / MTS[b.k].base), ce = crowdEst(iso);
  const rows = `<div style="display:grid;grid-template-columns:repeat(${phone ? 2 : 5},minmax(0,1fr));gap:14px 20px">${fact("Snow", `${r1(b.snow)} in`, b.n ? `${b.n} models, ${r1(b.lo || 0)} to ${r1(b.hi || 0)} in` : "forecast")}${fact("Drive up", b.drivePeak >= 1 ? `+${Math.round(b.drivePeak)} min` : "Clear", b.drivePeak >= 1 ? "at its worst" : "no rush", TXT_T(dt))}${fact("Wind", b.gust != null ? `${Math.round(b.gust)} mph` : "n/a", "gusts")}${fact("Crowd", CROWD_WORD[ce], "estimated", "#5B3FC4")}${fact("Snowy drive", b.f.roads ? "Likely" : "No", b.f.roads ? "snow on the roads" : "roads dry or icy in spots")}</div>`;
  const scaleMax = Math.max(10, Math.ceil((b.hi || 0) / 5) * 5), pos = v => Math.min(100, (v || 0) / scaleMax * 100).toFixed(0);
  const models = `<div style="display:flex;flex-direction:column;gap:2px"><span style="font-size:14px;font-weight:600">Snow models, the night before plus the day</span><div style="position:relative;height:20px;margin-top:4px"><span style="position:absolute;left:0;right:0;top:9px;height:2px;background:#CBD3DB"></span><span style="position:absolute;left:${pos(b.lo)}%;width:${Math.max(2, pos(b.hi) - pos(b.lo))}%;top:5px;height:10px;border-radius:5px;background:#5F9BDB"></span><span style="position:absolute;left:${pos(b.mid)}%;top:2px;width:3px;height:16px;background:#0E1A24"></span></div>
    <div class="row" style="justify-content:space-between;font-size:12px;color:#4B5966"><span>0${phone ? "" : " in"}</span><span>${phone ? "" : `${b.n || 0} models: `}${phone ? "Range " : ""}${r1(b.lo || 0)}–${r1(b.hi || 0)} in, middle ${r1(b.mid || 0)}${b.rangeDay !== iso ? ` (${dayLong(b.rangeDay)})` : ""}</span><span>${scaleMax} in</span></div></div>`;
  let cmp = "";
  if (nxt) { const why = []; if (nxt.snow < b.snow - 0.5) why.push(`less snow (${r1(nxt.snow)} in)`); else if (nxt.snow > b.snow + 0.5) why.push(`more snow (${r1(nxt.snow)} in)`);
    if (nxt.drivePeak < b.drivePeak - 2) why.push(`traffic peaks at only +${Math.round(nxt.drivePeak)} min`); else if (nxt.drivePeak > b.drivePeak + 2) why.push(`a worse drive (+${Math.round(nxt.drivePeak)} peak)`);
    if ((nxt.gust || 0) > (b.gust || 0) + 8) why.push(`gusts to ${Math.round(nxt.gust)} mph`);
    cmp = ` ${rank === 1 ? "Next best" : "Best"} is ${MTS[nxt.k].name} at ${nxt.score}${why.length ? ": " + why.join(why.length > 1 && /^more|^less/.test(why[0]) ? " but " : " and ") : ""}.`; }
  const body = `${rows}${models}<span style="font-size:12px;color:#4B5966">Score ${b.score}.${cmp}</span>`;
  const title = rank === 1 ? `Why ${MTS[b.k].name} ${dayLong(iso)}` : `${MTS[b.k].name} ${dayLong(iso)}: #${rank}`;
  if (phone) return pmod("wwhy", title, `Score ${b.score}${nxt ? `, ${rank === 1 ? "next best" : "best"} ${MTS[nxt.k].name} ${nxt.score}` : ""}`, body, title, 10);
  return `<section class="card" style="display:flex;flex-direction:column;gap:12px;padding:20px 24px" aria-label="${title}"><h2 class="sg" style="margin:0;font-size:20px;font-weight:600">${title}</h2>${body}</section>`;
}
function weekOthers(iso, S2, best, phone, mk) {
  const all = MKEYS.map(k => S2[k + iso]).filter(Boolean).sort((a, b) => b.score - a.score), shown = (mk && S2[mk + iso]) ? mk : (all[0] || {}).k;
  const rs = all.filter(r => r.k !== shown);
  if (!rs.length) return "";
  const rows = rs.map((r, i) => `<div class="row" data-wcell="${r.k}|${iso}" role="button" tabindex="0" aria-label="Show ${esc(MTS[r.k].name)} ${dayLong(iso)}" style="cursor:pointer;padding:${phone ? 10 : 12}px 0;${i ? "border-top:1px solid #CBD3DB" : ""}"><span class="sg" style="font-weight:600;color:#4B5966;width:${phone ? 14 : 16}px">${all.indexOf(r) + 1}</span><div style="flex:1"><div style="font-weight:600">${esc(MTS[r.k].name)}</div><div style="font-size:12px;color:#4B5966">${r1(r.snow)} in${phone || r.lo == null ? "" : ` (${r1(r.lo)}–${r1(r.hi)})`}, ${phone ? "peak" : "traffic peak"} +${Math.round(r.drivePeak)}, gusts ${r.gust != null ? Math.round(r.gust) : "n/a"}</div></div><span class="chip" style="border-color:#CFC4F7;color:#5B3FC4">Crowd ${CROWD_WORD[crowdEst(iso)].toLowerCase()}</span><span class="sg" style="font-weight:600;width:${phone ? 24 : 28}px;text-align:right">${r.score}</span></div>`).join("");
  if (phone) { const closed = UI.closed.has("wother");
    return `<section class="card${closed ? " closed" : ""}" id="m-wother" style="display:flex;flex-direction:column;padding:6px 16px" aria-label="Other mountains ${dayLong(iso)}"><button data-tog="wother" aria-expanded="${!closed}" style="${HEADBTN}"><span style="flex:1;min-width:0"><span class="sg" style="display:block;font-size:20px;font-weight:600">Other mountains</span><span style="display:block;font-size:12px;color:#4B5966;margin-top:2px">${rs.map(r => `${MTS[r.k].name} ${r.score}`).join(", ")}</span></span>${PIP()}</button><div class="mbody" style="display:flex;flex-direction:column;gap:0">${rows}</div></section>`; }
  const cards = rs.map(r => `<button data-wcell="${r.k}|${iso}" aria-label="Show ${esc(MTS[r.k].name)} ${dayLong(iso)}" style="display:flex;align-items:center;gap:12px;padding:14px 16px;min-height:56px;border:1px solid #CBD3DB;border-radius:8px;background:#FFFFFF;color:#0E1A24;font:inherit;text-align:left;cursor:pointer;min-width:0"><span style="flex:1;min-width:0"><span style="display:block;font-size:16px;font-weight:600">${all.indexOf(r) + 1}. ${esc(MTS[r.k].name)}</span><span style="display:block;font-size:13px;color:#4B5966">${r1(r.snow)} in. Drive peak ${plusMin(r.drivePeak)}.${r.gust != null ? ` Gusts ${Math.round(r.gust)} mph.` : ""}</span></span><span style="color:#5B3FC4;white-space:nowrap">${CROWD_WORD[crowdEst(iso)]}</span><span style="font-size:18px;font-weight:600;min-width:28px;text-align:right">${r.score}</span></button>`).join("");
  return `<section class="card" style="display:flex;flex-direction:column;gap:14px" aria-label="The rest of ${dayLong(iso)}"><h2 style="margin:0;font-size:20px;font-weight:600">The rest of ${dayLong(iso)}</h2><div style="display:grid;grid-template-columns:repeat(${rs.length},minmax(0,1fr));gap:12px">${cards}</div></section>`;
}

// ---- History ---------------------------------------------------------------------------------------------------
// What each mountain's logged drive counts (the logger's mountain_delays).
const HIST_WAY = { copper: "Copper: I-70 from downtown to Copper.", winterpark: "Winter Park: I-70 to Empire, then Berthoud Pass.",
  abasin: "A-Basin: I-70 to exit 216, then Loveland Pass (through the tunnel and Keystone while the pass is closed).", eldora: "Eldora: Boulder Canyon, timed by TomTom." };
const HIST = {}, CSV = {};
const parseCSV = t => { const L = t.trim().split(/\r?\n/); if (L.length < 2) return []; const H = L[0].split(","); return L.slice(1).map(l => { const v = l.match(/("([^"]|"")*"|[^,]*)(,|$)/g).map(x => x.replace(/,$/, "").replace(/^"|"$/g, "").replace(/""/g, '"')); return Object.fromEntries(H.map((h, i) => [h, v[i]])); }); };
async function histMonth(m) { if (!HIST[m]) HIST[m] = fetch(BASE + `history/${m}.json`, { cache: "no-store" }).then(r => r.ok ? r.json() : { days: {} }).catch(() => ({ days: {} })); return HIST[m]; }
async function csvMonth(dir, m) { const k = dir + m; if (!CSV[k]) CSV[k] = fetch(BASE + `${dir}/${m}.csv`, { cache: "no-store" }).then(r => r.ok ? r.text() : "").then(parseCSV).catch(() => []); return CSV[k]; }
async function loadHistory(iso) { const m = iso.slice(0, 7); const [h, st, sn, cr] = await Promise.all([histMonth(m), csvMonth("resort_status", m), csvMonth("snotel", m), csvMonth("crowd", m)]); return { day: (h.days || {})[iso] || null, st, sn, cr }; }
// The day's busiest combined crowd reading for a mountain while the lifts ran (the crowd log's "combined" rows, Nov 28 on).
function crowdPeakDay(H, k, iso) {
  const rows = (H.cr || []).filter(r => r.resort === k && r.source === "combined" && (r.snapshot_time || "").startsWith(iso)).filter(r => { const h = +r.snapshot_time.slice(11, 13) + +r.snapshot_time.slice(14, 16) / 60; return h >= 8.5 && h < 16; });
  const lv = rows.map(r => num(r.level)).filter(v => v != null && v >= 1);
  return lv.length ? Math.max(...lv) : null;
}
// Lifts that went on hold that day (the crowd log's "lift:" rows, Nov 30 on).
const holdsDay = (H, k, iso) => [...new Set((H.cr || []).filter(r => r.resort === k && r.value === "hold" && (r.source || "").startsWith("lift:") && (r.snapshot_time || "").startsWith(iso)).map(r => r.source.slice(5)))];
function renderHistory(H) {
  const iso = UI.histDay, day = H && H.day, today = nowParts().iso;
  const phone = isPhone(), dn = dayMed(iso).replace(",", ""), tagChips = dayTags(iso).filter(t => !/blackout/i.test(t)).map(t => `<span class="chip">${esc(t.replace(/:\s*/, " ").replace(/\s*\(.*\)$/, "").replace(/^School break Colorado$/, "Colorado school break"))}</span>`);
  ((D.model.pass_blackouts) || []).forEach(pb => (pb.dates || []).forEach(([a, z]) => { if (iso >= a && iso <= z) { const nm = (pb.pass || "").toLowerCase(), mine = nm.includes("ikon") ? S.passes.ikon : nm.includes("epic") ? S.passes.epic : false; tagChips.push(`<span class="chip" style="color:#4B5966">${esc(pb.pass.replace(" Base and Session", ""))} blackout${mine ? "" : ", not your pass"}</span>`); } }));
  const nav = `<button class="ibtn" data-hday="-1" aria-label="Previous day"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M15 6l-6 6 6 6"></path></svg></button>
    <div style="${phone ? "flex:1;" : "min-width:180px;"}text-align:center;line-height:1.2"><div class="sg" style="font-size:22px;font-weight:600">${dn}</div><div style="font-size:12px;color:#4B5966">${iso === addDays(today, -1) ? "Yesterday, logged" : "Logged"}</div></div>
    <button class="ibtn" data-hday="1" aria-label="Next day" ${addDays(iso, 1) >= today ? "disabled style='opacity:.4'" : ""}><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M9 6l6 6-6 6"></path></svg></button>
    <label class="ibtn" aria-label="Pick a date" style="position:relative;overflow:hidden;cursor:pointer"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"></rect><path d="M3 10h18M8 3v4M16 3v4"></path></svg><input type="date" id="hdate" value="${iso}" max="${addDays(today, -1)}" min="${D.model.first_day || ""}" style="position:absolute;inset:0;opacity:0;cursor:pointer"></label>`;
  const picker = phone ? `<div class="row" style="justify-content:space-between;gap:8px">${nav}</div>${tagChips.length ? `<div style="display:flex;flex-wrap:wrap;gap:6px">${tagChips.join("")}</div>` : ""}`
    : `<div class="row" style="justify-content:space-between;gap:16px;flex-wrap:wrap"><div class="row" style="gap:12px">${nav}</div><div style="display:flex;flex-wrap:wrap;gap:6px;justify-content:flex-end">${tagChips.join("")}</div></div>`;
  if (!H) return picker + `<div class="skel">Loading ${dayMed(iso)}…</div>`;
  if (!day) return picker + `<div class="card"><p class="muted" style="margin:0">Nothing logged for ${dayMed(iso)}. The logger started ${dayMed(D.model.first_day || iso)}.</p></div>`;
  // Everything below follows the picked mountain's own drive: its I-70 legs plus its side road (Eldora: Boulder Canyon).
  const k = UI.histM || dest(), M = MTS[k], base = M.base;
  const shutAt = (dir, h) => loggedClosed(day, dir, h, k), seenAt = (dir, h) => loggedSeen(day, dir, h, k), aroundAt = (dir, h) => loggedAround(day, dir, h, k);
  // The quickest logged hour by the way around, among a set of closed hours in one direction.
  const aroundBest = (dir, runs) => { const l = []; runs.forEach(([a, b]) => { for (let h = a; h < b; h++) { const w = aroundAt(dir, h); if (w) l.push(w); } }); return l.length ? { lo: Math.min(...l.map(w => w.a)), hi: Math.max(...l.map(w => w.a)), av: l[0].av } : null; };
  const aroundTxt = w => `${w.av} ran ${Math.round(w.lo) === Math.round(w.hi) ? plusMin(w.hi) : `${plusMin(w.lo)} to ${Math.round(w.hi)}`} min over an empty road`;
  const worstIn = (dir, a, b) => { let w = null; for (let h = a; h < b; h++) { const v = loggedAt(day, dir, h, null, k); if (v != null && !shutAt(dir, h) && (!w || v > w.v)) w = { h, v }; } return w; };
  // Closed runs over the whole day each way ([from, to) hours), and the longest one touching the ski window.
  const shutRuns = dir => { const out = []; for (let h = 0; h < 24; h++) if (shutAt(dir, h)) { const last = out[out.length - 1]; if (last && last[1] === h) last[1] = h + 1; else out.push([h, h + 1]); } return out; };
  const inWin = (runs, a, b) => runs.filter(r => r[0] < b && r[1] > a).sort((x, y) => (y[1] - y[0]) - (x[1] - x[0]))[0] || null;
  const runsUp = shutRuns("W"), runsHome = shutRuns("E");
  const seenRuns = dir => { const out = []; for (let h = 0; h < 24; h++) if (seenAt(dir, h)) { const last = out[out.length - 1]; if (last && last[1] === h) last[1] = h + 1; else out.push([h, h + 1]); } return out; };
  const seenUp = seenRuns("W"), seenHome = seenRuns("E");
  const up = worstIn("W", 5, 11), home = worstIn("E", 11, 19), mx = Math.max(up ? up.v : 0, home ? home.v : 0);
  const shutUp = inWin(runsUp, 5, 11), shutHome = inWin(runsHome, 11, 19), span = x => `${clock(x[0])} to ${x[1] >= 24 ? "midnight" : clock(x[1])}`;
  const spans = runs => runs.map(span).join(runs.length > 2 ? ", " : " and ").replace(/, ([^,]*)$/, " and $1");
  const head = shutHome || shutUp ? `The way ${shutHome ? "home" : "up"} closed ${span(shutHome || shutUp)}.` : mx < 2 ? "Roads stayed empty. Any hour would have worked." : mx / base < 0.12 ? "An easy day on the roads." : up && up.v >= (home ? home.v : 0) ? `A real rush going up: +${Math.round(up.v)} min at ${clock(up.h)}.` : `A real jam coming home: +${Math.round(home.v)} min at ${clock(home.h)}.`;
  const snowDay = k => { const rows = H.sn.filter(r => r.resort === k && (r.obs_time_mst || "").startsWith(iso)).map(r => num(r.depth_in)).filter(v => v != null); return rows.length ? Math.max(0, rows[rows.length - 1] - rows[0]) : null; };
  const hiDay = k => { const rows = H.sn.filter(r => r.resort === k && (r.obs_time_mst || "").startsWith(iso)).map(r => num(r.temp_f)).filter(v => v != null); return rows.length ? Math.round(Math.max(...rows)) : null; };
  const depthDay = k => { const rows = H.sn.filter(r => r.resort === k && (r.obs_time_mst || "").startsWith(iso)).map(r => num(r.depth_in)).filter(v => v != null); return rows.length ? rows[rows.length - 1] : null; };
  const liftsDay = k => (H.st.filter(r => r.resort === k && (r.checked_at || "").startsWith(iso)).pop() || {}).lifts || null;
  const snows = MKEYS.map(snowDay).filter(v => v != null), his = MKEYS.map(hiDay).filter(v => v != null);
  const crowdPk = crowdPeakDay(H, k, iso), heldDay = holdsDay(H, k, iso);
  const sumBody = `<p style="margin:0;color:var(--ink3)">${esc(M.name)}: ${up ? `the worst drive up was +${Math.round(up.v)} min at ${clock(up.h)}` : "no drive-up hours logged"}${home ? `, and the drive home peaked at +${Math.round(home.v)} min at ${clock(home.h)}` : ""}${runsUp.length || runsHome.length ? `. COtrip had the way ${[runsUp.length ? `up closed ${spans(runsUp)}${seenUp.length ? ` (TomTom saw traffic moving through ${spans(seenUp)})` : ""}` : "", runsHome.length ? `home closed ${spans(runsHome)}${seenHome.length ? ` (TomTom saw traffic moving through ${spans(seenHome)})` : ""}` : ""].filter(Boolean).join(", and the way ")}` : ""}.${[["W", runsUp, "Going around on the way up"], ["E", runsHome, "Going around on the way home"]].map(([d, r, lead]) => { const w = aroundBest(d, r); return w ? ` ${lead}, ${esc(aroundTxt(w))}.` : ""; }).join("")} ${snows.some(v => v >= 1) ? `New snow: up to ${Math.max(...snows)} in.` : "No new snow anywhere."}${his.length ? ` Highs ran ${Math.min(...his)} to ${Math.max(...his)}°F.` : ""}</p>
    <div class="stats" style="padding-top:10px;border-top:1px solid var(--line)"><div><div class="kick">Up to ${esc(M.short)}</div><div class="big">${hm(base + (up ? up.v : 0))}</div><div class="sub ${shutUp ? "r" : tone((up ? up.v : 0) / base)}">${shutUp ? `closed ${clock(shutUp[0])}` : `+${Math.round(up ? up.v : 0)} at worst`}</div></div>
      <div><div class="kick">Home</div><div class="big">${hm(base + (home ? home.v : 0))}</div><div class="sub ${shutHome ? "r" : tone((home ? home.v : 0) / base)}">${shutHome ? `closed ${clock(shutHome[0])}` : `+${Math.round(home ? home.v : 0)} at worst`}</div></div>
      <div><div class="kick">Crowd</div><div class="big v">${crowdPk ? CROWD_WORD[crowdPk] : "n/a"}</div><div class="sub muted">${crowdPk ? "at its busiest" : iso < "2026-11-28" ? "crowd log starts Nov 28" : "no crowd reading"}${heldDay.length ? `, ${heldDay.length} lift${heldDay.length > 1 ? "s" : ""} held` : ""}</div></div></div>`;
  const summary = mod("hsum", `<h1 class="call" style="font-size:26px">${esc(head)}</h1>`, "", sumBody, { call: true, cls: "call", label: "Day summary", kick: `<span class="kick">${esc((dayTags(iso)[0] || dayLong(iso)).replace(/:.*$/, ""))}, logged</span>` });
  // Planner, logged
  const dir = UI.histDir;
  const vals = [...Array(24).keys()].map(h => loggedAt(day, dir, h, null, k)), shut = h => shutAt(dir, h), sp = dir === "W" ? shutUp : shutHome;
  const spAll = dir === "W" ? runsUp : runsHome;
  const win = dir === "W" ? [5, 11] : [11, 19], inW = [...Array(win[1] - win[0]).keys()].map(i => i + win[0]).filter(h => vals[h] != null && !shut(h));
  const bH = inW.length ? inW.reduce((a, h) => vals[h] < vals[a] - 0.5 ? h : a, inW[0]) : null, wH = inW.length ? inW.reduce((a, h) => vals[h] > vals[a] ? h : a, inW[0]) : null;
  const all = vals.map((v, h) => [h, v]).filter(x => x[1] != null && !shut(x[0])), pk = all.length ? all.reduce((a, x) => x[1] > a[1] ? x : a) : null;
  const hseg = `<div class="seg" role="group" aria-label="Direction" style="align-self:flex-start"><button data-hdir="W" class="${dir === "W" ? "on" : ""}">Going up</button><button data-hdir="E" class="${dir === "E" ? "on" : ""}">Heading home</button></div>`;
  const pBody = `${phone ? hseg : ""}
    <div class="mpills" role="tablist">${MKEYS.map(kk => `<button data-hm="${kk}" class="${kk === k ? "on" : ""}">${esc(MTS[kk].short)}</button>`).join("")}</div>
    <div class="stats"><div><div class="kick">Best</div><div class="big">${bH != null ? clock(bH) : "n/a"}</div><div class="sub g">${bH != null ? "+" + Math.round(vals[bH]) + " min" : ""}</div></div>
      ${sp ? `<div><div class="kick">Closed</div><div class="big" style="color:${TONE.r}">${clock(sp[0])}</div><div class="sub r">to ${sp[1] >= 24 ? "midnight" : clock(sp[1])}, COtrip${spAll.length > 1 ? ` (+${spAll.length - 1} more)` : ""}</div></div>`
        : `<div><div class="kick">Worst</div><div class="big">${wH != null ? clock(wH) : "n/a"}</div><div class="sub ${wH != null ? tone(vals[wH] / base) : ""}">${wH != null ? "+" + Math.round(vals[wH]) + " min" : ""}</div></div>`}
      <div><div class="kick">Day's peak</div><div class="big">${pk ? "+" + Math.round(pk[1]) : "n/a"}</div><div class="sub muted">${pk ? "at " + clock(pk[0]) : ""}</div></div></div>
    ${(() => { const hh = UI.histHour; if (hh == null) return `<div style="font-size:13px;color:#4B5966;min-height:20px">Tap any bar for that hour.</div>`;
      const v = vals[hh], w = shut(hh) && aroundAt(dir, hh);
      if (w) return `<div style="font-size:13px;min-height:20px"><b>${clock(hh)}</b>: closed (COtrip). By ${esc(w.av)}: ${hm(base + w.a)}, ${plusMin(w.a)} min over an empty road, logged</div>`;
      return `<div style="font-size:13px;min-height:20px"><b>${clock(hh)}</b>: ${shut(hh) ? `closed (COtrip)${v != null ? `, +${Math.round(v)} min on the open stretches` : ""}` : v == null ? "no reading logged" : `${hm(base + v)} drive, <span style="color:${TXT_T(tone(v / base))}">${plusMin(v)} min</span> over an empty road, logged`}</div>`; })()}
    ${barsHTML(vals, { H: 96, base, logged: () => true, closed: shut, seen: h => seenAt(dir, h), around: h => aroundAt(dir, h), key: "hh", sel: UI.histHour == null ? -1 : UI.histHour })}
    <p class="small muted" style="margin:0">All logged, so all solid. ${esc(HIST_WAY[k])} Best and worst cover the ski window (${dir === "W" ? "5 to 11 AM" : "11 AM to 7 PM"}); day's peak covers all 24 hours.${vals.some((v, h) => shut(h) && !seenAt(dir, h)) ? " Striped red: COtrip had the way closed most of that hour, so it can't be best, worst or the peak." : ""}${vals.some((v, h) => shut(h) && aroundAt(dir, h)) ? " Where a way around was timed, the striped bar is as tall as that drive; tap it for the time." : ""}${vals.some((v, h) => seenAt(dir, h)) ? " Striped amber: COtrip listed it closed, but TomTom's live data showed traffic moving through the closed stretch (COtrip still rules, so it can't be best, worst or the peak either)." : ""}</p>`;
  const planner = mod("hdrive", `${dayLong(iso)}, ${dir === "W" ? `Coors to ${esc(M.name)}` : `${esc(M.name)} to Coors`}`, bH != null ? `Best ${clock(bH)}, ${sp ? `closed ${span(sp)}` : `worst ${clock(wH)}, +${Math.round(vals[wH])}`}` : sp ? `Closed ${span(sp)}` : "No logged hours in the window", pBody, { label: "Drive by hour", right: phone ? "" : hseg });
  const mBody = `<ul class="plain"${phone ? "" : ' style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 20px"'}>${MKEYS.map(kk => { const sd = snowDay(kk), l = liftsDay(kk), dp = depthDay(kk), hi = hiDay(kk), w = (() => { let m = null; for (let h = 5; h < 11; h++) { const v = loggedAt(day, "W", h, null, kk); if (v != null && (m == null || v > m)) m = v; } return m; })(), cpk = crowdPeakDay(H, kk, iso);
      return `<li><button data-hm="${kk}" class="row" style="width:100%;border:0;background:${kk === k ? "#FFFFFF" : "none"};border-radius:10px;padding:6px 8px;text-align:left;cursor:pointer"><span style="flex:1;min-width:0"><b>${esc(MTS[kk].name)}</b><span class="small muted" style="display:block">${esc(MTS[kk].route)}, ${l ? esc(l) + " lifts" : "no lift report"}, ${sd != null ? sd + " in new" : "no snow reading"}${dp != null ? ", " + dp + " in base" : ""}${hi != null ? ", high " + hi + "°F" : ""}</span></span><span class="chip" style="border-color:#CFC4F7;color:#5B3FC4;flex:none">Crowd ${cpk ? CROWD_WORD[cpk].toLowerCase() : "n/a"}</span><span style="text-align:right;flex:none;min-width:56px"><b class="sg" style="color:${w != null ? TXT_T(tone(w / MTS[kk].base)) : "#4B5966"}">${w != null ? "+" + Math.round(w) : "n/a"}</b><span style="display:block;font-size:12px;color:${w != null ? TXT_T(tone(w / MTS[kk].base)) : "#4B5966"}">worst up</span></span></button></li>`; }).join("")}</ul>
    <p class="small muted" style="margin:0">These are ${dayLong(iso)}'s values, not today's.</p>`;
  const liftAt = (H.st.filter(r => (r.checked_at || "").startsWith(iso)).pop() || {}).checked_at;
  const mts = mod("hmtn", "Mountains that day", `Lifts, snow and highs as of ${dayLong(iso)}${phone && liftAt ? `<span style="display:block;margin-top:8px">Lifts at ${fmtTime(liftAt)}</span>` : ""}`, mBody, { label: "Mountains that day", right: phone || !liftAt ? "" : `<span style="font-size:12px;color:#4B5966;white-space:nowrap">Lifts at ${fmtTime(liftAt)}</span>` });
  if (phone) return picker + summary + planner + mts + renderModelDid(iso, k);
  // Desktop: the day's summary across, then the drive beside how the model did (same height), then the mountains across.
  return picker + `<div style="display:flex;flex-direction:column;gap:20px">${summary}${planner}${renderModelDid(iso, k)}${mts}</div>`;
}
// How the forecast did for the picked mountain: Copper is the I-70 forecast; Winter Park and A-Basin have their own since
// Nov 29 ("mts"); Eldora has none yet.
function renderModelDid(iso, k = "copper") {
  const p0 = (D.daily_predictions || {})[iso], own = k === "copper" || MTS[k].eldora ? null : k;
  const p = !p0 || !own ? p0 : { ...p0, result: (p0.mts_result || {})[own] || null, late: p0.late || !!p0.mts_made,
    mean_error_min: (() => { const r = Object.values((p0.mts_result || {})[own] || {}); return r.length ? r.reduce((a, x) => a + x.error_min, 0) / r.length : null; })() };
  const noOwn = own && p0 && !p0.mts, dumb = (name, pr, lg, err) => { const x = v => (Math.min(v, 60) / 60 * 100).toFixed(1) + "%", lo = Math.min(pr, lg), hi = Math.max(pr, lg);
    return `<li style="display:grid;grid-template-columns:minmax(0,1fr) 72px;gap:4px 10px;align-items:center;padding:8px 0;border-top:1px solid var(--line)"><span class="small" style="color:var(--ink3)">${esc(name)}</span><span class="small" style="text-align:right;color:${err >= 15 ? "var(--ambert)" : "var(--ink2)"}">off ${r1(err)} min</span>
      <span style="grid-column:1 / -1;position:relative;height:14px"><span style="position:absolute;left:0;right:0;top:6px;height:2px;background:var(--line)"></span><span style="position:absolute;left:${x(lo)};width:calc(${x(hi)} - ${x(lo)});top:6px;height:2px;background:#7A8794"></span>
      <span title="Predicted +${pr}" style="position:absolute;left:${x(pr)};top:1px;width:12px;height:12px;margin-left:-6px;border-radius:50%;border:2px solid #4B5966;background:#FFFFFF;box-sizing:border-box"></span><span title="Logged +${lg}" style="position:absolute;left:${x(lg)};top:1px;width:12px;height:12px;margin-left:-6px;border-radius:50%;background:#4B5966"></span></span></li>`; };
  const legend = `<div class="row small muted" style="justify-content:space-between;margin-top:-4px"><span>+0</span><span>+30</span><span>+60 min</span></div><div class="row small muted" style="gap:14px;flex-wrap:wrap"><span class="row" style="gap:6px"><span style="width:10px;height:10px;border-radius:50%;border:2px solid #4B5966;box-sizing:border-box"></span>Predicted peak</span><span class="row" style="gap:6px"><span class="dot" style="background:#1F5FA8"></span>Logged peak</span></div>`;
  let body;
  if (p && p.result && Object.keys(p.result).length) {
    const rows = [["W", "Drive up, 5 to 11 AM"], ["E", "Drive home, 11 AM to 7 PM"]].filter(([d]) => p.result[d]).map(([d, n]) => dumb(n, Math.round(p.result[d].pred_peak[1]), Math.round(p.result[d].logged_peak[1]), p.result[d].error_min)).join("");
    body = `<div class="row" style="justify-content:space-between;align-items:baseline"><span class="kick">${p.late ? "Forecast made the same day" : "Forecast made the evening before"}</span><span class="small muted">Off by <b class="sg" style="color:var(--ink);font-size:16px">${r1(p.mean_error_min)}</b> min on average</span></div><ul class="plain">${rows}</ul>${legend}`;
  } else {
    const g = own || MTS[k].eldora ? null : (D.model.graded || []).slice(-1)[0];   // weekend windows are I-70 to Copper
    body = `<div style="padding:10px 12px;border-radius:12px;background:#FFF7E8;border:1px solid #F2D9A6;font-size:13px;color:#5C3A00"><b style="color:var(--ambert)">No ${MTS[k].eldora ? "Eldora " : own ? esc(MTS[k].name) + " " : ""}forecast to grade for ${dayLong(iso)}.</b> ${MTS[k].eldora ? "Eldora's drive has no daily forecast yet." : noOwn ? `${esc(MTS[k].name)} got its own forecast on Nov 29; before that it borrowed Copper's I-70 numbers, so there's nothing fair to grade.` : iso < "2026-11-28" ? "Daily forecasts started with 2.0 on Nov 27; before that the model only forecast weekend windows." : p ? "It grades after the day is fully logged." : "No forecast was saved for this day."}</div>` +
      (g ? `<div class="row" style="justify-content:space-between;align-items:baseline;flex-wrap:wrap"><span class="kick">Last graded weekend: ${esc(dayMed(g.weekend))}</span><span class="small muted">Off by <b class="sg" style="color:var(--ink);font-size:16px">${r1(g.mean_error_min)}</b> min on average</span></div>
        <ul class="plain small">${Object.entries(g.error_min || {}).filter(([kk]) => !kk.includes(":")).map(([kk, v]) => `<li class="row" style="justify-content:space-between;padding:6px 0"><span class="muted">${esc({ fri_pm_W: "Fri evening, up", sat_am_W: "Sat morning, up", sun_am_W: "Sun morning, up", sat_pm_E: "Sat afternoon, home", sun_pm_E: "Sun afternoon, home" }[kk] || kk)}</span><span style="color:${v >= 15 ? "var(--ambert)" : "inherit"}">off ${r1(v)} min</span></li>`).join("")}</ul>
        ${(() => { const LBL = { fri_pm_W: "Friday evening going up", sat_am_W: "Saturday morning going up", sun_am_W: "Sunday morning going up", sat_pm_E: "Saturday afternoon coming home", sun_pm_E: "Sunday afternoon coming home" }; const miss = Object.entries(g.error_min || {}).filter(([kk, v]) => !kk.includes(":") && v >= 15).sort((a, b) => b[1] - a[1]);
          return `${miss.length ? `<p style="margin:0;font-size:14px;color:#2C3A47">Biggest misses: ${miss.map(([kk, v]) => `${LBL[kk] || kk} (off ${Math.round(v)} min)`).join(" and ")}. Crowd predictions get graded here too once the crowd log has a season.</p>` : ""}<a href="#history" data-hgo="${g.weekend}" style="font-size:12px;font-weight:600">Open ${esc(dayMed(g.weekend).replace(",", ""))} ›</a>`; })()}` : "");
  }
  // GoI70's forecast for the same day against the logged road (Dec 1, Ian): its own column, a check or a cross per direction.
  const gg = ((D.goi70 || {}).graded || {})[iso], phone = isPhone();
  const g70col = gg ? `<div style="display:flex;flex-direction:column;gap:10px;min-width:0"><span class="kick">GoI70</span>${[["W", "Going up"], ["E", "Heading home"]].filter(([d]) => gg[d]).map(([d, n]) => { const x = gg[d], ok = x.hit === true, bad = x.hit === false;
      const mark = `<span aria-hidden="true" style="flex:none;display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;font-size:13px;font-weight:600;color:#FFFFFF;background:${ok ? "#2E9D5B" : bad ? "#C97F00" : "#A3ADB7"}">${ok ? "✓" : bad ? "✗" : "?"}</span>`;
      return `<div style="display:flex;gap:10px;align-items:flex-start;padding-top:8px;border-top:1px solid var(--line)">${mark}<div style="min-width:0"><div style="font-weight:600;color:${ok ? "#1E7B45" : bad ? "#8F5A00" : "#4B5966"}">${n}: ${ok ? "right" : bad ? "missed" : "no call"}</div><div style="font-size:13px;color:#2C3A47">Said ${x.none ? "no delays" : x.window ? `slow ${clock(x.window[0])} to ${clock(x.window[1])}` : `"${esc(x.said || "")}"`}. Logged ${plusMin(x.logged_peak[1])} min at ${clock(x.logged_peak[0])}${x.busy ? `, slow ${clock(x.busy[0])} to ${clock(x.busy[1])}` : ""}.</div></div></div>`; }).join("")}<span style="font-size:12px;color:#4B5966">Right means it was quiet when GoI70 said no delays (worst under 15 min), or the worst hour fell inside its window.</span></div>`
    : `<div style="display:flex;flex-direction:column;gap:8px;min-width:0"><span class="kick">GoI70</span><p style="margin:0;font-size:13px;color:#4B5966">${MTS[k].eldora ? "GoI70 covers I-70 only, not Boulder Canyon." : `Nothing to grade for ${dayLong(iso)}: GoI70 posted no forecast for it, or the day isn't fully logged yet.`}</p></div>`;
  const ours = `<div style="display:flex;flex-direction:column;gap:10px;min-width:0"><span class="kick">Our model</span>${body}</div>`;
  const nG = gg ? ["W", "E"].filter(d => gg[d]).length : 0, nR = gg ? ["W", "E"].filter(d => gg[d] && gg[d].hit === true).length : 0;
  const sum = [p && p.mean_error_min != null ? `Ours off ${r1(p.mean_error_min)} min` : "", nG ? `GoI70 ${nR} of ${nG} right` : ""].filter(Boolean).join(", ") || `Nothing to grade for ${dayLong(iso)}`;
  const both = `<div style="display:grid;grid-template-columns:${phone ? "minmax(0,1fr)" : "minmax(0,1fr) minmax(0,1fr)"};gap:${phone ? 18 : 28}px">${ours}<div style="${phone ? "padding-top:14px;border-top:1px solid var(--line)" : "padding-left:28px;border-left:1px solid var(--line)"};min-width:0">${g70col}</div></div>`;
  return mod("hmodel", "How the forecasts did", sum, both, { label: "How the forecasts did" });
}

// ---- Data -------------------------------------------------------------------------------------------------------
// ---- Crowds (Nov 30, from the approved mockup): lift lines, each lift's state and holds, people on the cameras -------
// data/crowds.json is rebuilt by the logger every run. It is fetched when the tab opens and with each refresh while it's open.
let CR = null, CR_AT = 0, CR_BUSY = false;
async function loadCrowds() {
  if (CR_BUSY) return; CR_BUSY = true;
  try { const r = await fetch(BASE + "crowds.json", { cache: "no-store" }); if (!r.ok) throw new Error(r.status === 404 ? "crowds.json appears after the logger's next run" : "HTTP " + r.status); CR = await r.json(); }
  catch (e) { if (!CR || CR.error) CR = { error: e.message }; }
  CR_AT = Date.now(); CR_BUSY = false;
  if (UI.tab === "crowds") render();
}
// Crowd levels as cells, spaced from pale to near-ink so Packed and Slammed never read alike (Dec 1, Ian).
const LV_BG = ["#FFFFFF", "#E4DEFC", "#B3A3F2", "#7B5FE0", "#3A2399"];
const lvKey = () => `<div style="display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;color:#4B5966">${[1, 2, 3, 4].map(l => `<span style="display:inline-flex;align-items:center;gap:6px"><i style="display:block;width:14px;height:14px;border-radius:3px;background:${LV_BG[l]}"></i>${CROWD_WORD[l]}</span>`).join("")}<span style="display:inline-flex;align-items:center;gap:6px"><i style="display:block;width:14px;height:14px;border-radius:3px;border:1px dashed #C5CDD5;box-sizing:border-box"></i>No reading</span></div>`;
const lvCell = (l, h = 22) => `<i style="display:block;height:${h}px;border-radius:4px;${l ? `background:${LV_BG[l]}` : "border:1px dashed #C5CDD5"}" title="${l ? CROWD_WORD[l] : "No reading"}"></i>`;
const hmH = t => +t.slice(0, 2) + +t.slice(3, 5) / 60;
const hmClock = t => clock(hmH(t));
const CR_HOURS = [7, 8, 9, 10, 11, 12, 13, 14, 15, 16];
const crData = k => ((CR && CR.mountains) || {})[k] || {};
const crNow = k => (D.crowd_now || {})[k] || crData(k).now || null;
// Lifts: the merged list when the logger has written one, else the counts from the crowd reading or the lift report.
function crLifts(k) {
  const L = crData(k).lifts || [];
  if (L.length) { const open = L.filter(l => l.state === "open").length, hold = L.filter(l => l.state === "hold").length; return { open: open + hold, hold, total: L.length, list: L }; }
  const n = crNow(k), m = String(statusOf(k).lifts || "").match(/(\d+)\s+of\s+(\d+)/);
  return n && n.lifts ? { open: n.lifts.open, hold: 0, total: n.lifts.total, list: [] } : m ? { open: +m[1], hold: 0, total: +m[2], list: [] } : null;
}
function crLongest(k) {
  const L = (crData(k).lifts || []).filter(l => l.wait != null);
  if (L.length) { const t = L.reduce((a, b) => b.wait > a.wait ? b : a); return { min: t.wait, lift: liftName(t.name) }; }
  const w = ((crNow(k) || {}).signals || {}).waits, m = w && String(w.detail || "").match(/longest ([\d.]+) min at ([^;]+)/);
  return m ? { min: +m[1], lift: m[2] } : null;
}
const waitTxt = v => v == null ? "none posted" : `${v < 10 ? r1(v) : Math.round(v)} min`;
// Hourly series for a day: people on the cameras, or the average lift wait where a mountain has no camera.
const crDay = (k, iso) => (crData(k).days || {})[iso] || null;
const crUsual = (k, iso) => (crData(k).usual || {})[String(pyDow(iso))] || null;
function crCompareOpts(k, iso) {
  const days = Object.keys(crData(k).days || {}).filter(d => d < iso).sort(), out = [];
  if (days.length) out.push(["prev", days[days.length - 1], `vs ${dshort(days[days.length - 1])}`]);
  const wk = addDays(iso, -7); if (days.includes(wk) && wk !== days[days.length - 1]) out.push(["week", wk, `vs last ${dayLong(iso).slice(0, 3)}`]);
  if (crUsual(k, iso)) out.push(["usual", null, `vs usual ${dayLong(iso)}`]);
  return out;
}
// The longest stretch of a day at its busiest level: "Slammed 11 AM to 2 PM".
function crPeakRun(day) {
  if (!day) return null;
  const hs = CR_HOURS.filter(h => day[h] && day[h].level), top = Math.max(0, ...hs.map(h => day[h].level));
  if (!top) return null;
  let best = null, cur = null;
  hs.forEach(h => { if (day[h].level === top) { cur = cur && cur[1] === h - 1 ? [cur[0], h] : [h, h]; if (!best || cur[1] - cur[0] > best[1] - best[0]) best = cur; } else cur = null; });
  return { level: top, from: best[0], to: best[1] + 1 };
}
const runTxt = (p, sofar) => !p ? "" : p.level === 1 ? (sofar ? "Light so far" : "Light all day") : `${CROWD_WORD[p.level]} ${p.to - p.from > 1 ? `from ${clock(p.from)} to ${clock(p.to)}` : `at ${clock(p.from)}`}`;
const dshort = d => `${dayLong(d).slice(0, 3)} ${+d.slice(8, 10)}`;
const liftName = n => String(n || "").replace(/\s+Lift$/i, "");
// Tiny bars: an hourly series as a sparkline.
function sparkHours(pairs, fn = Math.max, from = 7, to = 16, H = 26) {
  const by = {}; pairs.forEach(([t, v]) => { const h = +t.slice(0, 2); (by[h] = by[h] || []).push(v); });
  const vals = []; for (let h = from; h <= to; h++) vals.push(by[h] ? (fn === "mean" ? by[h].reduce((a, b) => a + b, 0) / by[h].length : Math.max(...by[h])) : null);
  const mx = Math.max(1, ...vals.filter(v => v != null));
  return `<span style="display:inline-flex;align-items:flex-end;gap:2px;height:${H}px;vertical-align:middle" aria-hidden="true">${vals.map(v => `<i style="display:block;width:6px;border-radius:1px;height:${v == null ? 1 : Math.max(2, Math.round(v / mx * H))}px;background:${v == null ? "#CBD3DB" : "#6B4FD8"}"></i>`).join("")}</span>`;
}
const stChip = (l, short) => {
  const hold = (l.holds || []).filter(h => !h[1]).pop();
  if (l.state === "hold") { const wind = l.wind || (hold && hold[2] === "wind");
    return `<span class="chip" style="${wind ? "border-color:#F2D9A6;color:#8F5A00" : "border-color:#F4B8B1;color:#B42318"}">${wind ? "Wind hold" : "On hold"}${hold && !short ? ` since ${hmClock(hold[0])}` : ""}</span>`; }
  if (l.state === "open") return `<span class="chip" style="border-color:#A9DCC0;color:#1E7B45">Open</span>${l.wind ? ` <span class="chip" style="border-color:#F2D9A6;color:#8F5A00">Windy</span>` : ""}`;
  if (l.state === "scheduled") return `<span class="chip">Scheduled</span>`;
  return `<span class="chip" style="color:#4B5966">Closed</span>`;
};
const holdsTxt = l => (l.holds || []).length ? l.holds.map(h => `${h[2] === "wind" ? "Wind hold" : "Hold"} ${hmClock(h[0])}${h[1] ? ` to ${hmClock(h[1])}` : ", still on"}`).join("; ") : "None";
function crHeadline(iso) {
  const ks = MKEYS, lv = ks.map(k => [k, crowdOf(k)]);
  if (lv.every(([, c]) => c && c.closed)) return { h: "The lifts are closed", s: "Here's how today went. Readings start again at 7 AM." };
  const live = lv.filter(([, c]) => c && !c.closed && c.level), groups = {};
  live.forEach(([k, c]) => (groups[c.level] = groups[c.level] || []).push(MTS[k].name));
  const lvls = Object.keys(groups).map(Number).sort((a, b) => b - a), join = a => a.length > 1 ? a.slice(0, -1).join(", ") + " and " + a[a.length - 1] : a[0];
  let h = "No crowd reading yet";
  if (lvls.length === 1 && live.length === ks.length) h = `All four mountains are ${CROWD_WORD[lvls[0]]}`;
  else if (lvls.length) h = lvls.map((l, i) => `${join(groups[l])} ${groups[l].length > 1 ? "are" : "is"} ${i ? CROWD_WORD[l].toLowerCase() : CROWD_WORD[l]}`).join("; ");
  const lw = ks.map(k => [k, crLongest(k)]).filter(([, w]) => w).sort((a, b) => b[1].min - a[1].min)[0];
  const k = dest(), today = crDay(k, iso), prev = crCompareOpts(k, iso).find(o => o[0] === "prev"), pr = prev ? crPeakRun(crDay(k, prev[1])) : null, tr = crPeakRun(today);
  const s = [lw ? `Longest lift line: ${waitTxt(lw[1].min)} at ${lw[1].lift} (${MTS[lw[0]].name}).` : "No lift posting a wait right now.",
    tr ? (tr.level === 1 ? `${MTS[k].name} has been Light all day so far.` : `${MTS[k].name} has peaked ${runTxt(tr)} today.`) : "", pr ? `${dayLong(prev[1])} it was ${runTxt(pr)}.` : ""].filter(Boolean).join(" ");
  return { h, s };
}
function crCompare(phone) {
  return `<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:${phone ? 8 : 16}px">${MKEYS.map(k => {
    const on = k === dest(), cr = crowdOf(k), n = crNow(k) || {}, s = n.signals || {}, L = crLifts(k), w = crLongest(k), cam = s.cameras, pk = s.parking;
    const word = cr && cr.closed ? "Lifts closed" : crowdWord(cr), last = cr && cr.closed && n.level ? `last: ${CROWD_WORD[n.level].toLowerCase()} at ${fmtTime(n.at)}` : "";
    const row = (a, b) => `<span style="color:#4B5966">${a}</span><span style="text-align:right">${b}</span>`;
    return `<button data-crm="${k}" aria-pressed="${on}" style="text-align:left;font:inherit;color:inherit;cursor:pointer;background:${on ? "#F4F1FE" : "#FFFFFF"};border:1px solid ${on ? "#6B4FD8" : "#CBD3DB"};border-radius:20px;padding:18px;display:flex;flex-direction:column;gap:10px;min-width:0">
      <span style="display:flex;justify-content:space-between;align-items:center;width:100%;gap:8px"><span class="sg" style="font-size:17px;font-weight:600">${esc(MTS[k].name)}</span>${meterBig(cr && !cr.closed && cr.level, 8, 12)}</span>
      <span class="sg" style="font-size:${cr && cr.closed ? 20 : 26}px;font-weight:600;color:#5B3FC4">${word}</span>${last ? `<span style="font-size:12px;color:#4B5966;margin-top:-6px">${last}</span>` : ""}
      <span style="display:grid;grid-template-columns:1fr auto;gap:4px 12px;font-size:13px;width:100%">${row("Lifts open", L ? `${L.open} of ${L.total}${L.hold ? ` <span style="color:#8F5A00">(${L.hold} held)</span>` : ""}` : "n/a")}${row("Longest wait", w ? waitTxt(w.min) : "none posted")}${row(pk ? "On camera, lot" : "On cameras", cam ? `${cam.n}${pk ? `, ${esc(PARK_WORD[String(pk.word).toLowerCase()] || pk.word)}` : " people"}` : CAMS_FOR_CROWD.includes(k) ? "no count now" : "no cams")}</span></button>`; }).join("")}</div>`;
}
function crWhy(k) {
  const n = crNow(k), cr = crowdOf(k), M = MTS[k];
  if (!n || !n.signals) return `<p style="margin:0;color:#4B5966">No crowd reading yet today. Readings run from 7 AM to 4:30 PM.</p>`;
  const s = n.signals, W = (CR && CR.weights) || { waits: 3, cameras: 3, parking: 2, road: 1 };
  const wt = s.waits, wm = wt && String(wt.detail || "").match(/longest ([\d.]+) min at ([^;]+); (\d+) lifts?/);
  const cam = s.cameras, pk = s.parking, rd = s.road, l = n.lifts, bumped = (n.why || []).some(w => / lifts$/.test(w));
  const rows = [
    ["Lift waits", `weight ${W.waits}`, wt ? `Avg ${r1(wt.avg)} min on the ${wm ? wm[3] : ""} lift${wm && +wm[3] === 1 ? "" : "s"} posting a wait.${wm ? ` Longest ${waitTxt(+wm[1])} at ${esc(wm[2])}.` : ""}` : "No lift posted a wait in the last half hour, so it sits out.", wt && wt.level],
    ["Cameras", `weight ${W.cameras}`, cam ? `${cam.n} ${cam.n === 1 ? "person" : "people"} on ${cam.cams} cam${cam.cams === 1 ? "" : "s"}${cam.counts > 1 ? " (middle of the last 3 counts)" : ""}. ${cam.mode === "normal" ? `The usual count while the lifts run is ${cam.normal}.` : "Provisional scale until 3 days of counts."}` : CAMS_FOR_CROWD.includes(k) ? "No count in the last half hour, so it sits out." : `No webcam at ${esc(M.name)} shows people, so it sits out.`, cam && cam.level],
    ["Parking", `weight ${W.parking}`, pk ? `Lots ${esc((PARK_WORD[String(pk.word).toLowerCase()] || pk.word).toLowerCase())} at ${fmtTime(pk.at)}.` : k === "abasin" ? "No lot reading in the last hour." : `No lot feed for ${esc(M.name)}, so it sits out. A-Basin's lot page feeds this for A-Basin.`, pk && pk.level],
    ["Road in", `weight ${W.road}`, !rd ? "No reading yet." : !rd.live ? "No live TomTom data, so it sits out." : rd.weather ? `${esc(rd.ref.name)} is slow both ways, so the slowdown counts as weather.` : rd.ratio > 1.02 ? `Last mile +${pctUp(rd.ratio)}%${rd.ref ? `, +${pctUp(rd.corrected)}% after weather` : ""}.` : "Last mile moving freely. Weather-corrected, so snow alone won't read as a crowd.", rd && rd.level],
    ["Lifts open", "adjusts", l ? `${l.open} of ${l.total} spinning. ${bumped ? "Few lifts make the same crowd feel busier, so the call goes up a step." : "Fewer lifts make the same crowd feel busier; the call leans up when it's close."}` : "No lift report.", null, bumped ? "one step up" : "no change"]];
  const head = cr && cr.closed ? `<p style="margin:0;font-size:12px;color:#4B5966">Last reading ${fmtTime(n.at)}: ${n.level ? CROWD_WORD[n.level] : "none"}.</p>` : "";
  return `${head}<div style="display:flex;flex-direction:column">${rows.map(([a, b, c, lv, tag]) => `<div style="display:grid;grid-template-columns:104px minmax(0,1fr) auto;gap:12px;align-items:start;padding:12px 0;border-top:1px solid #CBD3DB"><div><div style="font-weight:600">${a}</div><div style="font-size:12px;color:#4B5966">${b}</div></div><div style="color:${lv || tag ? "#2C3A47" : "#4B5966"}">${c}</div>${lv ? meterBig(lv, 8, 12) : `<span style="font-size:12px;color:#4B5966;white-space:nowrap">${tag || "n/a"}</span>`}</div>`).join("")}</div>
    <p style="margin:0;font-size:12px;color:#4B5966">Lift waits and cameras count three times, parking twice, the road once.</p>`;
}
function crHour(k, iso, hour, phone) {
  const C = crData(k), cams = (C.cams || []).length > 0, opts = crCompareOpts(k, iso);
  const met = cams && UI.crMet !== "wait" ? "cams" : "wait", sel = opts.find(o => o[0] === UI.crCmp) || opts[0];
  const today = crDay(k, iso) || {}, other = sel ? (sel[0] === "usual" ? crUsual(k, iso) : crDay(k, sel[1])) || {} : {};
  const val = (d, h) => d[h] && d[h][met] != null ? d[h][met] : null;
  const tv = CR_HOURS.map(h => h <= hour ? val(today, h) : null), ov = CR_HOURS.map(h => val(other, h));
  const mx = Math.max(met === "cams" ? 10 : 4, ...tv.filter(v => v != null), ...ov.filter(v => v != null)), H = phone ? 110 : 130;
  const bar = (v, c) => `<i style="display:block;width:42%;height:${v == null ? 0 : Math.max(2, Math.round(v / mx * H))}px;background:${c};border-radius:2px 2px 0 0"></i>`;
  const lab = phone ? 40 : 56, cols = `${lab}px repeat(${CR_HOURS.length},minmax(0,1fr))`;
  const seg = (items, cur, attr) => `<div role="group" style="display:inline-flex;border:1px solid #CBD3DB;border-radius:999px;padding:2px;flex-wrap:wrap">${items.map(([v, n]) => `<button data-${attr}="${v}" aria-pressed="${v === cur}" style="height:32px;padding:0 12px;border:0;border-radius:999px;background:${v === cur ? "#0E1A24" : "none"};color:${v === cur ? "#FFFFFF" : "#4B5966"};font:600 12px 'IBM Plex Sans',sans-serif;cursor:pointer">${n}</button>`).join("")}</div>`;
  const ctrls = `<div style="display:flex;flex-wrap:wrap;gap:8px">${opts.length > 1 ? seg(opts.map(o => [o[0], o[2]]), sel[0], "crcmp") : ""}${cams ? seg([["cams", "People on cams"], ["wait", "Lift waits"]], met, "crmet") : ""}</div>`;
  const nowH = CR_HOURS.indexOf(hour);
  const chart = `<div style="display:grid;grid-template-columns:${cols};gap:${phone ? 3 : 6}px;align-items:end;height:${H + 8}px;border-bottom:1px solid #A3ADB7"><span style="align-self:start;font-size:11px;color:#4B5966">${met === "cams" ? "people" : "min"}</span>${CR_HOURS.map((h, i) => `<div data-crh="${h}" title="${clock(h)}" style="cursor:pointer;border-radius:4px;display:flex;gap:2px;align-items:flex-end;justify-content:center;height:100%;${h === UI.crHour ? "background:#EEF1F4;" : ""}${i === nowH ? "box-shadow:inset 0 -2px 0 #1F5FA8" : ""}">${bar(ov[i], "#C5CDD5")}${bar(tv[i], "#6B4FD8")}</div>`).join("")}</div>
    <div style="display:grid;grid-template-columns:${cols};gap:${phone ? 3 : 6}px;font-size:${phone ? 10 : 12}px;color:#4B5966;text-align:center;margin-top:-6px"><span></span>${CR_HOURS.map(h => `<span${h === hour ? ' style="color:#1F5FA8;font-weight:600"' : ""}>${clockS(h)}</span>`).join("")}</div>
    <div style="display:grid;grid-template-columns:${cols};gap:${phone ? 3 : 6}px;align-items:center;font-size:${phone ? 10 : 12}px;color:#4B5966"><span>Today</span>${CR_HOURS.map(h => lvCell(h <= hour && today[h] ? today[h].level : null, phone ? 16 : 20)).join("")}${sel ? `<span>${sel[0] === "usual" ? "Usual" : esc(dayLong(sel[1]).slice(0, 3))}</span>${CR_HOURS.map(h => lvCell(other[h] ? other[h].level : null, phone ? 16 : 20)).join("")}` : ""}</div>`;
  const pickI = UI.crHour != null ? CR_HOURS.indexOf(UI.crHour) : -1, li = pickI >= 0 ? pickI : Math.max(-1, ...CR_HOURS.map((h, i) => tv[i] != null ? i : -1)), unit = met === "cams" ? "" : " min";
  const fmt = v => v == null ? "n/a" : met === "cams" ? v : r1(v);
  const key = `<div style="display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;color:#4B5966"><span><i style="display:inline-block;width:10px;height:10px;background:#6B4FD8;border-radius:2px;vertical-align:-1px"></i> Today${li >= 0 ? `, ${fmt(tv[li])}${unit} at ${clock(CR_HOURS[li])}` : ""}</span>${sel ? `<span><i style="display:inline-block;width:10px;height:10px;background:#C5CDD5;border-radius:2px;vertical-align:-1px"></i> ${sel[0] === "usual" ? `Usual ${dayLong(iso)}` : esc(dayLong(sel[1]))}${li >= 0 ? `, ${fmt(ov[li])}${unit} at ${clock(CR_HOURS[li])}` : ""}</span>` : ""}</div>${lvKey()}<p style="margin:0;font-size:12px;color:#4B5966">${UI.crHour != null ? "Showing the hour you tapped. Tap it again for the latest." : "Tap any hour to see its numbers."}</p>`;
  const note = !crUsual(k, iso) ? `<p style="margin:0;font-size:12px;color:#4B5966">Usual ${dayLong(iso)} shows once two ${dayLong(iso)}s are logged.</p>` : "";
  return { ctrls, body: `${chart}${key}${note}`, sum: (() => { const tr = crPeakRun(today), pr = sel && sel[0] !== "usual" ? crPeakRun(crDay(k, sel[1])) : null; return `${tr ? `Today: ${runTxt(tr, true)}` : "No reading today yet"}${pr ? `. ${dayLong(sel[1])}: ${runTxt(pr)}` : ""}`; })() };
}
function crLiftsBlock(k, phone) {
  const C = crData(k), L = C.lifts || [], gust = snowOf(k).gust;
  if (!L.length) { const l = crLifts(k); return `<p style="margin:0;color:#4B5966">${l ? `${l.open} of ${l.total} lifts open. ` : ""}The lift-by-lift list appears after the logger's next run (it reads every 15 minutes from 7 AM to 5 PM).</p>`; }
  const ran = L.filter(l => l.state === "open" || l.state === "hold" || (l.waits || []).length);
  const closed = L.filter(l => !ran.includes(l)), holds = L.filter(l => (l.holds || []).length);
  const app = C.app ? `the ${esc(C.app)}` : "the resort's app", spark = l => (l.waits || []).length ? `${sparkHours(l.waits, Math.max, 8, 16)} <span style="font-size:12px;color:#4B5966;margin-left:6px">peak ${waitTxt(l.peak[0])} at ${hmClock(l.peak[1])}</span>` : `<span style="font-size:12px;color:#4B5966">${l.state === "open" ? "No wait posted today" : ""}</span>`;
  const bucket = l => l.text && !/^\.\.\.|not available/i.test(l.text) ? esc(l.text.replace(/\s*wait$/i, "")) : "...";
  let list;
  if (!ran.length) list = `<p style="margin:0;color:#4B5966">No lifts running right now.</p>`;
  else if (phone) list = `<div style="display:flex;flex-direction:column">${ran.map(l => `<div style="display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 12px;align-items:center;padding:10px 0;border-top:1px solid #CBD3DB"><span style="font-weight:600">${esc(liftName(l.name))}</span><span class="sg" style="font-size:${l.wait != null ? 17 : 13}px;font-weight:${l.wait != null ? 600 : 400};color:${l.wait != null ? "#0E1A24" : "#4B5966"}">${l.state === "open" ? waitTxt(l.wait) : "—"}</span><span style="font-size:12px;color:#4B5966">${stChip(l, true)}${l.wait != null ? ` app says ${bucket(l)}` : ""}${l.sched ? `, restart ${esc(l.sched)}` : ""}</span><span style="font-size:12px;color:#4B5966">${l.peak ? `peak ${waitTxt(l.peak[0])}` : ""}</span></div>`).join("")}</div>`;
  else list = `<div style="overflow-x:auto"><table class="mt2" style="width:100%;border-collapse:collapse;min-width:760px"><thead><tr><th>Lift</th><th>Status</th><th>Wait now</th><th>App says</th><th>Today, 8 AM to 4 PM</th><th>Holds today</th></tr></thead><tbody>${ran.map(l => `<tr><td style="font-weight:600">${esc(liftName(l.name))}${l.msg ? `<div style="font-size:12px;font-weight:400;color:#4B5966">${esc(l.msg)}${l.sched ? `, restart ${esc(l.sched)}` : ""}</div>` : ""}</td><td style="white-space:nowrap">${stChip(l)}</td><td class="sg" style="font-size:${l.wait != null ? 18 : 14}px;font-weight:${l.wait != null ? 600 : 400};color:${l.wait != null ? "#0E1A24" : "#4B5966"};white-space:nowrap">${l.state === "open" ? waitTxt(l.wait) : "—"}</td><td style="color:#2C3A47">${l.state === "open" ? bucket(l) : ""}</td><td style="white-space:nowrap">${spark(l)}</td><td style="color:${(l.holds || []).length ? "#8F5A00" : "#4B5966"};font-size:13px">${holdsTxt(l)}</td></tr>`).join("")}</tbody></table></div>`;
  const held = holds.length ? holds.map(l => `${esc(liftName(l.name))}: ${holdsTxt(l)}`).join(". ") + "." : "No holds so far today.";
  const windBox = `<div style="border:1px solid #F2D9A6;border-radius:14px;padding:${phone ? "12px 14px" : "14px 16px"};background:#F7F5EF;display:flex;flex-direction:column;gap:6px"><div style="display:flex;align-items:center;gap:8px;color:#8F5A00;font-weight:600"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M3 8h11a3 3 0 1 0-3-3M3 12h16a3 3 0 1 1-3 3M3 16h8"></path></svg>Wind and holds</div><div style="color:#2C3A47;font-size:13px">${held}${holds.length ? "" : " A held lift jumps to the top in amber with how long it's been held, and every hold is logged."}</div>${gust != null ? `<div style="font-size:12px;color:#4B5966">Gusts to ${Math.round(gust)} mph in the next 24 hours (forecast)</div>` : ""}</div>`;
  const closedBox = closed.length ? `<details style="border:1px solid #CBD3DB;border-radius:14px;padding:${phone ? "12px 14px" : "14px 16px"}"><summary style="cursor:pointer;font-weight:600">${closed.length} closed</summary><p style="margin:10px 0 0;color:#4B5966;font-size:13px;line-height:1.7">${closed.map(l => esc(liftName(l.name)) + (l.state === "scheduled" ? " (scheduled)" : "")).join(", ")}</p></details>` : "";
  const states = `<div style="display:flex;flex-wrap:wrap;gap:8px;font-size:12px;color:#4B5966;align-items:center">States: <span class="chip" style="border-color:#A9DCC0;color:#1E7B45">Open</span><span class="chip" style="border-color:#F2D9A6;color:#8F5A00">Wind hold</span><span class="chip" style="border-color:#F4B8B1;color:#B42318">On hold</span><span class="chip" style="color:#4B5966">Closed</span></div>`;
  const intro = `<p style="margin:0;color:#4B5966;font-size:13px">From the resort's lift report and ${app}, every 15 minutes${C.lifts_at ? `, last at ${fmtTime(C.lifts_at)}` : ""}. Lifts join this list when they open and drop to Closed when they stop, so it grows with the season on its own.</p>`;
  return phone ? `${list}${windBox}${closedBox}<p style="margin:0;font-size:12px;color:#4B5966">Resort lift report and ${app}, every 15 minutes.</p>`
    : `${intro}${list}<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start">${windBox}${closedBox || "<span></span>"}</div>${states}`;
}
function crCams(k, iso, phone) {
  const C = crData(k), cams = C.cams || [], M = MTS[k];
  if (!cams.length) return { sum: "No people-counting camera", body: `<p style="margin:0;color:#4B5966">${esc(M.name)} has no webcam that shows people${M.eldora ? " (its YouTube channel has no live streams)" : ""}, so its crowd comes from lift waits and the road in.</p>` };
  const n = ((crNow(k) || {}).signals || {}).cameras, total = n ? n.n : cams.reduce((a, c) => a + (c.now || 0), 0);
  const tile = c => {
    const fl = c.frame_day === iso ? "11 AM frame" : c.frame_day ? `${dshort(c.frame_day)}, 11 AM` : "";
    const img = c.frame ? `<a href="${BASE + c.frame}" target="_blank" rel="noopener" aria-label="Open the boxed frame from ${esc(c.name)}"><img loading="lazy" src="${BASE + c.frame}" alt="${esc(c.name)} camera with the people counted boxed" style="width:100%;height:100%;object-fit:cover;display:block;${c.empty ? "opacity:.55" : ""}"></a>` : `<span style="display:flex;align-items:center;justify-content:center;height:100%;font-size:12px;color:#4B5966">Frame saved at 11 AM</span>`;
    const badge = `<span class="sg" style="position:absolute;left:${phone ? 6 : 8}px;top:${phone ? 6 : 8}px;padding:${phone ? "1px 8px" : "2px 10px"};border-radius:999px;background:#FFFFFF;box-shadow:0 1px 3px rgba(14,26,36,.35);font-weight:600;font-size:${phone ? 13 : 14}px;color:${c.empty || c.now == null ? "#4B5966" : "#0E1A24"}">${c.empty ? (phone ? "0" : "0 all day") : c.now == null ? "–" : c.now + (phone ? "" : " now")}</span>`;
    const sub = c.empty ? (phone ? "no people in view" : "No people in view all day, so it doesn't move the count.") : phone ? (c.peak ? `peak ${c.peak[1]} at ${hmClock(c.peak[0]).replace(":00", "")}` : "no count yet") : [fl && c.frame_count != null ? `${fl}: ${c.frame_count} counted` : "", c.peak ? `peak ${c.peak[1]} at ${hmClock(c.peak[0])}` : ""].filter(Boolean).join(", ");
    return `<figure style="margin:0;display:flex;flex-direction:column;gap:${phone ? 6 : 8}px;min-width:0"><div style="position:relative;border-radius:${phone ? 12 : 14}px;overflow:hidden;aspect-ratio:16/9;background:#FFFFFF">${img}${badge}</div><figcaption style="display:flex;flex-direction:column;gap:${phone ? 0 : 4}px;font-size:${phone ? 12 : 14}px"><span style="font-weight:600">${esc(c.name.replace(/, Center Village$/, ""))}</span><span style="font-size:12px;color:#4B5966">${sub}</span>${phone || c.empty ? "" : sparkHours(c.today, "mean")}</figcaption></figure>`; };
  const cols = phone ? 2 : cams.length >= 4 ? 4 : 3;
  const yd = crCompareOpts(k, iso).find(o => o[0] === "prev"), yv = yd ? (crDay(k, yd[1]) || {})[nowParts().hour] : null;
  const right = `${n && n.mode === "normal" ? `usual while the lifts run: <b style="color:#0E1A24">${n.normal}</b>` : n ? "provisional scale until 3 days of counts" : ""}${yv && yv.cams != null ? `${n ? ", " : ""}${esc(dayLong(yd[1]))} at this hour: <b style="color:#0E1A24">${yv.cams}</b>` : ""}`;
  return { total, sum: `${total} ${total === 1 ? "person" : "people"} on ${cams.length} cam${cams.length === 1 ? "" : "s"}`, right,
    body: `${phone ? "" : `<p style="margin:0;color:#4B5966;font-size:13px">A people detector counts every camera each 15 minutes. Boxes show what it counted in the day's 11 AM frame; tap one to see it full size.</p>`}<div style="display:grid;grid-template-columns:repeat(${cols},minmax(0,1fr));gap:${phone ? 10 : 16}px">${cams.map(tile).join("")}</div>${phone && right ? `<div style="font-size:12px;color:#4B5966">${right.replace(/<\/?b[^>]*>/g, "")}. Boxes show what the counter saw at 11 AM.</div>` : ""}` };
}
function crSeason(phone) {
  const all = MKEYS.map(k => [k, (crData(k).season || []).slice(phone ? -30 : -45)]), mx = Math.max(1, ...all.flatMap(([, s]) => s.map(x => x[1]))), H = 36;
  const first = all.map(([, s]) => s.length ? s[0][0] : null).filter(Boolean).sort()[0];
  const rows = all.map(([k, s]) => { const last = s[s.length - 1], gain = s.length ? last[1] - s[0][1] : 0;
    return `<div style="display:grid;grid-template-columns:${phone ? 76 : 96}px minmax(0,1fr) ${phone ? 70 : 120}px;gap:12px;align-items:end"><span style="font-weight:600">${esc(phone ? MTS[k].short : MTS[k].name)}</span><span style="display:flex;align-items:flex-end;gap:${phone ? 1 : 3}px;height:${H}px">${s.map(([d, o, t]) => `<i title="${dshort(d)}: ${o} of ${t}" style="display:block;flex:1;max-width:14px;border-radius:2px 2px 0 0;height:${o ? Math.max(3, Math.round(o / mx * H)) : 1}px;background:${o ? "#6B4FD8" : "#DDD6FB"}"></i>`).join("")}</span><span style="font-size:13px;color:#2C3A47;text-align:right">${(() => { const Lv = crLifts(k); return Lv ? `${Lv.open} of ${Lv.total}${phone ? "" : " now"}` : last ? `${last[1]} of ${last[2]}` : "n/a"; })()}${!phone && gain ? ` <span style="color:#1E7B45">+${gain}</span>` : ""}</span></div>`; }).join("");
  return { sum: (() => { const c = all.find(([k]) => k === dest()); const s = c && c[1]; return s && s.length ? `${MTS[c[0]].name}: ${s[0][1]} to ${s[s.length - 1][1]} lifts since ${dayMed(s[0][0]).split(", ")[1]}` : "Lifts open by day"; })(),
    body: `<div style="display:flex;flex-direction:column;gap:10px">${rows}</div><p style="margin:0;font-size:12px;color:#4B5966">Each bar is a day${first ? ` since ${esc(dayMed(first).replace(",", ""))}` : ""}, from the resorts' lift reports; taller is more lifts. The number is open right now${phone ? "" : ", and the gain since the first day"}.</p>` };
}
function crPatterns(k, iso, phone) {
  const C = crData(k), days = Object.keys(C.days || {}).sort(), u = crUsual(k, iso), hs = phone ? [8, 9, 10, 11, 12, 13, 14, 15] : CR_HOURS.concat([]);
  const cols = `${phone ? 46 : 64}px repeat(${hs.length},minmax(0,1fr))`;
  const row = (lbl, day) => `<span>${lbl}</span>${hs.map(h => lvCell(day && day[h] ? day[h].level : null, phone ? 16 : 22)).join("")}`;
  const grid = `<div style="display:grid;grid-template-columns:${cols};gap:${phone ? 3 : 4}px;align-items:center;font-size:${phone ? 11 : 12}px;color:#4B5966"><span></span>${hs.map(h => `<span style="text-align:center">${clockS(h)}</span>`).join("")}${days.map(d => row(dshort(d), C.days[d])).join("")}${u ? row(`Usual ${dayLong(iso).slice(0, 3)}`, u) : ""}</div>`;
  const best = days.map(d => [d, crPeakRun(C.days[d])]).filter(x => x[1]).sort((a, b) => b[1].level - a[1].level || (b[1].to - b[1].from) - (a[1].to - a[1].from))[0];
  const calm = days.filter(d => d < iso).map(d => [d, crPeakRun(C.days[d])]).filter(x => x[1]).sort((a, b) => a[1].level - b[1].level)[0];
  const line = best ? `Busiest: ${dayLong(best[0])}, ${dayMed(best[0]).split(", ")[1]}, ${runTxt(best[1])}.${days.length >= 5 && calm && calm[0] !== best[0] ? ` Calmest: ${dayLong(calm[0])}, no worse than ${CROWD_WORD[calm[1].level]}.` : ""}` : "No crowd readings yet.";
  return { sum: `${days.length} day${days.length === 1 ? "" : "s"} logged${best ? `, busiest ${dshort(best[0])}` : ""}`,
    body: `${grid}<p style="margin:0;font-size:13px;color:#2C3A47">${esc(line)} ${days.length < 14 ? "Best day and best hour sharpen as weekends pile up." : ""}</p>${lvKey()}<p style="margin:0;font-size:12px;color:#4B5966">Each cell is the busiest reading that hour.</p>` };
}
const CR_SRC = `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:8px 24px;font-size:13px;color:#4B5966">
  <span><span style="color:#0E1A24">Lift waits:</span> the Copper app (Copper) and the Ikon Pass app (the other three), every 15 min, 7 AM to 5 PM</span>
  <span><span style="color:#0E1A24">Lift states and holds:</span> each resort's lift report and the same apps; a change is logged as it happens</span>
  <span><span style="color:#0E1A24">Cameras:</span> resort webcams, people counted every 15 min, one boxed frame saved at 11 AM</span>
  <span><span style="color:#0E1A24">Road in:</span> TomTom speed on the last mile, with the weather's share taken off</span>
  <span><span style="color:#0E1A24">Parking:</span> A-Basin's lot page, every 30 min</span>
  <span><span style="color:#0E1A24">Wind:</span> the forecast's gusts for the next 24 hours</span></div>
  <p style="margin:0;font-size:12px;color:#4B5966">Raw readings are in <a href="${REPO_URL}/tree/main/data/crowd">data/crowd</a> and <a href="${BASE}crowds.json">crowds.json</a>. More on the <a href="#data">Data tab</a>.</p>`;

function renderCrowds() {
  if (!CR || (Date.now() - CR_AT > 5 * 6e4 && !CR_BUSY)) loadCrowds();
  if (!CR) return `<div class="skel">Loading crowds…</div>`;
  const { iso, hour } = nowParts(), phone = isPhone(), k = dest(), M = MTS[k], cr = crowdOf(k), n = crNow(k) || {}, L = crLifts(k), w = crLongest(k);
  const err = CR.error ? `<div class="err">Couldn't load the crowd details: ${esc(CR.error)}. The levels below come from the main data file.</div>` : "";
  const hd = crHeadline(iso), hr = crHour(k, iso, hour, phone), cams = crCams(k, iso, phone), season = crSeason(phone), pat = crPatterns(k, iso, phone);
  const holdsN = (crData(k).lifts || []).filter(l => (l.holds || []).length).length, yd = crCompareOpts(k, iso).find(o => o[0] === "prev");
  const se = crData(k).season || [], ys = yd ? se.find(x => x[0] === yd[1]) : null, ts = se.find(x => x[0] === iso), dl = ys && ts ? ts[1] - ys[1] : 0;
  const tr = crPeakRun(crDay(k, iso)), word = cr && cr.closed ? "Lifts closed" : crowdWord(cr);
  const chips = [L ? `<span class="chip">${L.open} of ${L.total} lifts open</span>` : "", dl ? `<span class="chip">${Math.abs(dl)} ${dl > 0 ? "more" : "fewer"} than ${esc(dayLong(yd[1]))}</span>` : "",
    (crData(k).lifts || []).length ? (holdsN ? `<span class="chip" style="border-color:#F2D9A6;color:#8F5A00">${holdsN} lift${holdsN > 1 ? "s" : ""} held today</span>` : `<span class="chip" style="border-color:#A9DCC0;color:#1E7B45">No holds today</span>`) : "",
    tr ? `<span class="chip">${tr.level > 1 ? `Busiest so far: ${clock(tr.from)}` : "Light all day so far"}</span>` : "", snowOf(k).gust >= 30 ? `<span class="chip" style="border-color:#F2D9A6;color:#8F5A00">Gusts ${Math.round(snowOf(k).gust)} mph</span>` : ""].filter(Boolean).join("");
  const why = crWhy(k), lifts = crLiftsBlock(k, phone);
  if (phone) {
    const closedMod = ["cr-hour", "cr-why", "cr-oth", "cr-season", "cr-pat", "cr-src"];
    // Every module starts expanded (Ian's rule). 2.0 collapsed these once per device; undo that once here.
    if (!store.get("crOpenV3", false)) { closedMod.forEach(id => UI.closed.delete(id)); store.set("closed", [...UI.closed]); store.set("crOpenV3", true); }
    const pills = `<div class="mpills vio" role="group" aria-label="Mountain">${MKEYS.map(kk => `<button data-crm="${kk}" class="${kk === k ? "on" : ""}" aria-pressed="${kk === k}">${esc(MTS[kk].short)}</button>`).join("")}</div>`;
    const stat = (big, unit, sub) => `<div><div class="sg" style="font-size:20px;font-weight:600">${big}${unit ? `<span style="font-size:13px"> ${unit}</span>` : ""}</div><div style="font-size:12px;color:#4B5966">${sub}</div></div>`;
    const cn = (n.signals || {}).cameras;
    const hero = `<section class="card" style="background:#F4F1FE;border-color:#CFC4F7;padding:16px" aria-label="${esc(M.name)} crowd"><div class="kick" style="color:#5B3FC4">${esc(M.name)} ${cr && cr.closed ? "today" : "right now"}</div>
      <div style="display:flex;align-items:center;gap:12px">${meterBig(cr && !cr.closed && cr.level)}<h1 class="sg" style="margin:0;font-size:28px;line-height:1.1;font-weight:600">${word}</h1></div>
      <p style="margin:0;color:#2C3A47;font-size:13px">${esc([w ? `Longest wait ${waitTxt(w.min)} at ${w.lift}.` : "No lift posting a wait right now.", tr ? `Today: ${runTxt(tr, true)}.` : "", yd && crPeakRun(crDay(k, yd[1])) ? `${dayLong(yd[1])}: ${runTxt(crPeakRun(crDay(k, yd[1])))}.` : ""].filter(Boolean).join(" "))}</p>
      <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px">${stat(w ? (w.min < 10 ? r1(w.min) : Math.round(w.min)) : "–", w ? "min" : "", w ? "longest wait" : "no wait posted")}${stat(cn ? cn.n : "–", "", cn ? (cn.mode === "normal" ? `on cams, usual ${cn.normal}` : "on cams") : (crData(k).cams || []).length ? "cams: no count now" : "no cams")}${stat(L ? L.open : "–", L ? `of ${L.total}` : "", L && L.hold ? `lifts open, ${L.hold} held` : "lifts open")}</div></section>`;
    const others = `<div style="display:flex;flex-direction:column">${MKEYS.filter(kk => kk !== k).map(kk => { const c2 = crowdOf(kk), w2 = crLongest(kk), L2 = crLifts(kk);
      return `<button data-crm="${kk}" style="${HEADBTN};padding:10px 0;border-top:1px solid #CBD3DB"><span style="flex:1;min-width:0"><b>${esc(MTS[kk].name)}</b><span style="display:block;font-size:12px;color:#4B5966">${L2 ? `${L2.open} of ${L2.total} lifts` : "no lift report"}, longest wait ${w2 ? waitTxt(w2.min) : "none posted"}</span></span>${meterBig(c2 && !c2.closed && c2.level, 8, 12)}<span style="width:74px;text-align:right;color:#5B3FC4;font-size:13px">${c2 && c2.closed ? "Closed" : crowdWord(c2)}</span></button>`; }).join("")}</div>`;
    const oSum = (() => { const ws = MKEYS.filter(kk => kk !== k).map(kk => crowdOf(kk)); const same = ws.every(c => c && !c.closed && cr && c.level === cr.level); return same ? `Also ${word.toLowerCase()}` : MKEYS.filter(kk => kk !== k).map(kk => `${MTS[kk].short} ${crowdWord(crowdOf(kk)).toLowerCase()}`).join(", "); })();
    return `${err}${pills}${hero}
      ${pmod("cr-lifts", "Lifts", `${L ? `${L.open} of ${L.total} open` : "Lift report"}${holdsN ? `, ${holdsN} held today` : ", no holds"}`, lifts, "Lifts")}
      ${pmod("cr-cams", "Cameras", cams.sum, cams.body, "Cameras")}
      ${pmod("cr-hour", "Today by hour", esc(hr.sum), `${hr.ctrls}${hr.body}`, "Today by hour")}
      ${pmod("cr-why", `Why it's ${cr && cr.closed ? (n.level ? CROWD_WORD[n.level] : "closed") : word}`, "Lift waits and cameras lead; parking and the road count less", why, "Why")}
      ${pmod("cr-oth", "Other mountains", esc(oSum), others, "Other mountains")}
      ${pmod("cr-season", "The season so far", esc(season.sum), season.body, "Season")}
      ${pmod("cr-pat", "Patterns", esc(pat.sum), pat.body, "Patterns")}
      ${pmod("cr-src", "Where this comes from", "Resort apps, lift reports, webcams, TomTom, A-Basin's lot page", CR_SRC, "Sources")}`;
  }
  const card = (kick, title, body, right = "") => `<section class="card" style="height:100%;box-sizing:border-box"><div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap"><h3 style="margin:0;font-size:20px;font-weight:600">${title}</h3>${right}</div>${body}</section>`;
  return `${err}<section style="display:flex;flex-direction:column;gap:6px"><h1 style="margin:0;font-size:40px;line-height:1.05;font-weight:600;letter-spacing:-0.02em">${esc(hd.h)}</h1><p style="margin:0;color:#4B5966;max-width:820px">${esc(hd.s)}</p></section>
    ${crCompare(false)}
    <div style="display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin-top:4px"><h2 class="sg" style="margin:0 8px 0 0;font-size:24px;font-weight:600">${esc(M.name)}</h2>${chips}</div>
    <div class="pair"><div class="col">${card("How the call is made", `Why it's ${cr && cr.closed ? (n.level ? CROWD_WORD[n.level] : "closed") : word}`, why)}</div>
      <div class="col">${card("Today by hour", (crData(k).cams || []).length && UI.crMet !== "wait" ? `People on ${esc(M.name)}'s cameras` : `Lift waits at ${esc(M.name)}`, hr.body, hr.ctrls)}</div></div>
    ${(crData(k).cams || []).length ? `<div class="pair"><div class="col">${card("Lift lines", `${esc(M.name)}'s lifts`, lifts, L ? `<span style="font-size:13px;color:#4B5966">${L.open} open${L.hold ? `, <span style="color:#8F5A00">${L.hold} on hold</span>` : ""}, ${L.total - L.open} closed</span>` : "")}</div><div class="col">${card("Webcam people count", `${cams.total} ${cams.total === 1 ? "person" : "people"} on ${esc(M.name)}'s cameras`, cams.body, cams.right ? `<div style="font-size:13px;color:#4B5966">${cams.right}</div>` : "")}</div></div>` : card("Lift lines", `${esc(M.name)}'s lifts`, lifts + `<p style="margin:0;font-size:14px;color:#4B5966"><b style="color:#0E1A24">No people-counting camera.</b> ${plain(cams.body)}</p>`, L ? `<span style="font-size:13px;color:#4B5966">${L.open} open${L.hold ? `, <span style="color:#8F5A00">${L.hold} on hold</span>` : ""}, ${L.total - L.open} closed</span>` : "")}
    <div class="pair"><div class="col">${card("The season so far", "Lifts open by day", season.body)}</div><div class="col">${card("Patterns", `${esc(M.name)}'s crowd by hour, last ${Object.keys(crData(k).days || {}).length} days`, pat.body)}</div></div>
    <details class="card" style="padding:16px 24px"><summary style="cursor:pointer;font-weight:600">Where this comes from</summary><div style="margin-top:10px;display:flex;flex-direction:column;gap:8px">${CR_SRC}</div></details>`;
}

function renderData() {
  const m = D.model, conf = Math.round((m.confidence || 0) * 100), cov = m.coverage || {}, src = D.sources || {};
  const prev = PREV.data, days = m.days_logged || 0, errs = src.errors_48h || {}, errN = Object.values(errs).reduce((a, b) => a + b, 0);
  const typDays = (m.daily || []).filter(x => x.typical && x.win.some(Boolean)).length;
  const crowdOn = Object.keys(D.crowd || {}).length > 0;
  const since = `<ul class="plain small">${[
    [prev ? (days - prev.days > 0 ? "g" : "n") : "n", prev ? `<b>${days - prev.days >= 0 ? "+" : ""}${days - prev.days} days logged</b> since ${esc(fmtDayTime(prev.at))}` : `<b>${days} days logged</b> since ${esc(dayMed(m.first_day || ""))}`],
    ["n", prev && prev.conf !== conf ? `Traffic model <b>${prev.conf}% → ${conf}%</b> trained` : `Traffic model still <b>${conf}%</b> trained${dayInfo(nowParts().iso).type !== "typical" ? ": special days don't count toward the weekly pattern" : ""}`],
    [errN ? "a" : "g", errN ? `${errN} fetch error${errN > 1 ? "s" : ""} in the last 48 hours (${Object.entries(errs).map(([k, v]) => `${esc(k)} ${v}`).join(", ")}), each retried on the next run` : "No fetch errors in the last 48 hours"]]
    .map(([t, h]) => `<li class="row" style="gap:10px;padding:5px 0;border:0"><span class="dot" style="width:8px;height:8px;background:${t === "n" ? "#4B5966" : TONE[t]}"></span><span>${h}</span></li>`).join("")}</ul>`;
  const barRow = (name, pct, sub, col) => `<div style="display:flex;flex-direction:column;gap:4px"><div class="row" style="justify-content:space-between;align-items:baseline"><b>${name}</b><span class="sg" style="font-size:22px;font-weight:600;color:${col}">${pct}%</span></div><div style="height:8px;border-radius:4px;background:var(--line)"><div style="width:${Math.max(1, pct)}%;height:8px;border-radius:4px;background:${col}"></div></div><span class="small muted">${sub}</span></div>`;
  const rcov = Object.values(m.routes || {}).map(r => Object.values(r.coverage || {}).map(c => Math.min(1, (c.n || 0) / 6))).flat(), rconf = rcov.length ? Math.round(rcov.reduce((a, b) => a + b, 0) / rcov.length * 100) : 0;
  const lastG = (m.graded || []).slice(-1)[0], dg = Object.values(D.daily_predictions || {}).filter(p => p.mean_error_min != null), dErr = dg.length ? r1(dg.reduce((a, p) => a + p.mean_error_min, 0) / dg.length) : null;
  const smart = barRow("Traffic, I-70", conf, `${Math.round(conf / 100 * 42)} of 42 typical days logged (6 of each weekday window). Holidays and breaks don't count.`, "#1F5FA8") +
    barRow("Alternate routes", rconf, "Weekend windows on each alternate, 6 typical weekends each.", "#1F5FA8") +
    barRow("Crowd", crowdOn ? 1 : 0, crowdOn ? (() => {
      // Built from the logger's own source list, so this line can't fall behind what is actually logged.
      const cs = (D.sources || {}).crowd_sources || [], order = ["waits", "cameras", "parking", "lifts", "last_mile"];
      const say = { waits: "lift waits from the Copper and Ikon Pass apps (7 AM to 5 PM; the resorts' own feeds carry none)", cameras: "people counts from the Copper, A-Basin and Winter Park base cams",
        parking: "A-Basin's lot status", lifts: "lifts open", last_mile: "weather-corrected last-mile traffic" };
      const pick = st => cs.filter(c => c.status === st).sort((a, b) => order.indexOf(a.key) - order.indexOf(b.key)).map(c => say[c.key] || esc(c.name || c.key));
      const list = a => a.length > 1 ? a.slice(0, -1).join(", ") + " and " + a[a.length - 1] : a[0] || "";
      const on = pick("trial"), next = pick("not yet"), skip = pick("skipped");
      return (on.length ? `Logging: ${list(on)}.` : "No crowd sources running.") + (next.length ? ` Coming: ${list(next)}.` : "") + (skip.length ? ` Skipped: ${list(skip)}.` : "");
    })() : "Starts with the first crowd reading.", "#6B4FD8") +
    `<div class="row" style="justify-content:space-between;padding-top:8px;border-top:1px solid var(--line)"><span class="small" style="color:var(--ink3)">${dErr != null ? `Accuracy, ${dg.length} graded day${dg.length > 1 ? "s" : ""}` : "Accuracy, last graded weekend"}</span><span><b class="sg" style="font-size:18px">${dErr != null ? dErr : lastG ? r1(lastG.mean_error_min) : "n/a"} min</b> <span class="small muted">off on average</span> <a href="#history" class="small" style="font-weight:600">History ›</a></span></div>`;
  // Training progress: running confidence after each logged day, plus where it heads at this pace.
  const counts = {}, series = (m.daily || []).map(x => { const dow = pyDow(x.d); if (x.typical) ["amW", "pmW", "pmE"].forEach((w, j) => { if (x.win[j]) counts[dow + "-" + w] = (counts[dow + "-" + w] || 0) + 1; });
    let s = 0; for (let d = 0; d < 7; d++) ["amW", "pmW", "pmE"].forEach(w => { s += Math.min(1, (counts[d + "-" + w] || 0) / 6); }); return [x.d, s / 21]; });
  const d0 = m.first_day || nowParts().iso, d1 = addDays(d0, 92), span = 92, X = iso => Math.max(0, Math.min(300, (Date.parse(iso) - Date.parse(d0)) / 864e5 / span * 300));
  const pth = series.map(([d, v], i) => `${i ? "L" : "M"}${X(d).toFixed(1)} ${(100 - v * 100).toFixed(1)}`).join("");
  const hols = (m.holidays || []).filter(([a, b]) => b >= d0 && a <= d1).map(([a, b]) => `<rect x="${X(a).toFixed(1)}" y="0" width="${Math.max(1, X(b) - X(a) + 300 / span).toFixed(1)}" height="100" fill="#C97F00" opacity=".08"></rect>`).join("");
  const perWeek = typDays && series.length ? (series[series.length - 1][1]) / Math.max(1, (Date.parse(series[series.length - 1][0]) - Date.parse(d0)) / 6048e5) : 0;
  const weeksLeft = perWeek > 0 ? (1 - (series.length ? series[series.length - 1][1] : 0)) / perWeek : null, eta = weeksLeft != null ? addDays(nowParts().iso, Math.round(weeksLeft * 7 * 1.25)) : null;
  const curV = series.length ? series[series.length - 1][1] : 0, tX = X(nowParts().iso);
  const prog = `<div style="position:relative;height:${isPhone() ? 200 : 260}px;border-bottom:1px solid #A3ADB7;border-left:1px solid var(--line)"><svg viewBox="0 0 300 100" preserveAspectRatio="none" width="100%" height="100%" style="display:block;overflow:visible" aria-label="Training progress">${hols}
      <line x1="0" x2="300" y1="50" y2="50" stroke="#CBD3DB" vector-effect="non-scaling-stroke"></line><path d="${pth}${series.length ? ` L${X(series[series.length - 1][0]).toFixed(1)} 100 L0 100 Z` : ""}" fill="#1F5FA8" opacity=".18"></path>
      <path d="${pth}" fill="none" stroke="#1F5FA8" stroke-width="2.5" vector-effect="non-scaling-stroke"></path>${eta && series.length ? `<path d="M${X(series[series.length - 1][0]).toFixed(1)} ${(100 - series[series.length - 1][1] * 100).toFixed(1)} L${X(eta).toFixed(1)} 0" fill="none" stroke="#1F5FA8" stroke-width="1.5" stroke-dasharray="4 4" opacity=".7" vector-effect="non-scaling-stroke"></path>` : ""}<line x1="${tX.toFixed(1)}" x2="${tX.toFixed(1)}" y1="0" y2="100" stroke="#0E1A24" stroke-width="1" opacity=".6" vector-effect="non-scaling-stroke"></line></svg>
      <span style="position:absolute;top:2px;left:calc(${(tX / 3).toFixed(1)}% + 6px);font-size:11px;font-weight:600;color:#0E1A24;white-space:nowrap">Today ${Math.round(curV * 100)}%</span>
      <span style="position:absolute;right:2px;top:-2px;font-size:11px;color:var(--ink2)">100%</span><span style="position:absolute;right:2px;top:calc(50% - 8px);font-size:11px;color:var(--ink2)">50%</span></div>
    <div class="axis" style="margin-top:-8px"><span style="left:0">${dayMed(d0).replace(/^\w+, /, "")}</span><span style="left:50%">${dayMed(addDays(d0, 46)).replace(/^\w+, /, "")}</span><span style="left:100%">${dayMed(d1).replace(/^\w+, /, "")}</span></div>
    <div class="row small muted" style="gap:14px;flex-wrap:wrap"><span class="row" style="gap:6px"><span style="width:14px;height:3px;background:#1F5FA8"></span>Logged</span><span class="row" style="gap:6px"><span style="width:14px;border-top:2px dashed #1F5FA8"></span>Projected</span><span class="row" style="gap:6px"><span style="width:12px;height:10px;background:rgba(245,184,65,.25)"></span>Holidays and breaks (don't count)</span></div>`;
  // Coverage grid
  // Approved Dec 1: empty cells are white with an outline; filled cells step up a slate ramp (white text from 3 of 6).
  const COVR = ["#FFFFFF", "#DDE3E9", "#B9C4CE", "#8D9DAC", "#607386", "#3E5062", "#1F2E3C"];
  const cell = (n, col) => { const v = Math.max(0, Math.min(6, Math.round(n || 0))); return `<span title="${n} of 6 days" style="display:flex;align-items:center;justify-content:center;height:28px;border-radius:4px;box-sizing:border-box;background:${COVR[v]};${v ? "" : "border:1px solid #B7C1CB;"}font-size:12px;font-weight:600;color:${v >= 3 ? "#FFFFFF" : "#0E1A24"}">${n}/6</span>`; };
  // Alternates: a day counts only when every side road covered it (the logger's routes[].days, Nov 29, 2026).
  const rvals = Object.values(m.routes || {}), rmin = f => rvals.length ? Math.min(...rvals.map(f)) : 0;
  const rcount = w => rvals.map(r => ((r.coverage || {})[w] || {}).n || 0);
  const altN = dow => rvals.length && rvals.every(r => r.days) ? rmin(r => r.days.dow[dow] || 0) : dow === 5 ? Math.min(...rcount("sat_am")) : dow === 6 ? Math.min(...rcount("sun_am")) : 0;
  const altSpecial = t => rvals.length && rvals.every(r => r.days) ? rmin(r => r.days.special[t] || 0) : t === "powder" ? 0 : special(t);
  const special = t => ((m.day_types || {})[t] || {}).days ? m.day_types[t].days.length : 0;
  // Crowd: days the crowd log covered the lift day, per mountain (the logger's crowd_coverage); the phone's one column is the fewest of the four.
  const CC = m.crowd_coverage || {}, phone = isPhone(), ccols = phone ? 1 : 4;
  const crowdN = (k, dow, t) => { const c = CC[k]; return !c ? 0 : t ? ((c.special || {})[t] || 0) : ((c.dow || [])[dow] || 0); };
  const crowdCells = (dow, t) => phone ? [Math.min(...MKEYS.map(k => crowdN(k, dow, t)))] : MKEYS.map(k => crowdN(k, dow, t));
  const gtc = `grid-template-columns:${phone ? "96px" : "130px"} repeat(${2 + ccols},minmax(0,1fr))`;
  const rows = [["Mon", 0], ["Tue", 1], ["Wed", 2], ["Thu", 3], ["Fri", 4], ["Sat", 5], ["Sun", 6]].map(([n, d]) => [n, (cov[d + "-amW"] || {}).n || 0, altN(d), crowdCells(d)])
    .concat([null, ...[["Holiday", "holiday"], ["School break", "break"], ["Storm or closure", "disrupted"]].map(([n, t]) => [n, special(t), altSpecial(t), crowdCells(null, t)]),
      ["Powder day", ((m.conditions_seen || {}).powder || []).length, altSpecial("powder"), crowdCells(null, "powder")]]);
  const grp = `<div style="display:grid;${gtc};gap:4px;font-size:12px;font-weight:600;color:var(--ink2)"><span></span><span style="grid-column:span 2;text-align:center;border-bottom:2px solid #A3ADB7;padding-bottom:3px">Traffic</span><span style="grid-column:span ${ccols};text-align:center;border-bottom:1px solid var(--line);padding-bottom:3px;color:var(--violett);border-bottom-color:#6B4FD8;border-bottom-width:2px">Crowd</span></div>`;
  const grid = grp + `<div style="display:grid;${gtc};gap:4px;font-size:12px;font-weight:600;color:var(--ink2)"><span></span><span style="text-align:center">I-70</span><span style="text-align:center">Alternates</span>${phone ? '<span style="text-align:center">Crowd</span>' : MKEYS.map(k => `<span style="text-align:center;color:var(--violett)">${esc(MTS[k].short)}</span>`).join("")}</div>` +
    rows.map(r => r ? `<div style="display:grid;${gtc};gap:4px;align-items:center"><span style="font-size:13px">${r[0]}</span>${cell(r[1])}${cell(r[2])}${r[3].map(n => cell(n, "#6B4FD8")).join("")}</div>` : `<div style="height:1px;background:var(--line);margin:4px 0"></div>`).join("");
  // Sources
  const age = iso => iso ? (Date.now() - Date.parse(iso)) / 6e4 : null;
  const tt = src.tomtom_use || {}, month = nowParts().iso.slice(0, 7);
  const srcRows = [["TomTom routes and stretches", `Every 15 min, ${ttHours()}`, src.tomtom_routing, `${(((tt.routing || {})[month]) || 0).toLocaleString("en-US")} of 20,000 free routing calls this month`, "routes"],
    ["CDOT speeds and travel times", "Every 15 min", src.last_run, "", "cdot"], ["NWS forecast", "Hourly", src.forecast, "", "forecast"], ["Open-Meteo outlook", "Every 3 hours", src.outlook, "", "outlook"],
    ["SNOTEL snow", "Hourly", src.snotel ? src.snotel.replace(" ", "T") + ":00-07:00" : null, "", "snotel"], ["Resort lifts and trails", "Twice a day", null, (D.status || {}).checked || "", "resort_status"],
    ["COtrip cameras", "Daily", src.cameras, "", "cameras"],
    ["GoI70 travel forecast", "Every 3 hours (posted Thursdays)", (D.goi70 || {}).checked, (() => { const b = (D.goi70 || {}).backfill; return b ? (b.left ? `past seasons: ${b.done} of ${b.done + b.left} archived pages read` : `past seasons: ${b.done} archived pages read`) : ""; })(), "goi70"]].map(([n, cad, at, x, key]) => { const e = errs[key] || 0, a = age(at), offHours = key === "routes" && (h => h < ((src.tomtom_hours || {}).routing || [5, 22])[0] || h >= ((src.tomtom_hours || {}).routing || [5, 22])[1] + 3)(nowParts().hour), st = e >= 3 ? "a" : a != null && a > 240 && !offHours && !/Daily|Twice/.test(cad) ? "a" : "g";
      return `<li class="row" style="gap:10px;align-items:flex-start"><span class="dot" style="width:8px;height:8px;margin-top:6px;background:${TONE[st]}"></span><span style="flex:1;min-width:0"><b style="display:block">${n}</b><span class="small muted">${cad}${at ? ", " + esc(fmtDayTime(at)) : ""}${x ? ", " + esc(x) : ""}${e ? `, ${e} error${e > 1 ? "s" : ""} in 48 h, retried` : ""}</span></span><span class="small" style="font-weight:600;color:${TONE_T[st]}">${st === "g" ? "OK" : "Flaky"}</span></li>`; }).join("") +
    (() => { const cs = src.crowd_sources || [], on = cs.filter(c => c.status === "trial").map(c => ({ last_mile: "last mile", cameras: "cameras", parking: "parking", lifts: "lifts open", waits: "lift waits" })[c.key] || c.key), next = cs.filter(c => c.status === "not yet").map(c => ({ parking: "parking" })[c.key] || c.key), skip = cs.filter(c => c.status === "skipped").map(c => ({ app_waits: "app lift waits" })[c.key] || c.key);
      const st = on.length ? (crowdOn ? "g" : "a") : "n";
      return `<li class="row" style="gap:10px;align-items:flex-start"><span class="dot" style="width:8px;height:8px;margin-top:6px;background:${st === "n" ? "#7A8794" : TONE[st]}"></span><span style="flex:1;min-width:0"><b style="display:block">Crowd: ${esc([...on, ...next].join(", "))}</b><span class="small muted">${on.length ? `Lift waits (all four) and cameras (Copper, A-Basin, Winter Park) lead at x3, A-Basin parking x2, last mile x1 after weather, lifts open nudges it` : "Not started"}${next.length ? `, ${esc(next.join(", "))} next` : ""}${skip.length ? `, ${esc(skip.join(", "))} skipped` : ""}${src.crowd ? ", " + esc(fmtDayTime(src.crowd)) : ""}</span></span><span class="small" style="font-weight:600;color:${st === "n" ? "#4B5966" : TONE_T[st]}">${st === "g" ? "Trial" : st === "a" ? "Waiting" : "Not yet"}</span></li>`; })();
  // Calendar and conditions
  const today = nowParts().iso, up = (m.holidays || []).filter(([a, b]) => b >= today).slice(0, 4);
  const md = iso => dayMed(iso).replace(/^\w+, /, "");
  const cal = `<ul class="plain">${up.map(([a, b, n]) => `<li class="row" style="justify-content:space-between"><span><b style="display:block">${esc(n)}</b><span class="small muted">${md(a)} to ${md(b)}</span></span><span class="chip">Holiday</span></li>`).join("")}</ul>
    <div style="display:grid;grid-template-columns:auto 1fr;gap:6px 12px;font-size:13px;padding-top:8px;border-top:1px solid var(--line)">${(m.pass_blackouts || []).map(pb => { const nm = (pb.pass || "").toLowerCase(), mine = nm.includes("ikon") ? S.passes.ikon : nm.includes("epic") ? S.passes.epic : false;
        const ours = /Copper, Winter Park, A-Basin and Eldora have no blackouts/i.test(pb.where || "");
        const ds = (pb.dates || []).filter(([a, b]) => b >= today).slice(0, 3).map(([a, b]) => `${md(a)} to ${md(b)}`).join(", ");
        return `<span class="muted">${esc(pb.pass.replace(" Base and Session", ""))}</span><span>${ours ? "No blackouts at Copper, Winter Park, A-Basin or Eldora" : `Blackouts ${esc(ds || "none left this season")}`}${mine ? "" : ", not your pass"}</span>`; }).join("")}
      <span class="muted">Seen so far</span><span>${Object.entries(m.conditions_seen || {}).filter(([, v]) => v.length).map(([k, v]) => `${v.length} ${k === "disrupted" ? "storm or closure" : k} weekend${v.length > 1 ? "s" : ""}`).join(", ") || "Nothing special yet"}</span></div>`;
  const FDESC = { "dashboard.json": ["Everything the page shows, one file, Every run", 1], travel: ["CDOT travel times, 15 min"], routes: [`TomTom trip times, every route, 15 min, ${ttHours()}`], routes_derived: ["I-25 direct, built from CDOT's I-70 sensors and the I-25 stretch other routes time, 15 min", 1], "cdot_coverage.json": ["What CDOT's free feeds cover beyond I-70, Once, Nov 29", 1], speed: ["Speeds by stretch, 15 min"], forecast: ["NWS forecasts as issued, Hourly"],
    snotel: ["Snow depth and temps, Hourly"], outlook: ["Five-model snow outlook, Every 3 hours"], history: ["Delay by hour, every day, Daily"], "traffic_model.json": ["Model, coverage and grades, Daily"], crowd: ["Crowd readings by source, lift waits and each lift's state changes, 15 min", 1], "crowds.json": ["Crowds tab: lifts, waits, holds, cameras and crowd by hour, Every run", 1],
    "daily_predictions.json": ["Each day's forecast and its grade, Daily", 1], errors: ["Every failed fetch, As they happen"], events: ["COtrip closures and traction laws, 15 min"], road_conditions: ["CDOT road surface reports, When they change"], resort_status: ["Lifts and trails, Twice a day"],
    "cameras.json": ["COtrip camera list, Daily"], "calendar.json": ["Holidays, breaks and blackouts"], "resort_status.json": ["Latest lifts and trails"], "routes_now.json": ["Latest trip times with route shapes, 15 min"], "outlook.json": ["Latest five-model outlook"], "recent.json": ["Last 14 days, by hour"], "state.json": ["Logger state between runs"], "goi70.json": ["GoI70 forecasts as issued, past seasons from the Wayback Machine, and grades, Every 3 hours", 1] };
  const ORDER = ["dashboard.json", "travel", "routes", "speed", "forecast", "snotel", "outlook", "history", "traffic_model.json", "crowd", "crowds.json", "daily_predictions.json", "goi70.json", "errors"];
  const fkey = pth => FDESC[pth] ? pth : pth.split("/")[0];
  const flist = [{ path: "dashboard.json", bytes: null }].concat((D.files || []).filter(f => /\.[a-z]+$/.test(f.path) && f.path !== "dashboard.json"))
    .filter(f => ORDER.includes(fkey(f.path))).sort((a, b) => ORDER.indexOf(fkey(a.path)) - ORDER.indexOf(fkey(b.path)) || a.path.localeCompare(b.path));
  const files = `<ul class="plain">${flist.map(f => { const dsc = FDESC[fkey(f.path)] || [""], sz = f.bytes ? (f.bytes > 1048576 ? r1(f.bytes / 1048576) + " MB" : Math.max(1, Math.round(f.bytes / 1024)) + " KB") : "~100 KB";
      return `<li class="row"><span style="flex:1;min-width:0"><span class="row" style="gap:8px"><code style="font-size:12px">${esc(f.path)}</code>${dsc[1] ? `<span class="chip" style="border-color:#CBD3DB;color:#1F5FA8;padding:1px 8px">New in 2.0</span>` : ""}</span><span class="small muted" style="display:block">${esc(dsc[0])}${dsc[0] ? ", " : ""}${sz}</span></span><a class="ibtn" style="width:36px;height:36px;border-radius:999px" href="${BASE + f.path}" download aria-label="Download ${esc(f.path)}"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"></path></svg></a></li>`; }).join("")}</ul>
    <p class="small muted" style="margin:0">The main files; the rest (events, road conditions, route shapes, plows and more) are in the repo. Monthly files, public on GitHub. <a href="${REPO_URL}/tree/main/data">Browse the repo ›</a></p>`;
  const L = mod("since", "Since you last looked", prev ? `Since ${fmtDayTime(prev.at)}` : `${days} days logged`, since, { label: "Since you last looked", right: prev ? `<span style="font-size:12px;color:#4B5966">Since ${esc(fmtDayTime(prev.at))}</span>` : "" }) +
    mod("smart", "How smart is it", `Traffic ${conf}%, Routes ${rconf}%, Crowd ${crowdOn ? 1 : 0}%`, smart, { label: "How smart is it" });
  const R2 = mod("prog", "Training progress", `${conf}% today${eta ? ", 100% around " + dayMed(eta).replace(/^\w+, /, "") : ""}`, prog + `<p class="small muted" style="margin:0">Only typical days count toward the weekly pattern, so holidays and breaks pause it.</p>`, { label: "Training progress", right: `<span style="font-size:12px;color:#4B5966">Traffic, I-70</span>` });
  const COV = mod("cov", "Coverage", "Days logged of 6 needed", `<div style="display:flex;flex-direction:column;gap:4px">${grid}</div><p class="small muted" style="margin:0">Weekdays count only typical days. Alternates count a day once every side road was timed through it; ${phone ? "crowd" : "each crowd column"} once ${phone ? "all four mountains were" : "the mountain was"} logged through the lift day. A special day seen fewer than 6 times is capped at 25% confidence.${((m.conditions_seen || {}).powder || []).length ? "" : " Not seen yet: a powder day."}</p>`, { label: "Coverage", right: `<span style="font-size:12px;color:#4B5966">Days logged of 6 needed</span>` });
  const SRC = mod("src", "Sources", `Last run ${fmtTime(src.last_run)}`, `<ul class="plain">${srcRows}</ul><a href="${BASE}errors/${month}.csv" class="small" style="font-weight:600">Error log ›</a>`, { label: "Sources", right: `<span style="font-size:12px;color:#4B5966">Last run ${fmtTime(src.last_run)}</span>` });
  const CAL = mod("cal", "Calendar and conditions", up.length ? `Next: ${up[0][2]}, ${dayMed(up[0][0])}` : "", cal, { label: "Calendar and conditions" });
  const FILES = mod("files", "Files", `${(D.files || []).length + 1} files, download any or all`, files, { label: "Files", right: `<a href="${REPO_URL}/archive/refs/heads/main.zip" style="font-size:12px;font-weight:600">Download all (.zip)</a>` });
  // Desktop: pairs chosen so the two sides of each row are close in height, and each row ends flush
  // (since you last looked and how smart it is beside coverage; training beside the calendar; sources beside files).
  if (isPhone()) return `<div style="display:flex;flex-direction:column;gap:14px">${L}${R2}${COV}${SRC}${CAL}${FILES}</div>`;   // phone keeps its order
  // Approved Dec 1: rows that end flush; sources and files run full width, files in three columns, so no column trails off.
  const out = `<div class="pair"><div class="col">${L}</div><div class="col">${COV}</div></div>
    <div class="pair"><div class="col">${R2}</div><div class="col">${CAL}</div></div>
    ${SRC}${FILES}`;
  return out;
}

// ---- Settings sheet ----------------------------------------------------------------------------------------------
function renderSettings() {
  const A = S.alerts, phone = isPhone();
  const sw = (key, on) => `<button class="switch${on ? " on" : ""}" data-alert="${key}" aria-pressed="${on}" aria-label="${key}"></button>`;
  const sel = (attr, opts, cur) => `<select ${attr} style="height:32px;margin:0 4px;background:#F3F5F7;color:#0E1A24;border:1px solid #A3ADB7;border-radius:8px;font:600 13px 'IBM Plex Sans';padding:0 6px">${opts.map(([v, n]) => `<option value="${v}" ${v === cur ? "selected" : ""}>${n}</option>`).join("")}</select>`;
  const item = (title, desc, key, first) => `<div class="row" style="align-items:flex-start;gap:16px;padding:${first ? "0" : "14px"} 0 14px;${first ? "" : "border-top:1px solid #CBD3DB"}"><div style="flex:1"><div style="font-weight:600;margin-bottom:4px">${title}</div><div style="font-size:12px;color:#4B5966;line-height:1.6">${desc}</div></div>${sw(key, A[key])}</div>`;
  const alerts = item("Powder day", `A weekend or holiday with at least ${sel("data-powder", [[4, "4 in"], [6, "6 in"], [8, "8 in"], [12, "12 in"]], A.powderIn)} forecast at a mountain on your passes. Sent once when it first shows, again if the pick changes.`, "powder", true)
    + item("Time to head home", `On ski days after ${clock(S.flip)}, when the drive home from the day's pick drops under ${sel("data-homemin", [[5, "+5 min"], [10, "+10 min"], [15, "+15 min"]], A.homeMin || 10)} and the planner sees it rising later.`, "home")
    + item("Closures on your routes", "Closures and traction or chain laws on I-70, Berthoud, Loveland or Boulder Canyon, from COtrip.", "closures")
    + item("Morning call", "6 AM on weekends and holidays: the verdict, the pick and when to leave.", "morning")
    + `<div style="padding-top:14px;border-top:1px solid #CBD3DB;display:flex;flex-direction:column;gap:10px"><div style="font-weight:600">Send to</div>
      <label class="row" style="gap:10px;cursor:pointer"><input type="checkbox" data-chan="push" ${A.push !== false ? "checked" : ""} style="width:20px;height:20px;accent-color:#2E9D5B">Push to ${phone ? "this" : "your"} phone <span style="font-size:12px;color:#4B5966">(needs Home Screen)</span></label>
      <label class="row" style="gap:10px;color:#4B5966"><input type="checkbox" disabled style="width:20px;height:20px">Email <span style="font-size:12px">(not set up yet)</span></label></div>`;
  const pass = `<div style="display:flex;flex-wrap:wrap;gap:8px">${[["ikon", "Ikon"], ["epic", "Epic"], ["indy", "Independent"], ["overnight", "Overnight trips"]].map(([k, n]) => `<button class="pill${S.passes[k] ? " on" : ""}" data-pass="${k}" style="font-size:14px;font-weight:500;padding:0 16px">${n}</button>`).join("")}</div><p style="margin:0;font-size:12px;color:#4B5966">${phone ? "Copper, A-Basin, Winter Park and Eldora today. " : ""}Overnight adds Aspen Snowmass and Steamboat.</p>`;
  const flip = `<div style="display:flex;gap:8px">${[[11, "11 AM"], [12, "Noon"]].map(([h, n]) => `<button class="pill${S.flip === h ? " on" : ""}" data-flip="${h}" style="font-size:14px;font-weight:500;padding:0 16px">${n}</button>`).join("")}</div>`;
  const season = `<div style="display:flex;gap:8px;flex-wrap:wrap">${[["auto", "Auto"], ["regular", "Regular"], ["off", "Off-season"]].map(([k, n]) => `<button class="pill${S.season === k ? " on" : ""}" data-season="${k}" style="font-size:14px;font-weight:500;padding:0 16px">${n}</button>`).join("")}</div><p style="margin:0;font-size:12px;color:#4B5966">Auto is in ${seasonWord(nowParts().iso)}: lift openings since yesterday show on Today. After closing day it becomes the season recap.</p>`;
  const home = `<p style="margin:0">Add Ski Day to your ${phone ? "" : "phone's "}Home Screen to open it full screen, keep the last good data when service drops, and get push alerts on iPhone.</p><details><summary class="pill" style="display:inline-flex;align-items:center;background:#0E1A24;color:#FFFFFF;font-size:14px;list-style:none">How to add</summary><p style="margin:10px 0 0;font-size:13px;color:#2C3A47">In Safari, tap Share, then Add to Home Screen. Open Ski Day from the new icon once so it can ask to send alerts.</p></details>`;
  const foot = `<p style="margin:0;font-size:12px;color:#4B5966">Alerts are saved on this device. Sending them needs push set up (a stored subscription), which is next on the list. The old page is still at <a href="../classic/">/classic/</a>.</p>`;
  const kick = t => `<div class="kick">${t}</div>`;
  if (phone) {
    const grp = (t, body) => `<div class="row" style="justify-content:space-between;margin-top:6px">${kick(t)}<span class="pip" style="margin-top:0"></span></div><div class="card" style="padding:16px;gap:12px">${body}</div>`;
    return `<div class="row" style="gap:12px"><button class="ibtn" data-close aria-label="Back"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M15 6l-6 6 6 6"></path></svg></button><h2 class="sg" style="margin:0;font-size:22px;font-weight:600">Alerts and settings</h2></div>
      ${grp("Alerts", alerts)}${grp("Mountains and passes", pass)}${grp("Page", `<div style="font-weight:600">Switch to the drive home at</div>${flip}<div style="border-top:1px solid #CBD3DB;padding-top:12px;font-weight:600">Season</div>${season}`)}${grp("Home Screen", home)}${foot}`;
  }
  return `<div class="row" style="justify-content:space-between"><h2 class="sg" style="margin:0;font-size:28px;font-weight:600">Alerts and settings</h2><button class="ibtn" data-close aria-label="Close">✕</button></div>
    <div style="display:grid;grid-template-columns:minmax(0,1fr) minmax(0,.8fr);gap:40px;align-items:start"><div style="display:flex;flex-direction:column;gap:10px">${kick("Alerts")}<div style="border-top:1px solid #CBD3DB;padding-top:14px">${alerts}</div></div>
      <div style="display:flex;flex-direction:column;gap:12px">${kick("Mountains and passes")}${pass}${kick("Switch to the drive home at")}${flip}${kick("Season")}${season}<div style="border:1px solid #CBD3DB;border-radius:16px;padding:16px;display:flex;flex-direction:column;gap:10px">${kick("Home Screen")}${home}</div></div></div>
    <div style="border-top:1px solid #CBD3DB;padding-top:14px">${foot}</div>`;
}

const openSheet = (html, full) => { $("sheetpane").innerHTML = html; $("sheet").classList.toggle("full", !!full); $("sheet").classList.add("on"); };
// ---- Render and events ------------------------------------------------------------------------------------------
let histData = null;
function render() {
  const tab = (location.hash || "#today").slice(1);
  UI.tab = ["today", "week", "history", "crowds", "data"].includes(tab) ? tab : "today";
  document.querySelectorAll("nav a").forEach(a => a.classList.toggle("on", a.getAttribute("href") === "#" + UI.tab));
  const { hour } = nowParts();
  const fresh = (Date.now() - Date.parse(D.updated)) / 6e4 < 40, { iso: tIso } = nowParts();
  $("sub").innerHTML = UI.tab === "today" ? `<span style="width:7px;height:7px;border-radius:50%;background:${fresh ? "#2E9D5B" : "#C97F00"}" title="${fresh ? "Live" : "Data is more than 40 minutes old"}"></span>${dayMed(tIso).replace(",", "")}, ${fmtTime(D.updated)}, ${seasonWord(tIso)}` : UI.tab === "week" ? `${dayMed(tIso).replace(",", "")}, forecast from ${fmtTime((D.outlook || {}).updated)}` : UI.tab === "history" ? "History, logged data" : UI.tab === "crowds" ? `Crowds, ${CR && CR.updated ? "updated " + fmtTime(CR.updated) : "lift lines, lifts and cameras"}` : "Data, model, sources and files";
  $("sub").innerHTML = $("sub").innerHTML.split(", ").map(x => `<span>${x}</span>`).join("");
  $("bell").style.display = UI.tab === "today" ? "" : "none"; $("belldot").style.display = powderPick() ? "" : "none";
  if (UI.tab === "week" && !UI.weekDay) { const wd = weekDays(); UI.weekDay = wd[0]; }
  const wIso = UI.weekDay || nowParts().iso, lift = liftFor(wIso);
  $("headchip").innerHTML = UI.tab === "week" ? `<span class="chip" style="border-color:#F2D9A6;color:#8F5A00">Traffic: ${trafficSource(wIso)}${isPhone() ? "" : isOffDay(wIso) && lift > 1 ? `, holiday +${Math.round((lift - 1) * 100)}%` : ""}</span>` : "";
  $("gear").style.display = UI.tab === "week" && isPhone() ? "none" : "";
  let html = "";
  try {
    if (UI.tab === "today") html = renderToday();
    else if (UI.tab === "week") html = renderWeek();
    else if (UI.tab === "history") { if (!UI.histDay) UI.histDay = addDays(nowParts().iso, -1); html = renderHistory(histData && histData.iso === UI.histDay ? histData : null);
      if (!histData || histData.iso !== UI.histDay) loadHistory(UI.histDay).then(h => { histData = { iso: UI.histDay, ...h }; if (UI.tab === "history") render(); }); }
    else if (UI.tab === "crowds") html = renderCrowds();
    else html = renderData();
  } catch (e) { console.error(e); html = `<div class="err">Something broke drawing this tab: ${esc(e.message)}. The data loaded fine; this is a page bug.</div>`; }
  $("main").innerHTML = `<div style="display:flex;flex-direction:column;gap:${isPhone() ? 14 : 20}px">${html}</div>`;
  drawRealMap();
}
// Rows that act as buttons (role="button" on a li or div) answer Enter and Space like buttons do.
document.addEventListener("keydown", ev => { const t = ev.target; if ((ev.key === "Enter" || ev.key === " ") && t && t.getAttribute && t.getAttribute("role") === "button" && t.tagName !== "BUTTON") { ev.preventDefault(); t.click(); } });
document.addEventListener("click", ev => {
  const t = ev.target.closest("[data-hgo],[data-wcell],[data-pick],[data-dest],[data-win],[data-compare],[data-dismiss],[data-goweek],[data-settings],[data-ph],[data-mapmode],[data-tog],[data-dir],[data-m],[data-day],[data-wdir],[data-cm],[data-crm],[data-crcmp],[data-crmet],[data-crgo],[data-hday],[data-hdir],[data-hm],[data-close],[data-alert],[data-pass],[data-flip],[data-season],[data-wh],[data-hh],[data-crh],.bars i[data-h]");
  if (!t) return;
  const d = t.dataset;
  if (d.tog) { if (!isPhone()) return; const sec = $("m-" + d.tog); const c = !sec.classList.contains("closed"); sec.classList.toggle("closed", c); t.setAttribute("aria-expanded", !c); c ? UI.closed.add(d.tog) : UI.closed.delete(d.tog); store.set("closed", [...UI.closed]); return; }
  if (d.hgo) { ev.preventDefault(); UI.histDay = d.hgo; UI.histHour = null; render(); return; }
  if ("pick" in d) { openSheet(renderPicker(), false); return; }
  if (d.dest) { setDest(d.dest); $("sheet").classList.remove("on"); hideTip(true); }
  else if (d.win != null) { UI.win = +d.win; UI.selHour = null; UI.pinAt = pinNow(); }
  else if ("compare" in d) UI.compare = !UI.compare;
  else if (d.ph != null) { UI.selHour = UI.selHour === +d.ph || (UI.selHour == null && +d.ph === nowParts().hour) ? null : +d.ph; UI.pinAt = pinNow(); }
  else if ("dismiss" in d) { const snow = {}; MKEYS.forEach(k => { snow[k] = {}; weekDays().slice(0, 3).forEach(iso => { const x = dayScore(k, iso); if (x) snow[k][iso] = x.during; }); });
    PREV.snap = { at: D.updated, seen: new Date().toISOString(), lifts: Object.fromEntries(MKEYS.map(k => [k, statusOf(k).lifts])), snow }; store.set("snap", PREV.snap); }
  else if (d.goweek) { ev.preventDefault(); UI.weekDay = d.goweek; location.hash = "#week"; return; }
  else if ("settings" in d) { ev.preventDefault(); openSheet(renderSettings(), true); return; }
  else if (d.mapmode) { UI.mapMode = d.mapmode; store.set("mapMode", UI.mapMode); }
  else if (d.dir) { UI.dir = d.dir; UI.selHour = null; UI.win = null; }
  else if (d.m) { if (d.m === dest() && openMtn() === d.m) UI.openM = ""; else setDest(d.m); }
  else if (d.wcell) { const [k, day] = d.wcell.split("|"); UI.weekDay = day; setDest(k); UI.crowdM = null; }
  else if (d.day) { UI.weekDay = d.day; UI.crowdM = null; UI.weekHour = null; }
  else if (d.wdir) { UI.weekDir = d.wdir; UI.weekHour = null; }
  else if (d.cm) { setDest(d.cm); UI.crowdM = null; }
  else if (d.crm) { setDest(d.crm); UI.crCmp = null; UI.crHour = null; }
  else if (d.crcmp) UI.crCmp = d.crcmp;
  else if (d.crmet) UI.crMet = d.crmet;
  else if (d.crgo) { ev.preventDefault(); setDest(d.crgo); location.hash = "#crowds"; return; }
  else if (d.hday) { UI.histDay = addDays(UI.histDay, +d.hday); UI.histHour = null; }
  else if (d.hdir) { UI.histDir = d.hdir; UI.histHour = null; }
  else if (d.hm) setDest(d.hm);
  else if (d.wh != null) UI.weekHour = UI.weekHour === +d.wh ? null : +d.wh;
  else if (d.crh != null) UI.crHour = UI.crHour === +d.crh ? null : +d.crh;
  else if (d.hh != null) UI.histHour = UI.histHour === +d.hh ? null : +d.hh;
  else if (d.h != null && t.matches(".bars i")) { UI.selHour = +d.h; UI.pinAt = pinNow(); }
  else if ("close" in d) { $("sheet").classList.remove("on"); return; }
  else if (d.alert) { S.alerts[d.alert] = !S.alerts[d.alert]; saveSettings(); $("sheetpane").innerHTML = renderSettings(); return; }
  else if (d.pass) { S.passes[d.pass] = !S.passes[d.pass]; saveSettings(); $("sheetpane").innerHTML = renderSettings(); render(); return; }
  else if (d.flip) { S.flip = +d.flip; saveSettings(); $("sheetpane").innerHTML = renderSettings(); render(); return; }
  else if (d.season) { S.season = d.season; saveSettings(); $("sheetpane").innerHTML = renderSettings(); render(); return; }
  // Dec 3 (Ian: clicking mountains made the page jump): keep what was clicked where it was on screen.
  const keyAttr = [...t.attributes].find(a => a.name.startsWith("data-") && a.name !== "data-mt" && a.name !== "data-mv"), top0 = t.getBoundingClientRect().top;
  const sel = keyAttr && `[${keyAttr.name}="${CSS.escape(keyAttr.value)}"]`, idx = sel ? [...document.querySelectorAll(sel)].indexOf(t) : -1;
  render();
  if (sel && idx >= 0 && !t.closest("#sheet")) { const n = document.querySelectorAll(sel)[idx];
    if (n && n.getClientRects().length) { const dy = n.getBoundingClientRect().top - top0; if (Math.abs(dy) > 1) scrollBy(0, dy); } }
});
document.addEventListener("change", ev => {
  if (ev.target.id === "hdate" && ev.target.value) { UI.histDay = ev.target.value; UI.histHour = null; render(); }
  if (ev.target.matches("[data-powder]")) { S.alerts.powderIn = +ev.target.value; saveSettings(); }
  if (ev.target.matches("[data-homemin]")) { S.alerts.homeMin = +ev.target.value; saveSettings(); }
  if (ev.target.matches("[data-chan]")) { S.alerts.push = ev.target.checked; saveSettings(); }
});
$("bell").onclick = () => { openSheet(renderSettings(), true); };
$("gear").onclick = () => { openSheet(renderSettings(), true); };
$("sheet").onclick = ev => { if (ev.target.id === "sheet") $("sheet").classList.remove("on"); };
addEventListener("hashchange", render);
let lastW = innerWidth; addEventListener("resize", () => { if ((innerWidth < 900) !== (lastW < 900)) render(); lastW = innerWidth; });
async function loadCams() { try { const c = await fetch(BASE + "cameras.json", { cache: "no-store" }).then(r => r.json()); CAMS = c.cameras || []; } catch (e) { CAMS = []; } render(); }

// ---- Load: one small file, refreshed after each logger run, paused while hidden -------------------------------------
async function load(first) {
  try {
    const r = await fetch(BASE + "dashboard.json", { cache: "no-store" });
    if (!r.ok) throw new Error(r.status === 404 ? "dashboard.json isn't there yet. It appears after the logger's next run (every 15 minutes)." : "HTTP " + r.status);
    const fresh = await r.json();
    if (D && fresh.updated === D.updated) return;
    D = fresh; MAP = MAPDATA;
    render();
    if (UI.tab === "crowds") loadCrowds();
    if (first) {
      // Remember what you saw, for "since you last looked" (only once you've been away 30 minutes).
      const prev = store.get("snap", null);
      if (!prev || Date.now() - Date.parse(prev.seen || prev.at) > 30 * 6e4) {
        const snow = {}; MKEYS.forEach(k => { snow[k] = {}; weekDays().slice(0, 3).forEach(iso => { const d = dayScore(k, iso); if (d) snow[k][iso] = d.during; }); });
        store.set("snap", { at: D.updated, seen: new Date().toISOString(), lifts: Object.fromEntries(MKEYS.map(k => [k, statusOf(k).lifts])), snow });
        const dp = store.get("dataSnap", null);
        if (!dp || Date.now() - Date.parse(dp.seen) > 30 * 6e4) store.set("dataSnap", { at: D.updated, seen: new Date().toISOString(), days: D.model.days_logged || 0, conf: Math.round((D.model.confidence || 0) * 100) });
      }
      if (openMtn()) loadCams();
    }
  } catch (e) {
    console.error(e);
    if (!D) $("main").innerHTML = `<div class="err"><b>Couldn't load the latest run.</b> ${esc(e.message)} <a href="../classic/">Use the old page</a> in the meantime.</div>`;
  }
}
load(true);
setInterval(() => { if (!document.hidden) load(false); }, 5 * 60 * 1000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(false); });
})();
