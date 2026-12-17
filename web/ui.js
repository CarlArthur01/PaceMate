"use strict";
/* Vyerna Idag, Vecka, Analys och Pass samt sidopanelen för pass och övningar. Bygger på hjälpfunktionerna i app.js och diagrammen i charts.js. */
const SPORTC = { run: C.SPORT.run, ride: C.SPORT.ride, strength: C.SPORT.strength, other: C.SPORT.other };
const LVL = { Z1: C.LEVEL[0], Z2: C.LEVEL[1], Z3: C.LEVEL[2], styrka: C.SPORT.strength };
const STATUS = { planned: "planerat", done: "gjort", missed: "missat", skipped: "struket", moved: "flyttat" };
const k1 = v => String(v).replace(".", ",");
const cap = t => t ? t.charAt(0).toUpperCase() + t.slice(1) : t;
const longDate = d => { const x = new Date(d + "T12:00:00"); return WD[(x.getDay() + 6) % 7] + " " + x.getDate() + " " + ["januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september", "oktober", "november", "december"][x.getMonth()]; };
const sessColor = s => s.sport === "strength" ? C.SPORT.strength : s.sport === "ride" ? C.SPORT.ride : (LVL[s.intensity] || C.ZONE[1]);
const hms = s => { s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return h ? h + ":" + String(m).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0") : m + ":" + String(s % 60).padStart(2, "0"); };
const wx = w => w && w.tmax != null ? Math.round(w.tmin) + " till " + Math.round(w.tmax) + " °C" + (w.icy ? ", halkrisk" : "") : "";
const chips = (s, d) => `<div class="chips">${d && d.where ? `<span class="chip place"><span>Plats</span><b>${esc(d.where)}</b></span>` : ""}<span class="chip"><span>Tid</span><b>${fmtDur(s.duration_min)}</b></span>${s.distance_km ? `<span class="chip"><span>Sträcka</span><b>${k1(s.distance_km)} km</b></span>` : ""}${((d && d.targets) || []).map(t => `<span class="chip"><span>${esc(t.k)}</span><b>${esc(t.v)}</b></span>`).join("")}</div>`;
const insightCard = c => `<article class="insight"><span class="tag ${c.tone}">${{ good: "Bra", warn: "Att åtgärda", info: "Att veta" }[c.tone]}</span><header><h3>${esc(c.title)}</h3>${c.value ? `<span class="v">${esc(c.value)}</span>` : ""}</header><p>${esc(c.body)}</p></article>`;
let redraw = null;
window.addEventListener("resize", () => { clearTimeout(redraw && redraw.t); if (redraw) redraw.t = setTimeout(() => { if (typeof redraw === "function") redraw(); }, 180); });

// ---------- Idag ----------
// Träningsvärk: ett tryck planerar om direkt. Gäller i dag och i morgon, tryck igen för att ta bort.
function soreBlock(so) {
  const on = new Set(so.active.map(a => a.group));
  return `<div class="sore"><p class="small muted" style="margin:14px 0 8px">Träningsvärk? Tryck på det som är ömt så planeras veckan om.</p>
    <div class="row" style="gap:6px">${so.groups.map(g => `<button class="pill-btn ${on.has(g.group) ? "on" : ""}" data-sore="${g.group}" aria-pressed="${on.has(g.group)}" title="${esc(g.hint)}">${esc(g.label)}</button>`).join("")}</div>
    ${so.active.length ? `<p class="small muted" style="margin-top:8px">Ömt: ${so.active.map(a => esc(a.label.toLowerCase()) + " till " + fmtDate(a.until)).join(", ")}. Ingen styrka för det${on.has("legs") ? ", inga hårda pass eller långpass" : ""} tills dess.</p>` : ""}</div>`;
}
function bindSore(root) {
  root.querySelectorAll("[data-sore]").forEach(b => b.onclick = async () => {
    const on = b.classList.contains("on");
    try { await api("/api/soreness", "POST", { group: b.dataset.sore, on: !on }); toast(on ? "Borttaget. Veckan är uppdaterad." : "Noterat. Veckan är omplanerad."); route(); }
    catch (e) { toast(e.message); }
  });
}

async function viewToday() {
  const [d, so] = await Promise.all([api("/api/today"), api("/api/soreness").catch(() => null)]);
  const s = d.sessions.find(x => x.status === "planned") || d.sessions[0], w = d.week, r = d.readiness;
  let hero;
  const act = d.activities[d.activities.length - 1];
  if (act && (!s || s.status !== "planned")) {
    const n = d.next[0];
    hero = `<section class="hero"><div class="kicker">Dagens träning är gjord</div><h2>${esc(act.name)}</h2>
      <div class="chips"><span class="chip"><span>Tid</span><b>${fmtDur(act.duration_s / 60)}</b></span>${act.distance_m ? `<span class="chip"><span>Sträcka</span><b>${fmtKm(act.distance_m)}</b></span>` : ""}${act.avg_hr ? `<span class="chip"><span>Snittpuls</span><b>${Math.round(act.avg_hr)}</b></span>` : ""}${act.structure ? `<span class="chip"><span>Typ</span><b>${esc(act.structure)}</b></span>` : ""}</div>
      ${act.z1_s != null && act.sport !== "strength" ? C.split([act.z1_s / 60, act.z2_s / 60, act.z3_s / 60], C.LEVEL, ["Lugnt", "Tröskel", "Hårt"]) : ""}
      <p>${s && s.status === "done" ? "Planerat var " + esc(s.title.toLowerCase()) + ". " : ""}${n ? "Nästa pass: " + esc(n.title) + " på " + longDate(n.date) + "." : ""}</p>
      <div class="row acts"><button class="light" data-act="${act.id}">Visa passet</button>${n ? `<button class="onDark" data-open="${n.id}">Visa nästa pass</button>` : ""}</div></section>`;
  } else if (s) {
    const det = s.detail || {};
    hero = `<section class="hero"><div class="kicker">${s.status === "done" ? "Dagens pass, klart" : "Dagens pass"}</div><h2>${esc(s.title)}</h2>${chips(s, det)}
      ${C.profile(det.blocks, 70)}
      ${purpose(s) ? `<p>${esc(purpose(s))}</p>` : ""}
      <div class="row acts"><button class="light" data-open="${s.id}">Visa hela passet</button>${s.status === "planned" ? `<button class="onDark" data-done="${s.id}">Markera som gjort</button>` : ""}</div></section>`;
  } else {
    const n = d.next[0];
    hero = `<section class="hero"><div class="kicker">${d.activities.length ? "Dagens träning är gjord" : "Vilodag"}</div><h2>${d.activities.length ? esc(d.activities.map(a => a.name).join(" och ")) : "Vila i dag"}</h2>
      <p>${d.activities.length ? "Inget mer planerat i dag." : "Återhämtningen är en del av träningen. Det är nu kroppen bygger upp det du har gjort."}${n ? " Nästa pass: " + esc(n.title) + " på " + longDate(n.date) + "." : ""}</p>
      ${n ? `<div class="row acts"><button class="light" data-open="${n.id}">Visa nästa pass</button></div>` : ""}</section>`;
  }
  const g = d.goal;
  const goalCard = g ? `<div class="card c4"><h3>${esc(g.title)}</h3><p class="sub">${longDate(g.date)}</p>
      <div class="kpis"><div class="kpi"><b>${g.days}</b><span>dagar kvar</span></div>${g.pred ? `<div class="kpi"><b>${g.pred}</b><span>formen pekar mot</span></div>` : ""}${g.target ? `<div class="kpi"><b>${g.target}</b><span>måltid</span></div>` : ""}</div>
      ${w.summary ? `<p class="small muted" style="margin-top:12px">Fas: ${esc(w.summary.phase_name)}${w.summary.deload ? ", avlastningsvecka" : ""}.</p>` : ""}</div>`
    : `<div class="card c4"><h3>Inget mål ännu</h3><p class="sub">Med ett lopp eller mål räknar schemat baklänges från datumet.</p><a class="btn ghost" href="#mal">Lägg till mål</a></div>`;
  const pct = (a, b) => Math.max(0, Math.min(100, b ? 100 * a / b : 0));
  let h = `<div class="pagehead"><div><h1>${cap(longDate(d.date))}</h1><div class="sub">${esc(wx(d.weather))}${d.goal ? " · " + d.goal.days + " dagar till " + esc(d.goal.title) : ""}</div></div></div>`;
  if (!d.has_data) h += `<div class="card"><h3>Koppla din klocka så blir allt det här ditt eget</h3><p>Just nu bygger schemat på dina inställningar. Med dina pass synkade läser appen av hur du tränar och visar formkurva, zoner och insikter.</p><a class="btn" href="#installningar">Koppla Garmin eller Wahoo</a></div>`;
  h += `<div class="cols"><div class="c8">${hero}</div>
    <div class="card c4"><h3>Dagsläge</h3><div class="status l${r.level}" style="margin-top:8px"><i></i>${esc(r.label)}</div><ul class="why">${r.why.map(x => `<li class="${x.t}">${esc(x.s)}</li>`).join("")}</ul>${so ? soreBlock(so) : ""}</div>
    <div class="card c8"><h3>Veckan</h3><p class="sub">${w.done} av ${w.planned} planerade pass gjorda</p>
      <div class="cols" style="margin:0"><div class="c6"><div class="meter"><i style="width:${pct(w.hours_done, w.hours_plan)}%"></i></div><span class="small"><b>${k1(w.hours_done)} h</b> av ${k1(w.hours_plan || 0)} h träning</span></div>
      <div class="c6"><div class="meter"><i style="width:${pct(w.run_km_done, w.run_km_plan)}%"></i></div><span class="small"><b>${k1(w.run_km_done)} km</b> av ${k1(w.run_km_plan || 0)} km löpning</span></div></div>
      <div class="ministrip">${w.days.map(x => `<a href="#vecka" class="${x.date === d.date ? "today" : ""}"><b>${x.wd}</b>${x.sessions.map(q => `<i class="${q.status}" style="background:${sessColor(q)}" data-tip="${esc(q.title + ", " + STATUS[q.status])}"></i>`).join("") || (x.acts ? '<i class="done own" data-tip="Eget pass"></i>' : "")}</a>`).join("")}</div></div>
    ${goalCard}</div>`;
  h += `<h2>Viktigast just nu</h2><div class="insights">${d.cards.slice(0, 3).map(insightCard).join("")}</div><p style="margin-top:14px"><a class="btn ghost" href="#analys">Alla insikter och diagram</a></p>`;
  h += `<div class="cols" style="margin-top:26px"><div class="card c8"><h3>Träningstid per vecka</h3><p class="sub">Timmar de senaste åtta veckorna, per träningsform</p><div id="c_weeks"></div></div>
    <div class="card c4"><h3>HRV</h3><p class="sub">Nattvärde senaste två veckorna, millisekunder</p><div id="c_hrv"></div></div></div>`;
  main.innerHTML = h;
  bindSore(main);
  redraw = () => {
    C.bars($("#c_weeks"), { labels: d.weeks.map(x => fmtDate(x.start)), tips: d.weeks.map(x => "Vecka " + fmtDate(x.start)), height: 190, fmt: v => C.num(v) + " h",
      series: [["run", "Löpning"], ["ride", "Cykling"], ["strength", "Styrka"], ["other", "Övrigt"]].map(([k, n]) => ({ name: n, color: SPORTC[k], values: d.weeks.map(x => x.hours[k]) })).filter(z => z.values.some(v => v > 0)) });
    const hv = d.health.filter(x => x.hrv_ms);
    C.line($("#c_hrv"), { x: hv.map(x => fmtDate(x.date)), height: 190, series: [{ name: "HRV", color: C.SPORT.run, values: hv.map(x => x.hrv_ms), end: hv.length ? Math.round(hv[hv.length - 1].hrv_ms) + " ms" : "" }], fmt: v => Math.round(v) + " ms" });
  };
  redraw();
  bindOpen(main);
}
const purpose = s => { const m = /^Syfte: (.*)$/m.exec(s.description || ""); return m ? m[1].charAt(0).toUpperCase() + m[1].slice(1) : ""; };
function bindOpen(root) {
  root.querySelectorAll("[data-open]").forEach(b => b.onclick = () => openSession(+b.dataset.open));
  root.querySelectorAll("[data-act]").forEach(b => b.onclick = () => openActivity(+b.dataset.act));
  root.querySelectorAll("[data-done]").forEach(b => b.onclick = async () => { await api("/api/session/" + b.dataset.done, "POST", { status: "done" }); toast("Markerat som gjort"); route(); });
}

// ---------- Vecka ----------
async function viewWeek() {
  const w = await api("/api/week" + (S.weekStart ? "?start=" + S.weekStart : ""));
  S.weekStart = w.week_start;
  const s = w.summary, isCurrent = w.today >= w.week_start && w.today <= addDays(w.week_start, 6);
  const all = w.days.flatMap(d => d.sessions).filter(x => !["skipped", "moved"].includes(x.status)), mins = all.reduce((a, x) => a + x.duration_min, 0);
  let h = `<div class="pagehead"><div><h1>Vecka ${fmtDate(w.week_start)} till ${fmtDate(addDays(w.week_start, 6))}</h1>
    <div class="sub">${s ? esc(s.phase_name) + (s.deload ? ", avlastning" : "") + ". " + all.length + " pass, " + fmtDur(mins) + (s.run_km_target ? ", " + k1(s.run_km_target) + " km löpning" : "") + "." : "Ingen plan finns för den här veckan."}</div></div>
    <div class="row"><button class="ghost" id="prev">Föregående</button>${isCurrent ? "" : '<button class="ghost" id="now">Den här veckan</button>'}<button class="ghost" id="next">Nästa</button>${isCurrent ? '<button class="ghost" id="replan">Planera om</button>' : ""}</div></div>`;
  h += phaseCard(s, w.week_start);
  h += '<div class="week">' + w.days.map(d => {
    const cls = d.date === w.today ? "today" : d.date < w.today ? "past" : "", matched = new Set(d.sessions.map(x => x.activity_id).filter(Boolean));
    const sess = d.sessions.map(x => {
      let det = null; try { det = x.detail ? JSON.parse(x.detail) : null; } catch (e) { det = null; }
      return `<button class="sess ${esc(x.intensity || "")} sp-${x.sport} ${x.status === "planned" ? "" : x.status}" data-open="${x.id}"><span class="t">${esc(x.title)}</span>
        <span class="m">${fmtDur(x.duration_min)}${x.distance_km ? ", " + k1(x.distance_km) + " km" : ""}${x.status !== "planned" && x.status !== "done" ? ", " + STATUS[x.status] : ""}</span>${det && det.where && x.status === "planned" ? `<span class="where">${esc(det.where)}</span>` : ""}${det && det.blocks && det.blocks.length > 1 && x.status === "planned" ? C.profile(det.blocks, 22) : ""}</button>`;
    }).join("");
    const acts = d.activities.filter(a => !matched.has(a.id)).map(a => `<button class="act" data-act="${a.id}">Gjort: ${esc(a.name)}, ${fmtDur(a.duration_s / 60)}${a.distance_m ? ", " + fmtKm(a.distance_m) : ""}</button>`).join("");
    return `<section class="day ${cls}"><div class="side"><header><span class="wd">${d.weekday}</span><span class="small muted">${fmtDate(d.date)}</span></header><div class="wx">${esc(wx(d.weather))}</div></div>
      <div class="body">${sess || (acts ? "" : '<div class="rest">Vila</div>')}${acts}</div></section>`;
  }).join("") + "</div>";
  h += `<div class="legend"><span><i style="background:${C.LEVEL[0]}"></i>Lugnt</span><span><i style="background:${C.LEVEL[1]}"></i>Tröskel och loppfart</span><span><i style="background:${C.LEVEL[2]}"></i>Hårt</span><span><i style="background:${C.SPORT.ride}"></i>Cykel</span><span><i style="background:${C.SPORT.strength}"></i>Styrka</span><span><i class="okmark"></i>Gjort</span></div>`;
  if (s && s.reasons.length) h += `<h2 id="why">Så har veckan planerats</h2><div class="card"><ul class="why">${s.reasons.map(r => "<li>" + esc(r) + "</li>").join("")}</ul></div>`;
  main.innerHTML = h; redraw = null;
  if ($("#towhy")) $("#towhy").onclick = () => { const t = $("#why"); t.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); t.setAttribute("tabindex", "-1"); t.focus({ preventScroll: true }); };
  $("#prev").onclick = () => { S.weekStart = addDays(S.weekStart, -7); route(); };
  $("#next").onclick = () => { S.weekStart = addDays(S.weekStart, 7); route(); };
  if ($("#now")) $("#now").onclick = () => { S.weekStart = null; route(); };
  if ($("#replan")) $("#replan").onclick = async e => { e.target.disabled = true; await api("/api/week/replan", "POST", {}); toast("Veckan är planerad om"); route(); };
  bindOpen(main);
}

// ---------- Sidopanel ----------
// Panelen är en modal dialog: resten av sidan blir inert medan den är öppen, fokus stannar i panelen
// och går tillbaka till knappen som öppnade den när den stängs.
let drawerOpener = null;
const drawerBackdrop = () => [...document.body.children].filter(el => !["drawer", "scrim", "toast", "tip"].includes(el.id) && el.tagName !== "SCRIPT");
function closeDrawer() {
  const d = $("#drawer"); if (!d.classList.contains("on")) return;
  d.classList.remove("on"); $("#scrim").classList.remove("on"); d.inert = true;
  drawerBackdrop().forEach(el => el.inert = false);
  const back = drawerOpener && drawerOpener.isConnected ? drawerOpener : $("#main");
  drawerOpener = null; back.focus({ preventScroll: true });
}
function showDrawer(html) {
  const d = $("#drawer");
  if (!d.classList.contains("on")) drawerOpener = document.activeElement;
  d.innerHTML = html; d.inert = false; d.classList.add("on"); d.scrollTop = 0; $("#scrim").classList.add("on");
  drawerBackdrop().forEach(el => el.inert = true);
  const h = d.querySelector("h2"); if (h) { h.id = "drawer-title"; d.setAttribute("aria-labelledby", "drawer-title"); }
  const x = d.querySelector(".x");
  x.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  x.onclick = closeDrawer; x.focus();
}
$("#scrim").onclick = closeDrawer;
document.addEventListener("keydown", e => { if (e.key === "Escape" && $("#drawer").classList.contains("on")) { e.preventDefault(); closeDrawer(); } });

async function openSession(id) {
  let s; try { s = await api("/api/session/" + id); } catch (e) { toast(e.message); return; }
  const det = s.detail || {}, lines = String(s.description || "").split("\n");
  const steps = []; let cur = null;
  lines.forEach(l => { const m = /^([A-ZÅÄÖ][^:]{2,22}): ?(.*)$/.exec(l); if (m && !l.startsWith("–")) { cur = { k: m[1], v: m[2] }; steps.push(cur); } else if (cur) cur.v += "\n" + l; });
  const shown = steps.filter(x => !(det.exercises && (x.k === "Huvuddel" || x.k === "Uppvärmning")));
  let body = `<div class="card"><div class="row">${s.status !== "done" ? '<button data-a="done">Markera som gjort</button>' : '<button class="ghost" data-a="planned">Ångra gjort</button>'}
      ${s.status === "planned" ? '<button class="ghost" data-a="skipped">Stryk passet</button>' : ""}${s.status === "skipped" || s.status === "missed" ? '<button class="ghost" data-a="planned">Lägg tillbaka</button>' : ""}
      <label style="margin:0;display:flex;gap:8px;align-items:center;font-weight:500">Flytta till <input type="date" id="mv" value="${s.date}" style="width:auto"></label></div></div>`;
  body += `<div class="card">${shown.map(x => `<div class="step"><b>${esc(x.k)}</b><div>${esc(cap(x.v.trim()))}</div></div>`).join("")}</div>`;
  if (det.blocks && det.blocks.length > 1) {
    const merged = []; det.blocks.forEach(b => { const p = merged[merged.length - 1]; if (p && p.l === b.l && p.z === b.z && false) p.n++; else merged.push(Object.assign({ n: 1 }, b)); });
    body += `<div class="card"><h3>Passet block för block</h3><ul class="blocks">${merged.map(b => `<li><span class="dot" style="background:${C.ZONE[b.z - 1]}"></span><span>${esc(b.l)}</span><span>${k1(b.m)} min, zon ${b.z}</span></li>`).join("")}</ul></div>`;
  }
  if (det.exercises) {
    body += `<div class="card"><h3>Uppvärmning</h3><ol class="steps">${(det.warmup || []).map(x => "<li>" + esc(x) + "</li>").join("")}</ol></div><h3 style="margin:22px 0 10px">Övningar i ordning</h3>` +
      det.exercises.map((e, i) => `<details class="ex"${i === 0 ? " open" : ""}><summary><span class="n">${i + 1}</span><span class="nm">${esc(e.name)}</span><span class="rx">${e.sets} × ${esc(e.reps)}</span>
        <span class="meta">Vila ${esc(e.rest)}. ${esc(e.load.charAt(0).toUpperCase() + e.load.slice(1))}.${e.tempo ? " Tempo: " + esc(e.tempo) + "." : ""}</span></summary>
        <div class="more"><b>Så gör du</b><ol>${e.how.map(x => "<li>" + esc(x) + "</li>").join("")}</ol><p><b>Vanligt fel:</b> ${esc(e.mistake)}</p><p><b>Alternativ:</b> ${esc(e.alt)}</p><p class="muted small">Tränar: ${esc(e.muscles)}</p>
        ${e.log ? `<div class="log"><label style="margin:0" for="w_${e.id}">Vikt i dag</label><input id="w_${e.id}" type="number" step="0.5" min="0" inputmode="decimal" placeholder="kg" value="${e.logged && e.logged.weight != null ? e.logged.weight : ""}" data-ex="${e.id}" data-f="weight">
          <input type="text" placeholder="reps" aria-label="Repetitioner" value="${e.logged ? esc(e.logged.reps || "") : ""}" data-ex="${e.id}" data-f="reps">
          <span class="last">${e.last && e.last.weight != null ? "Förra gången: " + k1(e.last.weight) + " kg" + (e.last.reps ? " × " + esc(e.last.reps) : "") + " (" + fmtDate(e.last.date) + ")" : "Ingen tidigare vikt sparad"}</span></div>` : ""}</div></details>`).join("");
  }
  if (s.reason) body += `<div class="card"><h3>Bra att veta</h3><p>${esc(s.reason)}</p></div>`;
  showDrawer(`<div class="top"><button class="x" aria-label="Stäng">×</button><div class="kicker">${longDate(s.date)}, ${STATUS[s.status]}</div><h2>${esc(s.title)}</h2>${chips(s, det)}${C.profile(det.blocks, 60)}</div><div class="body">${body}</div>`);
  const d = $("#drawer");
  d.querySelectorAll("button[data-a]").forEach(b => b.onclick = async () => { await api("/api/session/" + id, "POST", { status: b.dataset.a }); closeDrawer(); route(); });
  $("#mv").onchange = async e => { if (e.target.value) { await api("/api/session/" + id, "POST", { date: e.target.value }); toast("Passet är flyttat"); closeDrawer(); route(); } };
  d.querySelectorAll("[data-ex]").forEach(i => i.onchange = async () => {
    const ex = i.dataset.ex, wv = d.querySelector(`[data-ex="${ex}"][data-f="weight"]`).value, rv = d.querySelector(`[data-ex="${ex}"][data-f="reps"]`).value;
    try { await api("/api/exlog", "POST", { session_id: id, exercise: ex, weight: wv === "" ? null : parseFloat(wv), reps: rv }).then(r => toast(r.queued ? "Sparat i telefonen. Skickas när datorn svarar." : "Sparat")); } catch (err) { toast(err.message); }
  });
}

function openActivity(id) {
  // Passet öppnas som egen sida med grafer. Den gamla sidopanelen finns kvar nedan som reserv.
  S.cameFrom = location.hash || "#idag";
  location.hash = "#pass/" + id;
}

async function openActivityDrawer(id) {
  let a; try { a = await api("/api/activity/" + id); } catch (e) { toast(e.message); return; }
  const zn = ["Zon 1", "Zon 2", "Zon 3", "Zon 4", "Zon 5"];
  let body = "";
  if (a.notes.length) body += `<div class="card"><h3>Coachens läsning</h3><ul class="why">${a.notes.map(n => "<li>" + esc(n) + "</li>").join("")}</ul></div>`;
  if (a.plan) body += `<div class="card"><h3>Mot planen</h3><p>Planerat: ${esc(a.plan.title)}, ${fmtDur(a.plan.duration_min)}${a.plan.distance_km ? ", " + k1(a.plan.distance_km) + " km" : ""}. Gjort: ${fmtDur(a.duration_s / 60)}${a.distance_m ? ", " + fmtKm(a.distance_m) : ""}.</p></div>`;
  if (a.zones5 && a.zones5.some(v => v > 0)) body += `<div class="card"><h3>Tid i pulszoner</h3><p class="sub">Minuter per zon enligt klockans zoner</p><div id="a_z"></div></div>`;
  body += `<div class="card"><h3>Mätvärden</h3><div class="kpis" style="margin-top:10px">${a.metrics.map(m => `<div class="kpi"><b style="font-size:1.5rem">${esc(m.v)}</b><span>${esc(m.k)}</span></div>`).join("")}</div></div>`;
  showDrawer(`<div class="top"><button class="x" aria-label="Stäng">×</button><div class="kicker">${longDate(a.date)}, ${esc(a.source)}</div><h2>${esc(a.name)}</h2>
    <div class="chips"><span class="chip"><span>Tid</span><b>${fmtDur(a.duration_s / 60)}</b></span>${a.distance_m ? `<span class="chip"><span>Sträcka</span><b>${fmtKm(a.distance_m)}</b></span>` : ""}${a.structure ? `<span class="chip"><span>Typ</span><b>${esc(a.structure)}</b></span>` : ""}${a.label ? `<span class="chip"><span>Klockans bedömning</span><b>${esc(a.label)}</b></span>` : ""}</div></div><div class="body">${body}</div>`);
  if ($("#a_z")) C.hbar($("#a_z"), a.zones5.map((v, i) => ({ name: zn[i], value: v, color: C.ZONE[i] })), v => k1(v) + " min");
}

// ---------- Analys ----------
async function viewAnalysis() {
  const d = await api("/api/analysis"), f = d.fitness, W = d.weeks;
  if (!d.runs.length && !W.some(w => w.sessions)) { main.innerHTML = `<h1>Analys</h1><div class="card"><p>Här visas diagram och insikter när dina pass är synkade.</p><a class="btn" href="#installningar">Koppla en datakälla</a></div>`; redraw = null; return; }
  const sec = [["insikter", "Insikter"], ["form", "Form och farter"], ["volym", "Volym"], ["intensitet", "Intensitet"], ["teknik", "Effektivitet och teknik"], ["aterhamtning", "Återhämtning"], ["monster", "Mönster"]];
  const card = (cls, title, sub, id, extra) => `<div class="card ${cls}"><h3>${title}</h3><p class="sub">${sub}</p><div id="${id}"></div>${extra || ""}</div>`;
  let h = `<div class="pagehead"><div><h1>Analys</h1><div class="sub">Allt räknas från dina synkade pass. Håll pekaren över ett diagram för exakta värden.</div></div></div>
    <div class="tabs">${sec.map(([k, n]) => `<a href="#analys" data-go="s_${k}">${n}</a>`).join("")}</div>`;
  h += `<h2 id="s_insikter" style="margin-top:0">Insikter</h2><div class="insights">${d.cards.map(insightCard).join("")}</div>`;
  h += `<h2 id="s_form">Form och farter</h2><div class="cols">
    <div class="card c4"><h3>Dina ankare</h3><p class="sub">${esc(f.t_source || "")}</p><div class="kpis"><div class="kpi"><b>${f.t_pace || "–"}</b><span>tröskelfart per km</span></div><div class="kpi"><b>${f.lthr || "–"}</b><span>tröskelpuls, ${esc(f.lthr_source || "okänd")}</span></div></div>
      <table style="margin-top:14px">${(f.pred || []).map(p => `<tr><td>${esc(p.name)}</td><td class="n"><b>${p.time}</b></td></tr>`).join("")}</table><p class="small muted">Tider som formen pekar mot i dag. Säkerhet: ${esc(f.confidence || "låg")}.</p></div>
    <div class="card c4"><h3>Pulszoner</h3><p class="sub">Utgår från tröskelpulsen ${f.lthr || "–"}${f.hrmax ? ", upp till maxpuls " + f.hrmax : ""}</p>${(f.zones || []).map(z => `<div class="zrow"><i style="background:${C.ZONE[z.z - 1]}"></i><span><b>Zon ${z.z}</b> ${esc(z.name)}</span><span>${z.lo == null ? "under " + (z.hi + 1) : z.hi == null ? "över " + z.lo : z.lo + "–" + z.hi}</span></div>`).join("") || '<p class="muted">Ingen tröskelpuls ännu.</p>'}
      ${f.watch_zones ? `<details style="margin-top:12px"><summary class="small muted">Jämför med klockans zoner (${esc(f.watch_method || "")})</summary><table style="margin-top:6px">${f.watch_zones.map(z => `<tr><td>Zon ${z.z}</td><td class="n">${z.lo}–${z.hi}</td></tr>`).join("")}</table><p class="small muted">Klockans zoner är procent av maxpuls. Appens zoner utgår från din tröskel, som varierar mer mellan personer än maxpulsen gör.</p></details>` : ""}</div>
    <div class="card c4"><h3>Träningsfarter</h3><p class="sub">Minuter per kilometer</p>${(f.paces || []).map(p => `<div class="zrow"><i style="background:${C.ZONE[p.z - 1]}"></i><span>${esc(p.name)}</span><span><b>${esc(p.pace.replace("/km", ""))}</b></span></div>`).join("") || '<p class="muted">Inga farter ännu.</p>'}</div>
    ${card("c6", "Formkurva", "Skattad halvmaratontid vecka för vecka. Lägre är bättre." + (d.goal && d.goal.target ? " Måltid " + d.goal.target + "." : ""), "c_pred")}
    ${card("c6", "Belastning", "Grundnivå (sex veckors snitt) och aktuell belastning (en veckas snitt). När den aktuella ligger över grundnivån bygger du, under den vilar du.", "c_load")}
    <div class="card"><h3>Bästa tider i träning</h3><p class="sub">Snabbaste delsträckor som klockan har registrerat</p><table><tr><th>Distans</th><th class="n">Bästa</th><th class="n">Fart per km</th><th>Datum</th><th class="n">Senaste 10 veckorna</th></tr>
      ${d.bests.map(b => `<tr><td><b>${b.dist}</b></td><td class="n">${b.time}</td><td class="n">${b.pace}</td><td>${fmtDate(b.date)}</td><td class="n">${b.recent || "–"}</td></tr>`).join("")}</table></div></div>`;
  h += `<h2 id="s_volym">Volym</h2><div class="cols">${card("c6", "Träningstid per vecka", "Timmar per träningsform, 16 veckor. Pågående vecka är ljusare.", "c_hours")}
    ${card("c6", "Löpning per vecka", "Kilometer per vecka och längsta passet som linje", "c_km")}</div>`;
  h += `<h2 id="s_intensitet">Intensitet</h2><div class="cols">${card("c8", "Fördelning per vecka", "Minuter kondition i lugn zon, tröskelzon och hård zon. Målbild: minst tre fjärdedelar lugnt.", "c_int")}
    ${card("c4", "Typ av pass", "Klockans bedömning av konditionspassen, senaste åtta veckorna", "c_te")}</div>`;
  h += `<h2 id="s_teknik">Effektivitet och teknik</h2><div class="cols">
    ${card("c6", "Aerob effektivitet", "Meter per minut per pulsslag på lugna pass. Stigande linje betyder att du springer fortare på samma puls.", "c_ef")}
    ${card("c6", "Fart mot puls", "Varje punkt är ett löppass. Snabbare fart vid samma puls över tid är förbättrad kondition.", "c_ph")}
    ${card("c6", "Stegfrekvens", "Steg per minut, per löppass", "c_cad")}${card("c6", "Markkontakttid", "Millisekunder per steg. Kortare är oftast effektivare.", "c_gct")}</div>`;
  h += `<h2 id="s_aterhamtning">Återhämtning</h2><div class="cols">${card("c6", "HRV", "Nattvärde i millisekunder. Det gröna bandet är ditt normala spann.", "c_hrv")}${card("c6", "Sömn", "Timmar per natt", "c_sleep")}</div>`;
  h += `<h2 id="s_monster">Mönster</h2><div class="cols">${card("c6", "När du tränar", "Antal pass per veckodag och tid, tolv veckor", "c_heat")}
    <div class="card c6"><h3>Din träning i siffror</h3><p class="sub">Snitt de senaste åtta veckorna</p><div class="kpis"><div class="kpi"><b>${k1(d.patterns.hours_per_week || 0)} h</b><span>per vecka</span></div><div class="kpi"><b>${k1(d.patterns.sessions_per_week || 0)}</b><span>pass per vecka</span></div>
      <div class="kpi"><b>${k1(d.patterns.hard_per_week || 0)}</b><span>hårda pass per vecka</span></div><div class="kpi"><b>${d.patterns.easy_pace_s ? pace(d.patterns.easy_pace_s).replace("/km", "") : "–"}</b><span>lugn fart per km</span></div>
      <div class="kpi"><b>${d.longest_30d ? k1(d.longest_30d) + " km" : "–"}</b><span>längsta pass, 30 dagar</span></div><div class="kpi"><b>${d.longest_30d ? k1((d.longest_30d * 1.1).toFixed(1)) + " km" : "–"}</b><span>tak för nästa långpass</span></div></div></div></div>`;
  main.innerHTML = h;
  main.querySelectorAll("[data-go]").forEach(a => a.onclick = e => { e.preventDefault(); document.getElementById(a.dataset.go).scrollIntoView({ behavior: "smooth", block: "start" }); });
  redraw = () => {
    const wl = W.map(w => fmtDate(w.start)), wt = W.map(w => "Vecka " + fmtDate(w.start)), dim = W.map(w => w.current);
    C.bars($("#c_hours"), { labels: wl, tips: wt, dim, fmt: v => C.num(v) + " h", height: 230,
      series: [["run", "Löpning"], ["ride", "Cykling"], ["strength", "Styrka"], ["other", "Övrigt"]].map(([k, n]) => ({ name: n, color: SPORTC[k], values: W.map(w => w.hours[k]) })).filter(s => s.values.some(v => v > 0)) });
    C.bars($("#c_km"), { labels: wl, tips: wt, dim, fmt: v => C.num(v) + " km", height: 230, series: [{ name: "Kilometer per vecka", color: C.SPORT.run, values: W.map(w => w.run_km) }], line: { name: "Längsta pass", color: C.INK, values: W.map(w => w.longest_km || null) } });
    C.bars($("#c_int"), { labels: wl, tips: wt, dim, fmt: v => Math.round(v) + " min", height: 230, series: ["Lugnt", "Tröskel", "Hårt"].map((n, i) => ({ name: n, color: C.LEVEL[i], values: W.map(w => w.zone_min[i]) })) });
    C.hbar($("#c_te"), d.te.map(t => ({ name: t.name, value: t.n, color: { "Återhämtning": C.ZONE[0], Bas: C.ZONE[1], Tempo: C.ZONE[2], "Tröskel": C.ZONE[3], VO2max: C.ZONE[4] }[t.name] || "#6F7F78" })), v => v + " pass");
    C.line($("#c_pred"), { x: d.pred.map(p => fmtDate(p.date)), invert: true, height: 230, pad: { l: 58 }, yfmt: hms, fmt: hms, series: [{ name: "Skattad halvmaratontid", color: C.SPORT.run, values: d.pred.map(p => p.hm_s), end: d.pred.length ? hms(d.pred[d.pred.length - 1].hm_s) : "" }]
      .concat(d.goal && d.goal.target_time_s && Math.abs(d.goal.distance_km - 21.1) < 0.2 ? [{ name: "Måltid", color: C.ACCENT, values: d.pred.map(() => d.goal.target_time_s), dash: true }] : []) });
    const L = d.load.filter((_, i) => i % 2 === 0);
    C.line($("#c_load"), { x: L.map(p => fmtDate(p.date)), zero: true, height: 230, series: [{ name: "Grundnivå", color: C.ACCENT, values: L.map(p => p.base), area: true }, { name: "Aktuell", color: "#D24F3A", values: L.map(p => p.recent) }], fmt: v => C.num(v) });
    const t0 = new Date(d.runs.length ? d.runs[0].date : Date.now()).getTime(), day = x => Math.round((new Date(x).getTime() - t0) / 864e5), dfmt = v => fmtDate(new Date(t0 + v * 864e5).toISOString().slice(0, 10));
    C.scatter($("#c_ef"), { points: d.runs.filter(r => r.ef).map(r => ({ x: day(r.date), y: r.ef, color: C.SPORT.run, tip: fmtDate(r.date) + " " + r.name + ": " + C.num(r.ef, 2) + " (" + pace(r.pace_s) + ", puls " + Math.round(r.hr) + ")" })), trend: true, xfmt: dfmt, yfmt: v => C.num(v, 2) });
    C.scatter($("#c_ph"), { points: d.runs.filter(r => r.hr).map(r => ({ x: r.hr, y: r.pace_s, color: r.hard ? C.ZONE[4] : C.ZONE[1], tip: fmtDate(r.date) + " " + r.name + ": " + pace(r.pace_s) + ", puls " + Math.round(r.hr) })), invertY: true, xlab: "Snittpuls", yfmt: v => pace(v).replace("/km", ""), legend: [{ name: "Lugna pass", color: C.ZONE[1] }, { name: "Hårda pass", color: C.ZONE[4] }] });
    const rc = d.runs.filter(r => r.cadence), rg = d.runs.filter(r => r.gct);
    C.line($("#c_cad"), { x: rc.map(r => fmtDate(r.date)), tips: rc.map(r => fmtDate(r.date) + " " + r.name), series: [{ name: "Steg per minut", color: C.SPORT.run, values: rc.map(r => r.cadence) }], fmt: v => Math.round(v) + " spm", height: 190 });
    C.line($("#c_gct"), { x: rg.map(r => fmtDate(r.date)), tips: rg.map(r => fmtDate(r.date) + " " + r.name), series: [{ name: "Markkontakt", color: C.SPORT.strength, values: rg.map(r => r.gct) }], fmt: v => Math.round(v) + " ms", height: 190 });
    const hv = d.health.filter(x => x.hrv_ms), vals = hv.map(x => x.hrv_ms).slice().sort((a, b) => a - b);
    C.line($("#c_hrv"), { x: hv.map(x => fmtDate(x.date)), height: 210, band: vals.length >= 8 ? { lo: vals[Math.floor(vals.length * 0.2)], hi: vals[Math.floor(vals.length * 0.8)], name: "Ditt normala spann" } : null, series: [{ name: "HRV", color: C.SPORT.run, values: hv.map(x => x.hrv_ms) }], fmt: v => Math.round(v) + " ms" });
    const sl = d.health.filter(x => x.sleep_h);
    if (sl.length) C.bars($("#c_sleep"), { labels: sl.map(x => fmtDate(x.date)), height: 210, min: 9, fmt: v => C.num(v) + " h", series: [{ name: "Sömn", color: "#3A8AD0", values: sl.map(x => x.sleep_h) }] }); else $("#c_sleep").innerHTML = '<p class="muted small">Ingen sömndata synkad.</p>';
    C.heat($("#c_heat"), d.heat);
  };
  redraw();
}

// ---------- Pass ----------
async function viewPass() {
  if (S.arg && /^\d+$/.test(S.arg)) return PV.view(+S.arg);
  const a = await api("/api/activities?limit=120"), f = S.passFilter || "alla";
  const rows = a.filter(x => f === "alla" || x.sport === f);
  let h = `<div class="pagehead"><div><h1>Pass</h1><div class="sub">${a.length} senaste passen. Välj ett pass för zoner, mätvärden och coachens läsning.</div></div></div>
    <div class="tabs" style="position:static;padding:0">${[["alla", "Alla"], ["run", "Löpning"], ["ride", "Cykling"], ["strength", "Styrka"], ["other", "Övrigt"]].filter(([k]) => k === "alla" || a.some(x => x.sport === k)).map(([k, n]) => `<a href="#pass" data-f="${k}" class="${k === f ? "on" : ""}">${n}</a>`).join("")}</div>`;
  if (!a.length) h += `<div class="card"><p>Inga pass ännu. Koppla Garmin eller Wahoo, eller dra in en fil under Inställningar.</p><a class="btn" href="#installningar">Till inställningar</a></div>`;
  h += `<div class="alist">${rows.map(x => `<button class="arow" data-act="${x.id}"><span class="d">${longDate(x.date).replace(/^(\S+) /, (m, w) => w.slice(0, 3) + " ")}</span>
    <span><span class="dot" style="background:${SPORTC[x.sport]}"></span><span class="nm">${esc(x.name)}</span>${x.hard ? ' <span class="pill warn">' + esc(x.structure || "hårt") + "</span>" : ""}</span>
    <span class="nums"><span><b>${fmtDur(x.duration_s / 60)}</b></span>${x.distance_m ? `<span><b>${fmtKm(x.distance_m)}</b></span>` : ""}${x.sport === "run" && x.distance_m > 500 ? `<span>${pace(x.duration_s / (x.distance_m / 1000))}</span>` : ""}${x.avg_hr ? `<span>puls ${Math.round(x.avg_hr)}</span>` : ""}</span>
    ${x.z1_s != null && x.sport !== "strength" ? C.split([x.z1_s / 60, x.z2_s / 60, x.z3_s / 60], C.LEVEL, ["Lugnt", "Tröskel", "Hårt"]) : ""}</button>`).join("")}</div>`;
  main.innerHTML = h; redraw = null;
  main.querySelectorAll("[data-f]").forEach(b => b.onclick = e => { e.preventDefault(); S.passFilter = b.dataset.f; viewPass(); });
  bindOpen(main);
}

function viewMore() {
  main.innerHTML = `<h1>Mer</h1><div class="morelist" style="margin-top:18px"><a href="#pass">Pass <span>Alla genomförda pass</span></a><a href="#mal">Mål <span>Lopp och måltider</span></a><a href="#installningar">Inställningar <span>Datakällor, profil och coach</span></a></div>`;
  redraw = null;
}

Object.assign(ROUTES, { idag: viewToday, vecka: viewWeek, analys: viewAnalysis, pass: viewPass, mer: viewMore });
route().then(() => { flushQueue(); setTimeout(warmCache, 1500); });

// Fasen: var du är på vägen mot loppet, vad fasen innebär och vad som kommer sedan.
function phaseCard(s, ws) {
  if (!s) return "";
  const tl = s.timeline, extra = [];
  if (s.legs_per_week != null) extra.push(s.legs_per_week + " benpass" + (s.upper_per_week ? " och " + s.upper_per_week + " överkroppspass" : "") + " i veckan");
  if (s.weeks_to_race != null && s.weeks_to_race > 0) extra.push(s.weeks_to_race + " veckor kvar till loppveckan");
  let h = `<section class="card phase" aria-labelledby="phase-h"><div class="phase-top"><div><div class="kicker">Fas just nu</div>
    <h2 id="phase-h">${esc(s.phase_name)}${s.deload ? ", avlastningsvecka" : ""}</h2></div>${extra.length ? `<p class="small muted">${esc(extra.join(". "))}.</p>` : ""}</div>
    <p class="phase-info">${esc(s.phase_info || "")}${s.deload ? " " + esc(s.deload_info || "") : ""}</p>`;
  if (tl && tl.segments.length) {
    const total = tl.segments.reduce((a, g) => a + g.weeks, 0);
    const at = Math.round((new Date(ws + "T12:00:00") - new Date(tl.segments[0].start + "T12:00:00")) / 864e5 / 7);
    const pos = Math.min(100, Math.max(0, 100 * (at + 0.5) / total));
    const deloads = tl.segments.flatMap(g => g.deloads);
    const nxt = tl.segments.find(g => g.start > ws);
    h += `<div class="phasebar" role="img" aria-label="${esc("Faserna fram till " + tl.goal + ". Du är i " + s.phase_name + ".")}">
      ${tl.segments.map(g => `<span class="seg ${g.current ? "on" : ""}" style="flex-grow:${g.weeks}"></span>`).join("")}
      ${deloads.map(d => { const i = Math.round((new Date(d + "T12:00:00") - new Date(tl.segments[0].start + "T12:00:00")) / 864e5 / 7); return `<i class="dl" style="left:${100 * (i + 0.5) / total}%"></i>`; }).join("")}
      <b class="now" style="left:${pos}%"></b></div>
    <details class="phaseall"><summary>Alla faser fram till loppet</summary><ol class="phaselist">${tl.segments.map(g => `<li class="${g.current ? "on" : ""}"><span class="n">${esc(g.name)}</span><span class="d">${fmtDate(g.start)} till ${fmtDate(g.end)}</span><span class="w">${g.weeks} ${g.weeks === 1 ? "vecka" : "veckor"}</span></li>`).join("")}</ol></details>
    <p class="small muted">${nxt ? esc("Nästa fas: " + nxt.name + " från " + longDate(nxt.start) + ". ") : ""}${deloads.length ? esc("Avlastning veckorna " + deloads.map(fmtDate).join(", ") + ". ") : ""}${esc(tl.goal)} ${esc(longDate(tl.race))}. Datumen är en prognos och räknas baklänges från loppet.</p>`;
  }
  return h + `${s.reasons && s.reasons.length ? `<button class="quiet phase-why" id="towhy">Så har den här veckan planerats</button>` : ""}</section>`;
}
