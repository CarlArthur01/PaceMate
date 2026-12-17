"use strict";
/* Passanalys: en helsida per pass. Synkade grafer (fart, puls, kadens, effekt, höjd) med gemensamt hårkors,
   markering genom att dra, zoom, intervaller, pulsåterhämtning, zoner, pulsdrift och rutt.
   All tid lagras i sekunder från start. I distansläge räknas sekunder om till meter bara för x-axeln. */
const PV = (() => {
  // Mätvärdesfärger (DESIGN.md, Metric colors): egna nyanser, så att sport-, nivå- och zonfärgerna behåller sin betydelse.
  const SPEED = "#A9C7D3", HR = "#E08A9B", CAD = "#C8C2A0", PW = "#C9A9D9", ALT = "#6F8F84";
  const SEL = "rgba(91,239,168,.16)", WORK = "rgba(91,239,168,.055)";
  let st = null;

  const n1 = v => C.num(v, 1), r0 = v => String(Math.round(v));
  const mmss = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = s % 60; return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0"); };
  const drop = v => v == null ? "–" : v >= 0 ? "−" + v : "+" + (-v);   // pulsfall: minus = pulsen sjönk, plus = den steg
  const km = m => C.num(m / 1000, m < 10000 ? 2 : 1) + " km";
  const isRun = () => st.sport === "run";
  const speedTxt = v => !v || v < 0.3 ? "–" : isRun() ? mmss(1000 / v) + "/km" : n1(v * 3.6) + " km/h";

  function bs(arr, x) {            // första index med arr[i] >= x
    let lo = 0, hi = arr.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (arr[m] < x) lo = m + 1; else hi = m; }
    return Math.min(lo, arr.length - 1);
  }
  function smooth(t, a, w) {       // glidande medel över w sekunder, centrerat
    if (!a || w <= 1) return a;
    const out = new Array(a.length); let lo = 0, hi = 0, sum = 0, cnt = 0;
    for (let i = 0; i < a.length; i++) {
      while (hi < a.length && t[hi] <= t[i] + w / 2) { if (a[hi] != null) { sum += a[hi]; cnt++; } hi++; }
      while (t[lo] < t[i] - w / 2) { if (a[lo] != null) { sum -= a[lo]; cnt--; } lo++; }
      out[i] = a[i] == null || !cnt ? null : sum / cnt;
    }
    return out;
  }
  const pct = (v, p) => v.length ? v[Math.min(v.length - 1, Math.max(0, Math.floor(v.length * p)))] : null;

  // ---------- data ----------
  function prepare(d, a) {
    const t = d.t, D = d.dist ? d.dist.slice() : null;
    if (D) { let last = 0; for (let i = 0; i < D.length; i++) { if (D[i] == null || D[i] < last) D[i] = last; else last = D[i]; } }
    st = { a, d, t, D, sport: d.sport || a.sport, mode: "time", sm: 10, sel: null, view: [0, t[t.length - 1]], hover: null, zones: d.zones || [] };
    st.hasDist = !!(D && D[D.length - 1] > 200);
    st.gps = !!(d.lat && d.lon && d.lat.filter((x, i) => x != null && d.lon[i] != null).length >= 10);   // inomhuspass har ofta en tom lat-kolumn
    st.panels = [];
    const cover = k => d[k] && d[k].filter(x => x != null).length > d[k].length * 0.1;
    if (cover("v")) st.panels.push({ k: "v", name: isRun() ? (d.lat ? "Fart" : "Fart <em>ungefärlig, utan GPS</em>") : "Hastighet", color: SPEED, h: 150, invert: isRun(), area: true,
      plot: v => v == null ? null : isRun() ? (v < 0.8 ? null : 1000 / v) : v * 3.6, fmt: y => isRun() ? mmss(y) : n1(y), unit: isRun() ? "/km" : " km/h", smooth: true });
    if (cover("hr")) st.panels.push({ k: "hr", name: "Puls", color: HR, h: 150, plot: v => v, fmt: r0, unit: " slag/min", zones: true, smooth: "light" });
    if (cover("cad")) st.panels.push({ k: "cad", name: "Kadens", color: CAD, h: 96, plot: v => v ? v : null, fmt: r0, unit: isRun() ? " steg/min" : " rpm", smooth: true });
    if (cover("pw")) st.panels.push({ k: "pw", name: isRun() ? "Effekt <em>klockans skattning</em>" : "Effekt", color: PW, h: 96, plot: v => v, fmt: r0, unit: " W", smooth: true });
    if (cover("alt")) st.panels.push({ k: "alt", name: "Höjd", color: ALT, h: 86, plot: v => v, fmt: r0, unit: " m", area: true });
    series();
  }
  function series() {
    st.panels.forEach(p => {
      const raw = st.d[p.k].map(p.plot), w = p.smooth === true ? st.sm : p.smooth === "light" ? Math.min(st.sm, 5) : 1;
      p.y = smooth(st.t, raw, w);
    });
  }
  const X = i => st.mode === "dist" ? st.D[i] : st.t[i];                       // x-värde för index
  const xOfSec = s => st.mode === "dist" ? st.D[bs(st.t, s)] : s;
  function secOfX(x) {
    if (st.mode !== "dist") return x;
    let lo = 0, hi = st.D.length - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if (st.D[m] < x) lo = m + 1; else hi = m; }
    return st.t[lo];
  }

  // ---------- statistik för ett tidsintervall ----------
  function stats(s, e) {
    const t = st.t, d = st.d, i = bs(t, s), j = bs(t, e), o = { dur: t[j] - t[i] };
    const mean = k => { let a = 0, n = 0; for (let x = i; x <= j; x++) if (d[k] && d[k][x] != null) { a += d[k][x]; n++; } return n ? a / n : null; };
    const max = k => { let m = null; for (let x = i; x <= j; x++) if (d[k] && d[k][x] != null && (m == null || d[k][x] > m)) m = d[k][x]; return m; };
    if (st.D) o.dist = st.D[j] - st.D[i];
    o.v = o.dist > 20 && o.dur ? o.dist / o.dur : mean("v");
    o.hr = mean("hr"); o.hrmax = max("hr"); o.cad = mean("cad"); o.pw = mean("pw");
    if (d.alt) { let g = 0, prev = null; for (let x = i; x <= j; x++) { const v = d.alt[x]; if (v == null) continue; if (prev != null && v > prev && v - prev < 5) g += v - prev; prev = v; } o.gain = g; }
    return o;
  }

  // ---------- grafer ----------
  function ticks(lo, hi, n, again) {
    const raw = (hi - lo) / n, mag = Math.pow(10, Math.floor(Math.log10(raw || 1))), r = raw / mag;
    const step = (r <= 1 ? 1 : r <= 2 ? 2 : r <= 5 ? 5 : 10) * mag, out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(Math.round(v * 1e6) / 1e6);
    return out.length < Math.min(3, n) && !again ? ticks(lo, hi, n * 2, true) : out;
  }
  function paceTicks(lo, hi) {
    const span = hi - lo, step = span > 600 ? 120 : span > 240 ? 60 : span > 100 ? 30 : 15, out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(v);
    return out;
  }
  function timeTicks(a, b, w) {
    const span = b - a, want = Math.max(3, Math.floor(w / 90)), cand = st.mode === "dist" ? [100, 200, 250, 500, 1000, 2000, 5000, 10000] : [30, 60, 120, 300, 600, 900, 1200, 1800, 3600];
    const step = cand.find(c => span / c <= want) || cand[cand.length - 1], out = [];
    for (let v = Math.ceil(a / step) * step; v <= b; v += step) out.push(v);
    return { v: out, fmt: st.mode === "dist" ? (x => C.num(x / 1000, step < 1000 ? 1 : 0) + " km") : mmss };
  }

  function render() {
    const el = $("#pv-stack"); if (!el || !st) return;
    const W = Math.max(300, el.clientWidth), L = 52, R = 14;
    st.geo = { W, L, R, iw: W - L - R };
    const x0 = xOfSec(st.view[0]), x1 = xOfSec(st.view[1]) || 1;
    st.geo.x0 = x0; st.geo.x1 = x1;
    const px = x => L + (x - x0) / (x1 - x0 || 1) * st.geo.iw;
    const i0 = bs(st.t, st.view[0]), i1 = bs(st.t, st.view[1]);
    const every = Math.max(1, Math.floor((i1 - i0) / (st.geo.iw * 1.5)));
    const tt = timeTicks(x0, x1, st.geo.iw);
    let html = "";
    st.panels.forEach((p, pi) => {
      const vis = [];
      for (let i = i0; i <= i1; i++) if (p.y[i] != null) vis.push(p.y[i]);
      vis.sort((a, b) => a - b);
      let lo, hi;
      if (p.k === "v") { lo = pct(vis, 0.01); hi = pct(vis, isRun() ? 0.97 : 0.995); }
      else { lo = vis[0]; hi = vis[vis.length - 1]; }
      if (lo == null) { lo = 0; hi = 1; }
      const pad = (hi - lo) * 0.1 || 1; lo -= pad; hi += pad;
      if (p.k === "cad" || p.k === "pw") lo = Math.max(0, lo);
      const H = p.h, T = 8, B = pi === st.panels.length - 1 ? 24 : 6, ih = H - T - B;
      const py = v => { const c = Math.max(lo, Math.min(hi, v)); return T + ih * (p.invert ? (c - lo) / (hi - lo) : 1 - (c - lo) / (hi - lo)); };
      p.py = py; p.geo = { T, ih, H };
      let g = "";
      if (p.zones && st.zones.length) st.zones.forEach(z => {
        const zl = z.lo == null ? lo : z.lo, zh = z.hi == null ? hi : z.hi + 1;
        if (zh < lo || zl > hi) return;
        const ya = py(Math.min(hi, zh)), yb = py(Math.max(lo, zl));
        g += `<rect x="${L}" y="${ya}" width="${st.geo.iw}" height="${Math.max(0, yb - ya)}" fill="${C.ZONE[z.z - 1]}" opacity=".09"/>`;
        if (yb - ya >= 14) g += `<text x="${W - R - 3}" y="${(ya + yb) / 2 + 4}" text-anchor="end" class="ax" opacity=".75">Z${z.z}</text>`;
      });
      (st.d.work || []).forEach(w => { if (w.e < st.view[0] || w.s > st.view[1]) return; const a = px(xOfSec(w.s)), b = px(xOfSec(w.e)); g += `<rect x="${Math.max(L, a)}" y="${T}" width="${Math.max(1, Math.min(L + st.geo.iw, b) - Math.max(L, a))}" height="${ih}" fill="${WORK}"/>`; });
      const yt = p.k === "v" && isRun() ? paceTicks(lo, hi) : ticks(lo, hi, p.h > 100 ? 4 : 2);
      yt.forEach(v => { g += `<line x1="${L}" x2="${W - R}" y1="${py(v)}" y2="${py(v)}" stroke="rgba(150,255,205,.07)"/><text x="${L - 8}" y="${py(v) + 4}" text-anchor="end" class="ax">${esc(p.fmt(v))}</text>`; });
      tt.v.forEach(v => { g += `<line x1="${px(v)}" x2="${px(v)}" y1="${T}" y2="${T + ih}" stroke="rgba(150,255,205,.045)"/>`; });
      let d = "", pen = false, first = null, lastX = null, sum = 0, cnt = 0, vlo = Infinity, vhi = -Infinity;
      for (let i = i0; i <= i1; i += every) {
        const v = p.y[i];
        if (v == null) { pen = false; continue; }
        sum += v; cnt++; if (v < vlo) vlo = v; if (v > vhi) vhi = v;
        const x = px(X(i)).toFixed(1), y = py(v).toFixed(1);
        d += (pen ? "L" : "M") + x + "," + y; pen = true; if (first == null) first = x; lastX = x;
      }
      if (p.area && d) g += `<path d="${d.replace(/M/g, "L").replace(/^L/, "M")}L${lastX},${T + ih}L${first},${T + ih}Z" fill="${p.color}" opacity=".13"/>`;
      g += `<path d="${d}" fill="none" stroke="${p.color}" stroke-width="1.6" stroke-linejoin="round"/>`;
      if (B > 10) tt.v.forEach(v => { g += `<text x="${px(v)}" y="${H - 7}" text-anchor="middle" class="ax">${esc(tt.fmt(v))}</text>`; });
      g += `<rect class="pv-sel" x="0" y="${T}" width="0" height="${ih}" fill="${SEL}" stroke="rgba(91,239,168,.5)"/>`;
      g += `<line class="pv-x" x1="0" x2="0" y1="${T}" y2="${T + ih}" stroke="#E6EFEA" stroke-opacity=".55" visibility="hidden"/><circle class="pv-dot" r="4.5" fill="${p.color}" stroke="#0F1714" stroke-width="2" visibility="hidden"/>`;
      html += `<div class="pv-panel" data-k="${p.k}"><div class="pv-ph"><span><i style="background:${p.color}"></i>${p.name}</span><b class="pv-val"></b></div>
        <svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="${esc(p.name.replace(/<[^>]+>/g, "") + " " + mmss(st.view[0]) + " till " + mmss(st.view[1]) + (cnt ? ": snitt " + p.fmt(sum / cnt) + ", mellan " + p.fmt(vlo) + " och " + p.fmt(vhi) : ": ingen data"))}">${g}</svg></div>`;
    });
    el.innerHTML = html;
    drawSel(); readout(); drawRoute();
  }

  function drawSel(prev) {
    const s = prev || st.sel, px = x => st.geo.L + (x - st.geo.x0) / (st.geo.x1 - st.geo.x0 || 1) * st.geo.iw;
    document.querySelectorAll("#pv-stack .pv-sel").forEach(r => {
      if (!s) { r.setAttribute("width", 0); return; }
      const a = Math.max(st.geo.L, px(xOfSec(s[0]))), b = Math.min(st.geo.L + st.geo.iw, px(xOfSec(s[1])));
      r.setAttribute("x", a); r.setAttribute("width", Math.max(0, b - a));
    });
  }

  const isZoomed = () => st.view[0] > 0 || st.view[1] < st.t[st.t.length - 1];
  const scope = () => st.sel || (isZoomed() ? st.view : [0, st.t[st.t.length - 1]]);   // det som visas: markering, zoomat utsnitt eller hela passet
  function resetView() { st.sel = null; st.view = [0, st.t[st.t.length - 1]]; render(); }

  function readout() {
    // Värden i panelrubrikerna: vid hårkorset, annars snitt för markering eller hela passet.
    const i = st.hover != null ? bs(st.t, st.hover) : null, S = i == null ? stats(...scope()) : null;
    if (S && !st.sel && !isZoomed() && st.a) {          // hela passet: klockans värden, som i sammanfattningen
      const A = st.a;
      if (A.elev_m != null) S.gain = A.elev_m;
      if (A.distance_m && A.duration_s) S.v = A.distance_m / A.duration_s;
      if (A.avg_hr) S.hr = A.avg_hr;
    }
    st.panels.forEach(p => {
      const box = document.querySelector(`.pv-panel[data-k="${p.k}"] .pv-val`); if (!box) return;
      let v;
      if (i != null) v = p.y[i];
      else v = p.k === "v" ? (S.v ? p.plot(S.v) : null) : p.k === "hr" ? S.hr : p.k === "cad" ? S.cad : p.k === "pw" ? S.pw : null;
      box.textContent = v == null ? (p.k === "alt" && S ? "+" + Math.round(S.gain || 0) + " m stigning" : "") : (i == null ? "snitt " : "") + p.fmt(v) + p.unit;
    });
    summary();
  }

  function summary() {
    const box = $("#pv-sum"); if (!box) return;
    const zoomed = isZoomed(), full = !st.sel && !zoomed, rng = scope(), key = rng.join("-") + (st.sel ? "s" : "") + (zoomed ? "z" : "");
    if (box.dataset.key === key) return;                // bygg bara om när utsnittet ändras, inte vid varje musrörelse
    box.dataset.key = key;
    const S = stats(...rng), A = st.a;
    if (full && A) {                                   // hela passet: klockans egna värden, samma som i rubriken
      if (A.duration_s) S.dur = A.duration_s;
      if (A.distance_m) { S.dist = A.distance_m; S.v = A.distance_m / A.duration_s; }
      if (A.avg_hr) S.hr = A.avg_hr; if (A.max_hr) S.hrmax = A.max_hr;
      if (A.elev_m != null) S.gain = A.elev_m;
    }
    const chip = (k, v) => v == null || v === "" ? "" : `<span class="chip"><span>${k}</span><b>${v}</b></span>`;
    box.innerHTML = `<div class="pv-sumh"><b>${full ? "Hela passet <span class=\"muted small\">enligt klockan</span>" : (st.sel ? "Markering " : "Visar ") + mmss(rng[0]) + "–" + mmss(rng[1])}</b>
      <span class="pv-sumb">${full ? '<span class="muted small pv-hint">Dra i en graf för att markera en del av passet</span>' : (st.sel ? '<button class="ghost" id="pv-zoom">Zooma in</button><button class="quiet" id="pv-clear">Rensa</button>' : "") + (zoomed ? '<button class="ghost" id="pv-zoomout">Visa hela passet</button>' : "")}</span></div>
      <div class="chips">${chip("Tid", mmss(S.dur))}${S.dist > 20 ? chip("Sträcka", km(S.dist)) : ""}${S.v ? chip(isRun() ? "Fart" : "Snittfart", speedTxt(S.v)) : ""}
      ${S.hr ? chip("Snittpuls", Math.round(S.hr)) : ""}${S.hrmax ? chip("Maxpuls", S.hrmax) : ""}</div>`;
    if ($("#pv-zoomout")) $("#pv-zoomout").onclick = resetView;
    if (st.sel) {
      $("#pv-zoom").onclick = () => { st.view = st.sel.slice(); st.sel = null; render(); };
      $("#pv-clear").onclick = () => { st.sel = null; drawSel(); readout(); drawRoute(); };
    }
  }

  function hoverAt(sec) {
    st.hover = sec;
    const i = bs(st.t, sec), x = st.geo.L + (X(i) - st.geo.x0) / (st.geo.x1 - st.geo.x0 || 1) * st.geo.iw;
    st.panels.forEach(p => {
      const pan = document.querySelector(`.pv-panel[data-k="${p.k}"]`); if (!pan) return;
      const ln = pan.querySelector(".pv-x"), dot = pan.querySelector(".pv-dot");
      ln.setAttribute("x1", x); ln.setAttribute("x2", x); ln.setAttribute("visibility", "visible");
      if (p.y[i] != null) { dot.setAttribute("cx", x); dot.setAttribute("cy", p.py(p.y[i])); dot.setAttribute("visibility", "visible"); } else dot.setAttribute("visibility", "hidden");
    });
    const tp = $("#pv-tip");
    if (tp) { tp.textContent = mmss(st.t[i]) + (st.D ? " · " + km(st.D[i]) : ""); tp.hidden = false; const tw = tp.offsetWidth; tp.style.left = Math.min(st.geo.W - tw, Math.max(0, x - tw / 2)) + "px"; }
    readout(); routeDot(i);
  }
  function hoverOff() {
    st.hover = null;
    document.querySelectorAll("#pv-stack .pv-x, #pv-stack .pv-dot").forEach(e => e.setAttribute("visibility", "hidden"));
    const tp = $("#pv-tip"); if (tp) tp.hidden = true;
    readout(); routeDot(null);
  }

  function bindStack() {
    const el = $("#pv-wrap");
    const secAt = ev => { const r = $("#pv-stack").getBoundingClientRect(), x = ev.clientX - r.left; const xv = st.geo.x0 + (x - st.geo.L) / st.geo.iw * (st.geo.x1 - st.geo.x0); return Math.max(st.view[0], Math.min(st.view[1], secOfX(xv))); };
    let down = null, moved = false;
    el.addEventListener("pointerdown", ev => { if (ev.button) return; down = secAt(ev); moved = false; el.setPointerCapture(ev.pointerId); });
    el.addEventListener("pointermove", ev => {
      const s = secAt(ev); hoverAt(s);
      if (down != null && Math.abs(s - down) > (st.view[1] - st.view[0]) * 0.006) { moved = true; drawSel([Math.min(down, s), Math.max(down, s)]); }
    });
    el.addEventListener("pointerup", ev => {
      if (down == null) return;
      const s = secAt(ev);
      if (moved) st.sel = [Math.min(down, s), Math.max(down, s)];
      else if (st.sel && (s < st.sel[0] || s > st.sel[1])) st.sel = null;
      down = null; drawSel(); readout(); drawRoute();
      if (ev.pointerType !== "mouse") setTimeout(hoverOff, 1800);
    });
    el.addEventListener("pointerleave", ev => { if (ev.pointerType === "mouse" && down == null) hoverOff(); });
    // Avbruten gest (systemet tar över fingret, samtal, appbyte): släpp draget så att markeringen inte fastnar.
    const cancel = () => { if (down == null) return; down = null; moved = false; drawSel(); hoverOff(); };
    el.addEventListener("pointercancel", cancel);
    el.addEventListener("lostpointercapture", cancel);
    el.addEventListener("dblclick", resetView);
  }

  // ---------- rutt ----------
  // 3D-karta med terräng (routemap.js) när den går att ladda, annars den platta SVG-rutten nedan.
  const zoneOf = h => { if (h == null || !st.zones.length) return -1; for (let k = st.zones.length - 1; k >= 0; k--) if (st.zones[k].lo == null || h >= st.zones[k].lo) return k; return 0; };
  const zoneColor = z => z < 0 ? C.MUTED : C.ZONE[z];
  function routeCard() {
    const how = matchMedia("(pointer: coarse)").matches ? "Flytta, vrid och luta med två fingrar." : "Dra för att flytta. Högerklicka och dra, eller håll Ctrl och dra, för att vrida och luta.";
    return `<section class="card pv-sec pv-routecard" aria-labelledby="pv-rh"><h3 id="pv-rh">Rutt</h3>
      <p class="sub">Färgad efter pulszon. Grön prick är start, mörk prick är mål.<span class="pv-rhow" hidden> ${how}</span></p>
      <div id="pv-route"><div id="pv-rsvg"></div></div><p class="small muted pv-rnote" hidden></p></section>`;
  }
  function routePts() {
    const la = st.d.lat, lo = st.d.lon, pts = [];
    for (let i = 0; i < la.length; i++) if (la[i] != null && lo[i] != null) pts.push(i);
    return pts;
  }
  function selCoords(pts) {
    if (!st.sel) return null;
    const a = bs(st.t, st.sel[0]), b = bs(st.t, st.sel[1]);
    return pts.filter(i => i >= a && i <= b).map(i => [st.d.lon[i], st.d.lat[i]]);
  }
  function drawRoute() {
    const box = $("#pv-route"); if (!box || !st.gps) return;
    const pts = st.rpts || (st.rpts = routePts());
    if (st.map) { st.map.sel(selCoords(pts)); return; }
    drawRouteSvg(pts);
    if (st.mapTry || !box.clientWidth || typeof RM === "undefined") return;    // dold på mobilen tills rutten visas
    st.mapTry = true;
    const me = st, card = box.closest(".card"), note = card.querySelector(".pv-rnote");
    card.classList.add("pv-maploading");
    RM.mount(box, routeData(pts)).then(m => {
      if (st !== me || !box.isConnected) { m.remove(); return; }
      st.map = m; card.classList.remove("pv-maploading"); card.classList.add("pv-hasmap");
      card.querySelector(".pv-rhow").hidden = false;
      m.sel(selCoords(pts)); if (st.hover != null) routeDot(bs(st.t, st.hover));
    }).catch(e => {
      if (st !== me) return;
      card.classList.remove("pv-maploading");
      note.textContent = "3D-kartan kunde inte visas (" + e.message.toLowerCase() + "). Rutten visas platt i stället."; note.hidden = false;
    });
  }
  function routeData(pts) {
    const la = st.d.lat, lo = st.d.lon, segs = [];
    let cur = null, w = Infinity, e = -Infinity, s = Infinity, n = -Infinity;
    pts.forEach(i => {
      const c = [lo[i], la[i]], z = zoneOf(st.d.hr ? st.d.hr[i] : null);
      w = Math.min(w, c[0]); e = Math.max(e, c[0]); s = Math.min(s, c[1]); n = Math.max(n, c[1]);
      if (!cur || z !== cur.z) { const prev = cur && cur.coords[cur.coords.length - 1]; cur = { z, color: zoneColor(z), coords: prev ? [prev] : [] }; segs.push(cur); }
      cur.coords.push(c);
    });
    const ends = i => [lo[i], la[i]];
    return { segs: segs.filter(x => x.coords.length > 1), start: ends(pts[0]), end: ends(pts[pts.length - 1]), bounds: [[w, s], [e, n]] };
  }
  function drawRouteSvg(pts) {
    const box = $("#pv-rsvg"); if (!box) return;
    const la = st.d.lat, lo = st.d.lon;
    const c = Math.cos(la[pts[0]] * Math.PI / 180);
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    pts.forEach(i => { const x = lo[i] * c, y = la[i]; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); });
    const W = Math.max(260, box.clientWidth), sc = Math.min((W - 24) / (x1 - x0 || 1e-9), 300 / (y1 - y0 || 1e-9)), H = Math.max(120, (y1 - y0) * sc + 24);
    const ox = (W - (x1 - x0) * sc) / 2;
    st.proj = i => [ox + (lo[i] * c - x0) * sc, 12 + (y1 - la[i]) * sc];
    let g = "", cur = null, seg = [];
    const flush = () => { if (seg.length > 1) g += `<polyline points="${seg.join(" ")}" fill="none" stroke="${zoneColor(cur)}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>`; };
    const stepi = Math.max(1, Math.floor(pts.length / 1500));
    for (let n = 0; n < pts.length; n += stepi) {
      const i = pts[n], z = zoneOf(st.d.hr ? st.d.hr[i] : null), p = st.proj(i).map(v => v.toFixed(1)).join(",");
      if (z !== cur) { if (seg.length) { const lastP = seg[seg.length - 1]; flush(); seg = [lastP]; } cur = z; }
      seg.push(p);
    }
    flush();
    if (st.sel) {
      const a = bs(st.t, st.sel[0]), b = bs(st.t, st.sel[1]), sp = pts.filter(i => i >= a && i <= b).map(i => st.proj(i).map(v => v.toFixed(1)).join(","));
      if (sp.length > 1) g += `<polyline points="${sp.join(" ")}" fill="none" stroke="#E6EFEA" stroke-width="6" stroke-opacity=".9" stroke-linecap="round" stroke-linejoin="round"/>`;
    }
    const s0 = st.proj(pts[0]), s1 = st.proj(pts[pts.length - 1]);
    g += `<circle cx="${s0[0]}" cy="${s0[1]}" r="6" fill="#5BEFA8" stroke="#0F1714" stroke-width="2"/><circle cx="${s1[0]}" cy="${s1[1]}" r="6" fill="#0F1714" stroke="#E6EFEA" stroke-width="2.5"/>`;
    g += `<circle id="pv-rdot" r="7" fill="#E6EFEA" stroke="#0F1714" stroke-width="2.5" visibility="hidden"/>`;
    box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" role="img" aria-label="Rutten färgad efter pulszon">${g}</svg>`;
  }
  function routeDot(i) {
    if (!st.gps) return;
    const ok = i != null && st.d.lat[i] != null && st.d.lon[i] != null;
    if (st.map) { st.map.dot(ok ? [st.d.lon[i], st.d.lat[i]] : null); return; }
    const d = $("#pv-rdot"); if (!d || !st.proj) return;
    if (!ok) { d.setAttribute("visibility", "hidden"); return; }
    const p = st.proj(i); d.setAttribute("cx", p[0]); d.setAttribute("cy", p[1]); d.setAttribute("visibility", "visible");
  }

  // Fler värden per intervall på mobilen: samma fält som tabellens övriga kolumner, som etikett och värde.
  function extra(x) {
    const f = [["Puls start → slut", x.hr_start != null ? x.hr_start + " → " + x.hr_end : null], ["Tid till maxpuls", x.hr_peak_s != null ? mmss(x.hr_peak_s) : null],
      ["Tempovariation", x.v_cv != null ? n1(x.v_cv) + " %" : null], ["1:a / 2:a halvan", x.v_first && x.v_second ? speedTxt(x.v_first).replace("/km", "") + " / " + speedTxt(x.v_second) : null],
      ["Kadens", x.cad || null], ["Effekt", x.pw ? x.pw + " W" : null]].filter(([, v]) => v != null);
    return f.length ? `<dl class="pv-ix">${f.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl>` : "";
  }

  // ---------- kort under graferna ----------
  function intervalsCard() {
    const w = st.d.work || []; if (!w.length) return "";
    const vmax = Math.max(...w.map(x => x.v || 0)), vmin = Math.min(...w.map(x => x.v || 99)), hmax = Math.max(...w.map(x => x.hr_max || 0));
    const bar = (frac, color, txt) => `<span class="pv-bar"><span class="pv-bt"><i style="width:${Math.max(4, Math.min(100, frac * 100))}%;background:${color}"></i></span><b>${txt}</b></span>`;
    const rows = w.map((x, n) => `<tr data-s="${x.s}" data-e="${x.e}" tabindex="0"><td><b>${n + 1}</b></td><td class="n">${mmss(x.dur)}</td><td class="n">${x.dist ? km(x.dist) : "–"}</td>
      <td>${bar(vmax > vmin ? 0.35 + 0.65 * ((x.v || vmin) - vmin) / (vmax - vmin) : 1, SPEED, speedTxt(x.v))}</td>
      <td>${x.hr ? bar(x.hr_max / hmax, HR, x.hr + " / " + x.hr_max) : "–"}</td>
      <td class="n">${x.hr_start != null ? x.hr_start + " → " + x.hr_end : "–"}</td><td class="n">${x.hr_peak_s != null ? mmss(x.hr_peak_s) : "–"}</td>
      <td class="n">${drop(x.hr_drop60)}</td><td class="n">${x.v_cv != null ? n1(x.v_cv) + " %" : "–"}</td>
      <td class="n">${x.v_first && x.v_second ? speedTxt(x.v_first).replace("/km", "") + " / " + speedTxt(x.v_second).replace("/km", "") : "–"}</td>
      ${st.d.cad ? `<td class="n">${x.cad || "–"}</td>` : ""}${st.d.pw ? `<td class="n">${x.pw ? x.pw + " W" : "–"}</td>` : ""}</tr>`).join("");
    const avg = k => { const v = w.map(x => x[k]).filter(x => x != null); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
    const fade = w.length >= 3 && w[0].v && w[w.length - 1].v ? (w[w.length - 1].v / w[0].v - 1) * 100 : null;
    const notes = [];
    if (fade != null) notes.push(Math.abs(fade) < 2 ? "Jämn fart genom alla intervaller (" + (fade >= 0 ? "+" : "") + n1(fade) + " % från första till sista)." : fade > 0 ? "Du ökade farten mot slutet, " + n1(fade) + " % snabbare i sista än i första intervallen." : "Farten sjönk " + n1(-fade) + " % från första till sista intervallen.");
    const d1 = w[0].hr_drop60, dn = w[w.length - 1].hr_drop60;
    if (d1 != null && dn != null && d1 > 0 && dn > 0 && w.length >= 3) notes.push("Pulsfallet 60 s efter intervallen gick från " + d1 + " till " + dn + " slag." + (dn < d1 * 0.7 ? " Mindre fall mot slutet tyder på trötthet." : ""));
    if (w.some(x => x.hr_drop60 != null && x.hr_drop60 < 0)) notes.push("Ett plustecken i Pulsfall betyder att pulsen fortsatte stiga efter intervallen, oftast för att vilan var kort eller farten hölls uppe.");
    return `<div class="card"><h3>Intervaller</h3><p class="sub">${w.length === 1 ? "1 arbetsdel" : w.length + " arbetsdelar"}, ${esc(st.d.work_source || "")}. Klicka på en rad för att markera den i graferna.</p>
      <div class="kpis pv-ikpis"><div class="kpi"><b>${speedTxt(avg("v"))}</b><span>snittfart i arbetsdelarna</span></div><div class="kpi"><b>${avg("hr") ? Math.round(avg("hr")) : "–"}</b><span>snittpuls i arbetsdelarna</span></div>
      <div class="kpi"><b>${drop(avg("hr_drop60") != null ? Math.round(avg("hr_drop60")) : null)}</b><span>pulsfall 60 s efter, snitt</span></div><div class="kpi"><b>${mmss(w.reduce((a, x) => a + x.dur, 0))}</b><span>total tid i arbete</span></div></div>
      ${notes.length ? `<ul class="why">${notes.map(n => "<li>" + esc(n) + "</li>").join("")}</ul>` : ""}
      <ol class="pv-icards">${w.map((x, n) => `<li data-s="${x.s}" data-e="${x.e}" tabindex="0" role="button" aria-label="Markera intervall ${n + 1} i graferna"><b>${n + 1}</b><span class="pv-ic1">${mmss(x.dur)}${x.dist ? " · " + km(x.dist) : ""}</span><span class="pv-ic2"><span><em>Fart</em> ${speedTxt(x.v)}</span>${x.hr ? `<span><em>Puls</em> ${x.hr} / ${x.hr_max}</span>` : ""}${x.hr_drop60 != null ? `<span><em>Pulsfall</em> ${drop(x.hr_drop60)}</span>` : ""}</span>${extra(x)}</li>`).join("")}</ol>
      <button class="ghost pv-wide" type="button" aria-expanded="false">Visa fler värden</button>
      <div class="pv-tw"><table class="pv-t"><tr><th>#</th><th class="n">Tid</th><th class="n">Sträcka</th><th>Fart</th><th>Puls snitt / max</th><th class="n">Start → slut</th><th class="n">Till max</th><th class="n">Pulsfall 60 s</th><th class="n">Tempovariation</th><th class="n">1:a / 2:a halvan</th>${st.d.cad ? '<th class="n">Kadens</th>' : ""}${st.d.pw ? '<th class="n">Effekt</th>' : ""}</tr>${rows}</table></div></div>`;
  }

  function recoveryCard() {
    const all = st.d.work || [], w = all.filter(x => x.hr_end != null); if (w.length < 2 || !st.d.hr) return "";
    if (all.some((x, k) => k < all.length - 1 && all[k + 1].s - x.e < 60)) return "";   // ingen riktig vila mellan delarna
    return `<div class="card c6"><h3>Pulsåterhämtning</h3><p class="sub">Pulsen från 10 s före till 90 s efter varje intervall, ovanpå varandra. Brantare fall betyder snabbare återhämtning. Ljusare linje är senare intervall.</p><div id="pv-rec"></div></div>`;
  }
  function drawRecovery() {
    const el = $("#pv-rec"); if (!el) return;
    const w = (st.d.work || []).filter(x => x.hr_end != null).slice(0, 10), offs = [];
    for (let o = -10; o <= 90; o += 5) offs.push(o);
    const ramp = k => { const a = [44, 98, 153], b = [185, 220, 248], f = w.length > 1 ? k / (w.length - 1) : 1; return "rgb(" + a.map((v, i) => Math.round(v + (b[i] - v) * f)).join(",") + ")"; };
    C.line(el, { x: offs.map(o => (o > 0 ? "+" : "") + o + " s"), height: 220, fmt: v => Math.round(v) + " slag/min",
      series: w.map((x, k) => ({ name: "Intervall " + (st.d.work.indexOf(x) + 1), color: ramp(k), values: offs.map(o => { const i = bs(st.t, x.e + o); return Math.abs(st.t[i] - (x.e + o)) <= 3 ? st.d.hr[i] : null; }) })) });
  }

  function zonesCard() { return st.d.hr && st.zones.length && st.sport !== "strength" ? `<div class="card c6"><h3>Tid i pulszoner</h3><p class="sub">Räknat sekund för sekund med appens zoner från din tröskelpuls</p><div id="pv-zones"></div></div>` : ""; }
  function drawZones() {
    const el = $("#pv-zones"); if (!el) return;
    const secs = st.zones.map(() => 0), t = st.t, h = st.d.hr;
    for (let i = 1; i < t.length; i++) {
      if (h[i] == null) continue;
      let k = 0; for (let z = st.zones.length - 1; z >= 0; z--) if (st.zones[z].lo == null || h[i] >= st.zones[z].lo) { k = z; break; }
      secs[k] += Math.min(10, t[i] - t[i - 1]);
    }
    const tot = secs.reduce((a, b) => a + b, 0) || 1;
    C.hbar(el, st.zones.map((z, k) => ({ name: "Zon " + z.z + " " + z.name.toLowerCase(), value: secs[k] / 60, color: C.ZONE[k] })), v => mmss(v * 60) + " (" + Math.round(v * 60 / tot * 100) + " %)");
  }

  function driftCard() {
    const p = st.d.decoupling_pct, hv = st.d.halves; if (p == null || !hv) return "";
    const verdict = Math.abs(p) < 5 ? "Under 5 %: pulsen höll sig stabil mot farten, ett tecken på god aerob grund för den här farten." : p < 10 ? "5–10 %: viss drift. Vanligt på längre pass eller i värme." : "Över 10 %: tydlig drift. Farten var hög för distansen, eller så spelade värme, vätska eller trötthet in.";
    return `<div class="card c6"><h3>Pulsdrift</h3><p class="sub">Fart per pulsslag i andra halvan jämfört med första. Uppvärmningen räknas inte med.</p>
      <div class="kpis"><div class="kpi"><b>${p >= 0 ? "+" : ""}${n1(p)} %</b><span>pulsdrift</span></div><div class="kpi"><b>${speedTxt(hv[0].v)}</b><span>första halvan, puls ${hv[0].hr}</span></div><div class="kpi"><b>${speedTxt(hv[1].v)}</b><span>andra halvan, puls ${hv[1].hr}</span></div></div>
      <ul class="why"><li>${esc(verdict)} Riktvärdena är tumregler, inte gränser.</li></ul></div>`;
  }

  function lapsCard() {
    const L = st.d.laps || []; if (L.length < 2) return "";
    return `<div class="card pv-more"><details><summary><h3>Varv <span class="muted">(${L.length}) från klockan</span></h3></summary><div class="pv-tw" style="margin-top:12px"><table class="pv-t"><tr><th>#</th><th>Typ</th><th class="n">Tid</th><th class="n">Sträcka</th><th class="n">Fart</th><th class="n">Puls</th><th class="n">Max</th>${L.some(l => l.cad) ? '<th class="n">Kadens</th>' : ""}${L.some(l => l.pw) ? '<th class="n">Effekt</th>' : ""}</tr>
      ${L.map(l => `<tr data-s="${l.s}" data-e="${l.e}" tabindex="0"><td>${l.n}</td><td>${esc(l.kind || "–")}</td><td class="n">${mmss(l.dur)}</td><td class="n">${l.dist ? km(l.dist) : "–"}</td><td class="n">${speedTxt(l.v)}</td><td class="n">${l.hr || "–"}</td><td class="n">${l.hr_max || "–"}</td>${L.some(q => q.cad) ? `<td class="n">${l.cad || "–"}</td>` : ""}${L.some(q => q.pw) ? `<td class="n">${l.pw || "–"}</td>` : ""}</tr>`).join("")}</table></div></details></div>`;
  }

  // Så gick passet: plan mot utfall, testresultat och coachens noteringar i en lista med varför.
  function verdictCard(a) {
    const li = [], pace = s => mmss(s) + "/km";
    if (a.plan) {
      const pm = a.plan.duration_min, dm = a.duration_s / 60, dd = Math.round(dm - pm);
      if (pm) li.push(Math.abs(dd) <= Math.max(3, pm * 0.1)
        ? ["good", `Tiden följde planen: ${fmtDur(dm)} av planerade ${fmtDur(pm)}.`]
        : ["", `${fmtDur(Math.abs(dd))} ${dd < 0 ? "kortare" : "längre"} än planerat: ${fmtDur(dm)} av ${fmtDur(pm)}.`]);
      const pk = a.plan.distance_km, dk = a.distance_m ? a.distance_m / 1000 : null;
      if (pk && dk) {
        const dx = dk - pk;
        li.push(Math.abs(dx) <= Math.max(0.3, pk * 0.1)
          ? ["good", `Sträckan följde planen: ${n1(dk)} av planerade ${n1(pk)} km.`]
          : ["", `${n1(Math.abs(dx))} km ${dx < 0 ? "kortare" : "längre"} än planerat: ${n1(dk)} av ${n1(pk)} km.`]);
      }
    }
    const t = a.test;
    if (t) {
      li.push(["good", `Testet gav tröskelfart ${pace(t.t_pace)} och tröskelpuls ${t.lthr}. Zoner och farter i planen räknas nu från testet.`]);
    }
    a.notes.forEach(n => li.push([/längre än ditt längsta|över zon 3/.test(n) ? "warn" : "", n]));
    if (!li.length) return "";
    return `<section class="card pv-verdict" aria-labelledby="pv-vh"><h2 id="pv-vh">Så gick passet</h2><ul class="why">${li.map(([c, x]) => `<li${c ? ` class="${c}"` : ""}>${esc(x)}</li>`).join("")}</ul></section>`;
  }

  // Planerat mot gjort: passets block med namn och minuter, och det genomförda passet på samma skala.
  function planBar(a, blocks) {
    const planMin = blocks.reduce((x, b) => x + b.m, 0), doneMin = a.duration_s / 60, scale = Math.max(planMin, doneMin);
    const short = l => l.split(/[:(]/)[0].trim();
    const seg = blocks.map(b => `<li style="flex:${b.m}"><i style="background:${C.ZONE[b.z - 1]}"></i><span>${esc(short(b.l))}</span><b>${n1(b.m).replace(",0", "")} min</b></li>`).join("");
    const work = (st.d.work || []).map(w => `<i class="pv-dw" style="left:${w.s / 60 / scale * 100}%;width:${w.dur / 60 / scale * 100}%"></i>`).join("");
    return `<div class="pv-plan" role="group" aria-label="Planerat mot gjort">
      <div class="pv-prow"><span class="pv-pk">Planerat</span><ol class="pv-pseg" style="width:${planMin / scale * 100}%">${seg}</ol></div>
      <p class="pv-ptxt">${blocks.map(b => esc(short(b.l)) + " " + n1(b.m).replace(",0", "")).join(" · ")} min</p>
      <div class="pv-prow"><span class="pv-pk">Gjort</span><div class="pv-done" style="width:${doneMin / scale * 100}%">${work}<span>${fmtDur(doneMin)}</span></div></div></div>`;
  }

  // Styrka: övningarna först, med det du loggade och det klockan räknade.
  function exercisesCard(a) {
    const ex = a.plan && a.plan.exercises, m = k => (a.metrics.find(x => x.k === k) || {}).v;
    const sets = m("Set"), reps = m("Repetitioner");
    if (!ex && !sets) return "";
    const rows = ex ? `<ol class="pv-ex">${ex.map(e => `<li><span>${esc(e.name)}</span><span class="muted">${e.sets} × ${esc(e.reps)}</span><b>${e.logged && e.logged.weight != null ? n1(e.logged.weight).replace(",0", "") + " kg" + (e.logged.reps ? " × " + esc(e.logged.reps) : "") : '<span class="muted">ej loggad</span>'}</b></li>`).join("")}</ol>` : "";
    const logged = ex ? ex.filter(e => e.logged).length : 0;
    return `<section class="card pv-test" aria-labelledby="pv-exh"><h2 id="pv-exh">Övningar</h2>
      <p class="sub">${ex ? `Planerat: ${ex.length} övningar. ${logged ? `Du loggade vikter på ${logged}.` : "Inga vikter loggade på det här passet. Logga dem på passet under Idag eller Vecka, så syns de här och styr nästa pass."}` : "Passet var inte planerat i appen, så bara klockans räkning finns."}${sets ? ` Klockan räknade ${sets} set${reps ? " och " + reps + " repetitioner" : ""}.` : ""}</p>${rows}</section>`;
  }

  // Testresultat: ersätter intervallkortet på ett tröskeltest.
  function testCard(a) {
    const t = a.test; if (!t) return "";
    const pace = s => s ? mmss(s) + "/km" : "–", li = [];
    if (t.pace_first10 && t.pace_last10) {
      const f = t.pace_first10, l = t.pace_last10, dpc = (f - l) / f * 100;
      li.push(["", `Första 10 min ${pace(f)}, sista 10 min ${pace(l)}. ` + (Math.abs(dpc) < 2 ? "Jämnt fördelat, som testet ska köras." : dpc > 0 ? "Du ökade mot slutet. Det betyder ofta att början var lite försiktig och att tröskeln kan ligga något högre." : "Farten sjönk mot slutet. Det betyder ofta att början var för hård och att tröskeln kan ligga något lägre.")]);
    }
    if (t.hr_first10 && t.hr_last5) li.push(["", `Pulsen steg från ${Math.round(t.hr_first10)} de första 10 minuterna till ${Math.round(t.hr_last5)} de sista 5.`]);
    const p = t.prev;
    if (p) {
      const dv = p.t_pace - t.t_pace;
      li.push([dv > 0 ? "good" : "", `Mot förra testet (${longDate(p.date)}): tröskelfart ${pace(p.t_pace)} → ${pace(t.t_pace)} (${dv >= 0 ? dv.toFixed(0) + " s snabbare" : (-dv).toFixed(0) + " s långsammare"} per km), tröskelpuls ${p.lthr} → ${t.lthr}.`]);
    } else li.push(["", "Första testet i appen. Nästa test jämförs med det här."]);
    return `<section class="card pv-test" aria-labelledby="pv-th"><h2 id="pv-th">Testresultat</h2>
      <p class="sub">Testet är passets snabbaste sammanhängande ${t.dur_s >= 1790 ? "30 minuter" : mmss(t.dur_s)}${t.approx ? " (skattat från hela passet)" : ""}. Tröskelpulsen är snittpulsen de sista 20 minuterna. Tröskelfarten är räknad om till farten du orkar i 60 minuter, därför är den något långsammare än testfarten.</p>
      <div class="kpis"><div class="kpi"><b>${pace(t.pace_s)}</b><span>testfart, ${mmss(t.dur_s)} på ${km(t.dist_m)}</span></div>
      <div class="kpi"><b>${t.lthr}</b><span>tröskelpuls</span></div><div class="kpi"><b>${pace(t.t_pace)}</b><span>tröskelfart, för 60 min</span></div></div>
      <ul class="why">${li.map(([c, x]) => `<li${c ? ` class="${c}"` : ""}>${esc(x)}</li>`).join("")}</ul></section>`;
  }

  // ---------- sidan ----------
  async function view(id) {
    main.innerHTML = `<p class="muted">Läser in passet…</p>`;
    const [a, d] = await Promise.all([api("/api/activity/" + id), api("/api/streams/" + id).catch(() => ({ available: false, status: "offline" }))]);
    const src = a.source ? a.source.charAt(0).toUpperCase() + a.source.slice(1) : "";
    const meta = [longDate(a.date) + (a.hour != null ? ", kl " + a.hour : ""), a.plan && a.name !== a.plan.title ? esc(a.name) : "", esc(src)].filter(Boolean).join(" · ");
    const sameLabel = a.label && a.structure && a.label.toLowerCase() === a.structure.toLowerCase();
    let head = `<a href="#pass" class="pv-back" id="pv-back">← Tillbaka</a>
      <div class="pagehead"><div><h1>${esc(a.plan ? a.plan.title : a.name)}</h1><p class="pv-meta">${meta}</p>
      <div class="chips pv-hchips"><span class="chip"><span>Tid</span><b>${fmtDur(a.duration_s / 60)}</b></span>${a.distance_m ? `<span class="chip"><span>Sträcka</span><b>${fmtKm(a.distance_m)}</b></span>` : ""}
      ${a.structure ? `<span class="chip"><span>Typ</span><b>${esc(a.structure)}</b></span>` : ""}${a.label && !sameLabel ? `<span class="chip"><span>Klockans bedömning</span><b>${esc(a.label)}</b></span>` : ""}${a.load ? `<span class="chip"><span>Belastning</span><b>${Math.round(a.load)}</b></span>` : ""}</div></div></div>`;
    let extra = "";
    const verdict = verdictCard(a) + (a.sport === "strength" ? exercisesCard(a) : "");
    let skind = "";
    if (a.sport === "strength") {
      const si = a.strength || {}, det = si.detected, sel = new Set(si.groups || []);
      const opts = [["legs", "Ben", "knäböj, marklyft, utfall"], ["push", "Push", "bröst, axlar, triceps"], ["pull", "Pull", "rygg, biceps"], ["core", "Bål", "mage, planka"]];
      const src = si.source === "du" ? "Angivet av dig." : si.source === "klockan" ? "Förvalt från klockans övningsigenkänning. Ändra om det blev fel." : si.source === "planen" ? "Förvalt från det planerade passet." : "Klockan kunde inte avgöra det. Välj vad du körde.";
      skind = `<div class="card pv-skind"><h3>Vad körde du?</h3><p class="sub">Välj alla som stämmer. Appen lägger inte samma muskler två dagar i rad, och benen helst med tre dygns mellanrum.</p>
        <div class="row" style="gap:6px">${opts.map(([k, n, h]) => `<button class="pill-btn ${sel.has(k) ? "on" : ""}" data-sk="${k}" aria-pressed="${sel.has(k)}" title="${h}">${n}<span>${h}</span></button>`).join("")}</div>
        <p class="small muted pv-sksrc" id="pv-sksrc">${src}${det && (det.legs || det.upper || det.core) ? ` Klockan kände igen ${det.legs} set ben, ${det.push ?? "?"} push, ${det.pull ?? "?"} pull och ${det.core} bål.` : ""}</p></div>`;
    }
    const metrics = !a.metrics.length ? "" : `<div class="card pv-more"><details><summary><h3>Fler mätvärden från klockan <span class="muted">(${a.metrics.length})</span></h3></summary><div class="kpis pv-mkpis">${a.metrics.map(m => `<div class="kpi"><b>${esc(m.v)}</b><span>${esc(m.k)}</span></div>`).join("")}</div></details></div>`;
    if (!d.available || !d.t || d.t.length < 10) {
      const why = d.status === "none" ? "Källan har ingen fil med sekunddata för det här passet." : d.status === "offline" ? "Graferna kräver att datorn går att nå." : d.status === "error" ? "Det gick inte att hämta passets fil: " + (d.error || "okänt fel") + ". Appen försöker igen vid nästa synk." : "Passets fil hämtas vid nästa synk. Tryck på Synka pass, så finns graferna här om en liten stund.";
      main.innerHTML = head + verdict + skind + `<div class="card"><h3>Ingen sekunddata</h3><p>${esc(why)}</p></div><div class="cols">${extra}</div>${metrics}`;
      wireBack(); wireStrength(id); redraw = null; st = null; return;
    }
    if (a.test && a.test.start_s != null) d.work = [{ s: a.test.start_s, e: a.test.end_s, dur: a.test.end_s - a.test.start_s }];   // testets fönster blir passets arbetsdel
    prepare(d, a);
    const smOpts = [[1, "Rå"], [5, "5 s"], [10, "10 s"], [30, "30 s"]];
    const planBlocks = a.plan && a.plan.blocks && a.plan.blocks.length > 1 ? a.plan.blocks : null;
    const drift = a.test ? "" : driftCard().replace('class="card c6"', 'class="card"');   // på ett test säger testkortet hur farten höll
    const secK = ["cad", "pw", "alt"].filter(k => st.panels.some(p => p.k === k)), secN = { cad: "kadens", pw: "effekt", alt: "höjd" };
    const secLabel = secK.map(k => secN[k]).concat(st.gps ? ["rutt"] : []);
    const pair = [recoveryCard(), zonesCard()].filter(Boolean);       // ett ensamt kort får hela bredden
    const secTxt = secLabel.length ? secLabel.slice(0, -1).join(", ") + (secLabel.length > 1 ? " och " : "") + secLabel[secLabel.length - 1] : "";
    main.classList.remove("pv-all");
    main.innerHTML = head + verdict + skind + `${extra ? `<div class="cols">${extra}</div>` : ""}
      ${a.sport === "strength" ? "" : a.test ? testCard(a) : intervalsCard()}${drift}
      <div class="card pv-card">${planBlocks ? planBar(a, planBlocks) : ""}<div class="pv-tools">
        ${st.hasDist ? `<div class="seg" role="group" aria-label="X-axel"><button data-mode="time" class="on">Tid</button><button data-mode="dist">Distans</button></div>` : ""}
        ${st.sport === "strength" ? "" : `<div class="seg" role="group" aria-label="Utjämning">${smOpts.map(([v, n]) => `<button data-sm="${v}" class="${v === st.sm ? "on" : ""}">${n}</button>`).join("")}</div>`}
</div>
        <div id="pv-sum" class="pv-sum"></div>
        <div id="pv-wrap" class="pv-wrap"><div id="pv-tip" class="pv-tip" hidden></div><div id="pv-stack"></div></div>
        <p class="small muted" style="margin:10px 0 0">${a.test && a.test.start_s != null ? "Ljust band är testets " + mmss(a.test.dur_s) + ". " : (st.d.work || []).length ? "Ljusa band är arbetsdelar. " : ""}${matchMedia("(pointer: coarse)").matches ? "Dra med fingret för att markera en del av passet." : "Dubbelklicka eller tryck Esc för att visa hela passet igen."}</p>
        ${secTxt ? `<button class="ghost pv-secbtn" type="button" aria-expanded="false">Visa ${secTxt}</button>` : ""}</div>
      ${pair.length > 1 ? `<div class="cols">${pair.join("")}</div>` : pair.join("").replace('class="card c6"', 'class="card"')}
      ${st.gps ? routeCard() : ""}
      ${lapsCard()}${metrics}`;
    wireBack(); wireStrength(id);
    main.querySelectorAll("[data-mode]").forEach(b => b.onclick = () => { st.mode = b.dataset.mode; main.querySelectorAll("[data-mode]").forEach(x => x.classList.toggle("on", x === b)); render(); });
    main.querySelectorAll("[data-sm]").forEach(b => b.onclick = () => { st.sm = +b.dataset.sm; main.querySelectorAll("[data-sm]").forEach(x => x.classList.toggle("on", x === b)); series(); render(); });
    main.querySelectorAll("tr[data-s], li[data-s]").forEach(r => {
      const pick = () => { st.sel = [+r.dataset.s, +r.dataset.e]; if (st.sel[0] < st.view[0] || st.sel[1] > st.view[1]) st.view = [0, st.t[st.t.length - 1]]; render(); $("#pv-wrap").scrollIntoView({ behavior: "smooth", block: "center" }); };
      r.onclick = pick; r.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } };
    });
    main.querySelectorAll(".pv-secbtn").forEach(b => b.onclick = () => { const on = main.classList.toggle("pv-all"); b.setAttribute("aria-expanded", on); b.textContent = (on ? "Dölj " : "Visa ") + secTxt; if (on) { render(); drawRoute(); } });
    main.querySelectorAll(".pv-wide").forEach(b => b.onclick = () => { const on = b.closest(".card").classList.toggle("pv-wideon"); b.setAttribute("aria-expanded", on); b.textContent = on ? "Visa färre värden" : "Visa fler värden"; });
    bindStack();
    if (!window.__pvEsc) { window.__pvEsc = true; document.addEventListener("keydown", e => {
      if (e.key !== "Escape" || !st || !$("#pv-stack") || document.querySelector(".drawer.on")) return;
      if (st.sel) { st.sel = null; drawSel(); readout(); drawRoute(); } else if (isZoomed()) resetView();
    }); }
    redraw = () => { render(); drawRecovery(); drawZones(); };
    redraw();
  }
  function wireStrength(id) {
    main.querySelectorAll("[data-sk]").forEach(b => b.onclick = async () => {
      b.classList.toggle("on");
      const groups = [...main.querySelectorAll("[data-sk].on")].map(x => x.dataset.sk);
      try {
        const r = await api("/api/strengthkind/" + id, "POST", { groups });
        const sel = new Set(r.groups);
        main.querySelectorAll("[data-sk]").forEach(x => { x.classList.toggle("on", sel.has(x.dataset.sk)); x.setAttribute("aria-pressed", sel.has(x.dataset.sk)); });
        $("#pv-sksrc").textContent = r.source === "du" ? "Angivet av dig. Veckan är uppdaterad." : "Inget valt. Klockans gissning gäller igen.";
        toast("Sparat. Veckan är uppdaterad.");
      } catch (e) { b.classList.toggle("on"); toast(e.message); }
    });
  }
  function wireBack() {
    const b = $("#pv-back"); if (b) b.onclick = e => { if (S.cameFrom) { e.preventDefault(); S.cameFrom = null; history.back(); } };
  }
  return { view };
})();
