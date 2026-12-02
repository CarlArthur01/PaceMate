"use strict";
const $ = (s, el) => (el || document).querySelector(s);
const main = $("#main");
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const WD = ["måndag", "tisdag", "onsdag", "torsdag", "fredag", "lördag", "söndag"];
const SPORT = { run: "Löpning", ride: "Cykling", strength: "Styrka", other: "Övrigt" };
const S = { state: null, weekStart: null, open: null };

// ---------- Nätverk med offlineläge ----------
// GET-svar sparas i localStorage. Når vi inte datorn visas senast sparade data,
// och viktloggning/statusändringar köas tills datorn svarar igen.
const PM = { q: "pm:queue", offline: false };
const lsGet = k => { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { } };
function netFetch(path, opt, ms) {
  const c = new AbortController(), t = setTimeout(() => c.abort(), ms || 8000);
  return fetch(path, Object.assign({ signal: c.signal }, opt)).finally(() => clearTimeout(t));
}
function queueable(path, method, body) {
  if (method !== "POST" || !body) return false;
  if (path === "/api/exlog") return true;
  return /^\/api\/session\/\d+$/.test(path) && Object.keys(body).length === 1 && body.status;
}
function walk(o, f) { if (o && typeof o === "object") { f(o); Object.values(o).forEach(v => walk(v, f)); } }
function patchCache(path, body) {
  // Uppdatera sparad data så att det du loggat syns direkt, även offline.
  const m = /^\/api\/session\/(\d+)$/.exec(path), sid = m ? +m[1] : +body.session_id;
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i); if (!k || !k.startsWith("pm:/api/")) continue;
    const c = lsGet(k); if (!c) continue;
    walk(c.d, o => {
      if (m && o.id === sid && "status" in o && "sport" in o) o.status = body.status;
      if (!m && k === "pm:/api/session/" + sid && Array.isArray(o.exercises))
        o.exercises.forEach(e => { if (e.id === body.exercise) e.logged = { weight: body.weight, reps: body.reps }; });
    });
    lsSet(k, c);
  }
}
function setOffline(ts) {
  PM.offline = !!ts;
  let b = document.getElementById("offline");
  if (!ts) { if (b) b.remove(); return; }
  if (!b) { b = document.createElement("div"); b.id = "offline"; b.setAttribute("role", "status"); document.body.insertBefore(b, document.getElementById("main")); }
  const n = (lsGet(PM.q) || []).length;
  b.textContent = "Datorn går inte att nå. Du ser det som sparades " + ago(ts / 1000) + "." + (n ? " " + n + " loggning" + (n > 1 ? "ar" : "") + " väntar på att skickas." : " Det du loggar skickas när datorn svarar igen.");
}
async function api(path, method, body, raw) {
  method = method || "GET";
  const opt = { method, headers: {} };
  if (raw) opt.body = body;
  else if (body) { opt.body = JSON.stringify(body); opt.headers["Content-Type"] = "application/json"; }
  let r, d;
  try { r = await netFetch(path, opt, raw ? 60000 : method === "GET" ? 8000 : 120000); d = await r.json(); }
  catch (e) {
    if (method === "GET") { const c = lsGet("pm:" + path); if (c) { setOffline(c.ts); return c.d; } }
    else if (queueable(path, method, body)) {
      const q = lsGet(PM.q) || []; q.push({ path, body, ts: Date.now() }); lsSet(PM.q, q);
      patchCache(path, body); setOffline((lsGet("pm:/api/state") || {}).ts || Date.now());
      return { ok: true, queued: true };
    }
    throw new Error(method === "GET" ? "Datorn går inte att nå och sidan är inte sparad i telefonen ännu." : "Datorn går inte att nå just nu. Det här kräver att Pacemate körs på datorn.");
  }
  if (!r.ok || (d && d.error && !d.reply)) throw new Error((d && d.error) || "Något gick fel.");
  if (method === "GET" && !path.startsWith("/api/streams/")) lsSet("pm:" + path, { ts: Date.now(), d });   // tidsserier är för stora för telefonens lagring
  if (PM.offline) { setOffline(null); flushQueue(); }
  return d;
}
async function flushQueue() {
  if (flushQueue.busy) return; const q = lsGet(PM.q) || []; if (!q.length) return;
  flushQueue.busy = true; let sent = 0;
  try {
    while (q.length) {
      const it = q[0];
      try { const r = await netFetch(it.path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(it.body) }); if (!r.ok && r.status < 400) break; }
      catch (e) { break; }
      q.shift(); lsSet(PM.q, q); sent++;
    }
  } finally { flushQueue.busy = false; }
  if (sent) { toast(sent + " sparade loggning" + (sent > 1 ? "ar" : "") + " skickades till datorn."); if (!q.length) setOffline(null); }
}
async function warmCache() {
  // Hämta veckans och nästa veckas pass i förväg så att allt finns i telefonen till gymmet.
  if (PM.offline) return;
  try {
    const w = await api("/api/week"); await api("/api/today");
    const n = await api("/api/week?start=" + addDays(w.week_start, 7));
    const ids = [w, n].flatMap(x => x.days.flatMap(d => d.sessions)).filter(x => x.status === "planned" || x.date >= w.today).map(x => x.id);
    for (const id of ids) { if (PM.offline) return; await api("/api/session/" + id); }
  } catch (e) { }
}
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => { });
window.addEventListener("online", probe);
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") { probe(); if (!PM.offline) warmCache(); } });
async function probe() {
  // När vi är offline: kolla om datorn svarar igen, skicka kön och läs in sidan på nytt.
  if (!PM.offline) return flushQueue();
  try { const r = await netFetch("/api/state", {}, 4000); if (!r.ok) return; lsSet("pm:/api/state", { ts: Date.now(), d: await r.json() }); }
  catch (e) { return; }
  setOffline(null); await flushQueue(); S.state = null; route(); warmCache();
}
setInterval(probe, 20000);
function toast(t) { const el = $("#toast"); el.textContent = t; el.classList.add("show"); clearTimeout(toast.t); toast.t = setTimeout(() => el.classList.remove("show"), 3500); }
const fmtDur = m => { m = Math.round(m); return m >= 60 ? Math.floor(m / 60) + " h " + (m % 60 ? (m % 60) + " min" : "") : m + " min"; };
const fmtKm = m => (m / 1000).toFixed(1).replace(".", ",") + " km";
const fmtDate = d => { const x = new Date(d + "T12:00:00"); return x.getDate() + "/" + (x.getMonth() + 1); };
const iso = d => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
const addDays = (s, n) => { const d = new Date(s + "T12:00:00"); d.setDate(d.getDate() + n); return iso(d); };
const fmtTime = s => { if (!s) return ""; s = Math.round(s); return Math.floor(s / 3600) + ":" + String(Math.floor(s % 3600 / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0"); };
const parseTime = t => { if (!t) return null; const p = t.trim().split(":").map(Number); if (p.some(isNaN)) return null; return p.length === 3 ? p[0] * 3600 + p[1] * 60 + p[2] : p.length === 2 ? p[0] * 3600 + p[1] * 60 : null; };
const pace = s => s ? Math.floor(s / 60) + ":" + String(Math.round(s % 60)).padStart(2, "0") + "/km" : "–";
const ago = ts => { if (!ts) return "aldrig"; const m = (Date.now() / 1000 - ts) / 60; return m < 2 ? "nyss" : m < 90 ? Math.round(m) + " min sedan" : m < 2880 ? Math.round(m / 60) + " h sedan" : Math.round(m / 1440) + " dagar sedan"; };

async function doSync(e) {
  const b = e && e.target; if (b) { b.disabled = true; b.textContent = "Synkar…"; }
  try {
    const r = await api("/api/sync", "POST", {});
    const errs = Object.entries(r.results || {}).filter(([, v]) => v.error).map(([k, v]) => k + ": " + v.error);
    if (errs.length) toast(errs[0]);
    else if (!Object.keys(r.results || {}).length) toast("Ingen källa är kopplad ännu. Gå till Inställningar.");
    else toast((r.new ? r.new + " nya pass. Veckan är uppdaterad." : "Inga nya pass.") +
      (r.streams_pending ? " Detaljer för " + r.streams_pending + " pass hämtas i bakgrunden." : ""));
  } catch (err) { toast(err.message); }
  await loadState(); route(); warmCache();
}

// ---------- Coach ----------
async function viewCoach() {
  const [c, notes] = await Promise.all([api("/api/chat"), api("/api/notes")]);
  const a = c.agent;
  let h = `<h1>Coach</h1><p class="muted">Fråga om träningen eller berätta hur kroppen känns. Coachen ser din vecka, dina mål och ditt mönster, och planerar om när det behövs.</p>`;
  if (!a.found) h += `<div class="panel"><h3>Coachen behöver Claude Code</h3><p>Claude Code hittades inte på den här datorn. Installera det, logga in med ditt Claude-konto och starta om Pacemate. Känningar kan du lägga in nedan även utan coachen, schemat anpassas ändå.</p></div>`;
  h += `<div class="panel"><div class="chat" id="chat">${c.messages.map(m => `<div class="msg ${m.role === "user" ? "user" : "coach"}">${esc(m.text)}</div>`).join("") || '<p class="muted">Inga meddelanden ännu. Prova: "Jag känner av vänster vad efter gårdagens pass" eller "Kan jag flytta långpasset till lördag?"</p>'}</div>
    <form class="chatform" id="cf"><textarea id="ct" placeholder="Skriv till coachen" aria-label="Meddelande till coachen" ${a.found ? "" : "disabled"}></textarea><button ${a.found ? "" : "disabled"}>Skicka</button></form>
    <p class="small muted" style="margin-top:10px">${a.calls_month} anrop den här månaden${a.cost_month_usd ? ", motsvarar ungefär " + a.cost_month_usd.toFixed(2).replace(".", ",") + " dollar av abonnemangets kredit" : ""}.</p></div>`;
  h += `<h2>Känningar och annat som påverkar träningen</h2><div class="panel">
    ${notes.length ? "<table><tr><th>Vad</th><th>Var</th><th>Nivå</th><th>Gäller till</th><th></th></tr>" + notes.map(n => `<tr><td>${esc(n.text)}</td><td>${esc(n.body_part || "")}</td><td>${["Info", "Lätt", "Påverkar", "Hindrar löpning"][n.severity || 0]}</td><td>${n.active_until ? fmtDate(n.active_until) : "tills vidare"}</td><td class="n"><button class="quiet" data-del="${n.id}">Ta bort</button></td></tr>`).join("") + "</table>" : '<p class="muted">Inget noterat just nu.</p>'}
    <form id="nf"><div class="grid2">
      <div><label for="nt">Vad känner du?</label><input id="nt" placeholder="Stram vad, förkyld, sovit dåligt" required></div>
      <div><label for="nb">Var i kroppen?</label><input id="nb" placeholder="Vänster vad"></div>
      <div><label for="ns">Hur mycket påverkar det?</label><select id="ns"><option value="1">Lätt känning, går att träna</option><option value="2">Påverkar träningen</option><option value="3">Smärta, kan inte springa</option><option value="0">Bara information</option></select></div>
      <div><label for="nd">Hur länge ska det gälla?</label><select id="nd"><option value="3">3 dagar</option><option value="7" selected>1 vecka</option><option value="14">2 veckor</option><option value="30">1 månad</option></select></div>
    </div><p style="margin-top:16px"><button>Spara och planera om</button></p></form></div>`;
  main.innerHTML = h;
  const chat = $("#chat"); chat.scrollTop = chat.scrollHeight;
  $("#cf").onsubmit = async e => {
    e.preventDefault(); const t = $("#ct").value.trim(); if (!t) return;
    chat.insertAdjacentHTML("beforeend", `<div class="msg user">${esc(t)}</div><div class="msg coach" id="wait">Coachen tänker…</div>`);
    chat.scrollTop = chat.scrollHeight; $("#ct").value = ""; e.target.querySelector("button").disabled = true;
    try {
      const r = await api("/api/chat", "POST", { text: t });
      $("#wait").outerHTML = `<div class="msg coach">${esc(r.reply)}</div>` + (r.changed && r.changed.length ? `<div class="small muted">Ändrat: ${esc(r.changed.join(", "))}</div>` : "");
    } catch (err) { $("#wait").outerHTML = `<div class="msg err">${esc(err.message)}</div>`; }
    e.target.querySelector("button").disabled = false; chat.scrollTop = chat.scrollHeight;
  };
  $("#ct").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#cf").requestSubmit(); } };
  $("#nf").onsubmit = async e => {
    e.preventDefault();
    await api("/api/notes", "POST", { text: $("#nt").value, body_part: $("#nb").value, severity: +$("#ns").value, days: +$("#nd").value, kind: +$("#ns").value ? "injury" : "info" });
    toast("Sparat. Veckan är planerad om."); route();
  };
  main.querySelectorAll("[data-del]").forEach(b => b.onclick = async () => { await api("/api/notes/" + b.dataset.del, "DELETE"); route(); });
}

// ---------- Mål ----------
async function viewGoals() {
  const g = S.state.goals;
  let h = `<h1>Mål</h1><p class="muted">Huvudmålet styr fas, långpass och nedtrappning. Schemat räknar baklänges från datumet.</p>`;
  h += `<div class="panel">${g.length ? "<table class=\"rtable\"><tr><th>Mål</th><th>Datum</th><th class=n>Distans</th><th class=n>Måltid</th><th></th></tr>" + g.map(x => `<tr><td><b>${esc(x.title)}</b> ${x.is_primary ? '<span class="pill ok">Huvudmål</span>' : ""}</td><td data-l="Datum">${x.date}</td><td class="n" data-l="Distans">${x.distance_km ? String(x.distance_km).replace(".", ",") + " km" : "–"}</td><td class="n" data-l="Måltid">${fmtTime(x.target_time_s) || "–"}</td><td class="n act-cell"><button class="quiet" data-edit="${x.id}">Ändra</button><button class="quiet" data-del="${x.id}">Ta bort</button></td></tr>`).join("") + "</table>" : '<p class="muted">Inga mål ännu.</p>'}</div>`;
  h += `<h2 id="gh">Lägg till mål</h2><form class="panel" id="gf"><input type="hidden" id="gid"><div class="grid2">
    <div><label for="gt">Namn</label><input id="gt" required placeholder="Halvmaraton i juni"></div>
    <div><label for="gd">Datum</label><input id="gd" type="date" required></div>
    <div><label for="gk">Distans i km</label><input id="gk" type="number" step="0.001" min="0" placeholder="Halvmaraton är 21,1"></div>
    <div><label for="gm">Måltid (t:mm:ss), om du har en</label><input id="gm" placeholder="1:45:00"></div></div>
    <label class="check" style="margin-top:16px"><input type="checkbox" id="gp" checked> Det här är mitt huvudmål</label>
    <p style="margin-top:16px"><button>Spara mål</button></p></form>`;
  main.innerHTML = h;
  main.querySelectorAll("[data-del]").forEach(b => b.onclick = async () => { await api("/api/goals/" + b.dataset.del, "DELETE"); await loadState(); route(); });
  main.querySelectorAll("[data-edit]").forEach(b => b.onclick = () => {
    const x = g.find(y => y.id === +b.dataset.edit);
    $("#gid").value = x.id; $("#gt").value = x.title; $("#gd").value = x.date; $("#gk").value = x.distance_km || ""; $("#gm").value = fmtTime(x.target_time_s); $("#gp").checked = !!x.is_primary;
    $("#gh").textContent = "Ändra mål"; $("#gt").focus();
  });
  $("#gf").onsubmit = async e => {
    e.preventDefault();
    const tt = $("#gm").value.trim();
    if (tt && !parseTime(tt)) { toast("Skriv måltiden som t:mm:ss, till exempel 1:45:00"); return; }
    await api("/api/goals", "POST", { id: +$("#gid").value || null, title: $("#gt").value, date: $("#gd").value, distance_km: parseFloat(String($("#gk").value).replace(",", ".")) || null, target_time_s: parseTime(tt), is_primary: $("#gp").checked });
    toast("Målet är sparat. Schemat är uppdaterat."); await loadState(); route();
  };
}

// ---------- Inställningar ----------
async function viewSettings() {
  const [c, st] = await Promise.all([api("/api/connections"), loadState()]);
  const p = st.profile, a = st.agent;
  let h = `<h1>Inställningar</h1><h2>Datakällor</h2>`;
  h += c.connections.map(k => {
    const r = k.last_result || {};
    return `<div class="panel" data-conn="${k.id}"><div class="row" style="justify-content:space-between"><h3>${esc(k.name)}</h3><span class="pill ${k.connected ? "ok" : ""}">${k.connected ? "Kopplad, " + k.count + " pass" : "Inte kopplad"}</span></div>
      <p>${esc(k.what)}</p>
      ${k.connected ? `<p class="small muted">Senast synkad ${ago(k.last_sync)}.${r.new != null ? " " + r.new + " nya pass senast." : ""}</p>` : ""}
      ${r.error ? `<p><span class="pill warn">Fel</span> ${esc(r.error)}</p>` : ""}${(r.warnings || []).map(w => `<p class="small muted">${esc(w)}</p>`).join("")}
      <details ${k.connected ? "" : "open"}><summary><b>Så kopplar du ${esc(k.name)}</b></summary><ol class="steps">${k.guide.map(g => "<li>" + esc(g).replace(/(https?:\/\/[^\s]+)/g, "<code>$1</code>") + "</li>").join("")}</ol>
      <p class="small"><a href="${esc(k.link)}" target="_blank" rel="noopener">Öppna ${esc(k.link.replace("https://", "").split("/")[0])}</a></p><p class="small muted">${esc(k.note)}</p></details>
      <form><div class="grid2">${k.fields.map(f => `<div><label for="${k.id}_${f.key}">${esc(f.label)}</label><input id="${k.id}_${f.key}" name="${f.key}" type="${f.secret ? "password" : "text"}" autocomplete="off" placeholder="${esc(k.saved[f.key] || "")}"></div>`).join("")}</div>
      <p class="row" style="margin-top:16px"><button>${k.oauth ? "Spara" : "Spara och synka"}</button>${k.oauth && k.saved.client_id ? `<a class="btn ghost" href="/api/wahoo/start">Anslut ${esc(k.name)}</a>` : ""}${k.connected || Object.keys(k.saved).length ? `<button type="button" class="quiet" data-off="${k.id}">Koppla från</button>` : ""}</p></form></div>`;
  }).join("");
  h += `<div class="panel"><h3>Fil från valfri klocka eller app</h3><p>Fungerar för Polar, Suunto, Coros, Apple Watch, Strava, Zwift och alla andra som kan exportera pass. Direktkopplingar till fler märken läggs till efter hand.</p>
    <div class="drop" id="drop">Dra hit filer (.fit, .gpx, .tcx eller .zip) eller <label style="display:inline;margin:0"><a href="#" id="pick">välj filer</a><input type="file" id="file" multiple accept=".fit,.gpx,.tcx,.zip" hidden></label></div></div>`;
  h += `<h2>Om dig</h2><form class="panel" id="pf"><div class="grid2">
    <div><label for="p_city">Ort (för väder)</label><input id="p_city" value="${esc(p.city)}"></div>
    <div><label for="p_h">Träningstid per vecka, timmar</label><input id="p_h" type="number" step="0.5" min="1" max="30" value="${p.hours_per_week}"></div>
    <div><label for="p_km">Löpning per vecka just nu, km</label><input id="p_km" type="number" min="0" max="250" value="${p.weekly_run_km}"></div>
    <div><label for="p_mhr">Maxpuls ${st.max_hr && !p.max_hr ? "(avläst: " + Math.round(st.max_hr) + ")" : ""}</label><input id="p_mhr" type="number" min="120" max="230" value="${p.max_hr || ""}" placeholder="Lämna tomt för att läsa av från passen"></div>
    <div><label for="p_s">Benpass per vecka</label><select id="p_s"><option value="" ${p.legs_per_week == null ? "selected" : ""}>Enligt forskningen (2, sedan 1 nära loppet)</option>${[0, 1, 2, 3].map(n => `<option value="${n}" ${n === p.legs_per_week ? "selected" : ""}>${n}</option>`).join("")}</select></div>
    <div><label for="p_u">Överkroppspass per vecka, på lugna dagar</label><select id="p_u">${[0, 1, 2, 3].map(n => `<option value="${n}" ${n === (p.upper_per_week ?? 1) ? "selected" : ""}>${n}</option>`).join("")}</select></div>
    <div><label for="p_lr">Dag för långpass</label><select id="p_lr"><option value="">Läs av från mina pass</option>${WD.map((d, i) => `<option value="${i}" ${p.long_run_day === i ? "selected" : ""}>${d}</option>`).join("")}</select></div>
    <div><label for="p_rt">Lägsta temperatur för cykling ute, °C (med fartvind)</label><input id="p_rt" type="number" min="-20" max="25" value="${p.min_ride_temp_c}"></div>
    <div><label for="p_rn">Lägsta temperatur för löpning ute, °C</label><input id="p_rn" type="number" min="-40" max="10" value="${p.min_run_temp_c}"></div></div>
    <label>Tröskelvärden och senaste lopp (valfritt, annars räknas de från dina pass och test)</label><div class="grid2">
    <div><label for="p_lthr">Tröskelpuls</label><input id="p_lthr" type="number" min="110" max="210" value="${p.lthr || ""}" placeholder="Från laktattest eller 30-minuterstest"></div>
    <div><label for="p_tp">Tröskelfart, min:sek per km</label><input id="p_tp" value="${p.threshold_pace_s ? Math.floor(p.threshold_pace_s / 60) + ":" + String(Math.round(p.threshold_pace_s % 60)).padStart(2, "0") : ""}" placeholder="5:10"></div>
    <div><label for="p_bk">Senaste lopp, km</label><input id="p_bk" type="number" step="0.1" min="1" value="${p.bench_km || ""}" placeholder="10"></div>
    <div><label for="p_bt">Tid (t:mm:ss)</label><input id="p_bt" value="${p.bench_time_s ? fmtTime(p.bench_time_s) : ""}" placeholder="0:50:30"></div>
    <div><label for="p_bd">Datum för loppet</label><input id="p_bd" type="date" value="${p.bench_date || ""}"></div></div>
    <label>Dagar du kan träna</label><div class="row">${WD.map((d, i) => `<label class="check" style="margin:0"><input type="checkbox" name="ad" value="${i}" ${p.available_days.includes(i) ? "checked" : ""}> ${d.slice(0, 3)}</label>`).join("")}</div>
    <label>Utrustning</label><div class="row">
      <label class="check" style="margin:0"><input type="checkbox" id="p_gym" ${p.has_gym ? "checked" : ""}> Gym</label>
      <label class="check" style="margin:0"><input type="checkbox" id="p_bike" ${p.has_bike ? "checked" : ""}> Cykel</label>
      <label class="check" style="margin:0"><input type="checkbox" id="p_tm" ${p.has_treadmill !== false ? "checked" : ""}> Löpband på gymmet</label>
      <label class="check" style="margin:0"><input type="checkbox" id="p_tr" ${p.has_trainer ? "checked" : ""}> Inomhustrainer</label>
      <label class="check" style="margin:0"><input type="checkbox" id="p_pm" ${p.has_power_meter ? "checked" : ""}> Wattmätare</label></div>
    <p style="margin-top:18px"><button>Spara och planera om</button></p></form>`;
  h += `<h2>Coachen</h2><form class="panel" id="af">
    <p>${a.found ? "Claude Code hittades på datorn. Coachen använder ditt Claude-abonnemang." : "Claude Code hittades inte. Installera det och logga in med ditt Claude-konto för att använda coachen."}</p>
    <p class="small muted">Coachen anropas bara när du skriver till den och, om du vill, en gång när nya pass synkats. ${a.calls_month} anrop den här månaden.</p>
    ${a.last_error ? `<p><span class="pill warn">Senaste felet</span> ${esc(a.last_error)}</p>` : ""}
    <div class="grid2"><div><label for="a_m">Modell</label><select id="a_m"><option value="haiku" ${a.config.model === "haiku" ? "selected" : ""}>Haiku, snålast</option><option value="sonnet" ${a.config.model === "sonnet" ? "selected" : ""}>Sonnet, starkare resonemang</option><option value="opus" ${a.config.model === "opus" ? "selected" : ""}>Opus, dyrast</option></select></div>
    <div><label for="a_h">Synka automatiskt var</label><select id="a_h">${[[0, "Aldrig, bara manuellt"], [1, "timme"], [3, "tredje timme"], [6, "sjätte timme"], [24, "dygn"]].map(([v, t]) => `<option value="${v}" ${(a.config.sync_hours == null ? 3 : a.config.sync_hours) == v ? "selected" : ""}>${t}</option>`).join("")}</select></div></div>
    <label class="check" style="margin-top:16px"><input type="checkbox" id="a_c" ${a.config.comment_new ? "checked" : ""}> Låt coachen kommentera när nya pass kommit in</label>
    <p style="margin-top:16px"><button>Spara</button></p></form>`;
  main.innerHTML = h;
  main.querySelectorAll("[data-conn] form").forEach(f => f.onsubmit = async e => {
    e.preventDefault(); const id = f.closest("[data-conn]").dataset.conn, body = {};
    f.querySelectorAll("input").forEach(i => body[i.name] = i.value);
    const b = f.querySelector("button"); b.disabled = true; b.textContent = "Arbetar…";
    try { const r = await api("/api/connections/" + id, "POST", body); const g = r.results && r.results[id]; toast(g && g.error ? g.error : g ? g.new + " nya pass hämtade" : "Sparat"); }
    catch (err) { toast(err.message); }
    route();
  });
  main.querySelectorAll("[data-off]").forEach(b => b.onclick = async () => { await api("/api/connections/" + b.dataset.off, "DELETE"); toast("Frånkopplad. Redan hämtade pass ligger kvar."); route(); });
  const up = async files => {
    let n = 0, seen = 0;
    for (const f of files) { try { const r = await api("/api/import?filename=" + encodeURIComponent(f.name), "POST", f, true); n += r.new; seen += r.seen; } catch (err) { toast(f.name + ": " + err.message); return; } }
    toast(n ? n + " nya pass importerade" : seen ? "Passen fanns redan" : "Inga pass hittades i filen"); await loadState();
  };
  const drop = $("#drop");
  $("#pick").onclick = e => { e.preventDefault(); $("#file").click(); };
  $("#file").onchange = e => up(e.target.files);
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove("over"); up(e.dataTransfer.files); };
  $("#pf").onsubmit = async e => {
    e.preventDefault();
    const num = id => { const v = parseFloat($(id).value); return isNaN(v) ? null : v; };
    await api("/api/profile", "POST", { city: $("#p_city").value.trim(), hours_per_week: num("#p_h") || 6, weekly_run_km: num("#p_km") || 0, max_hr: num("#p_mhr"), legs_per_week: $("#p_s").value === "" ? null : +$("#p_s").value, upper_per_week: +$("#p_u").value,
      long_run_day: $("#p_lr").value === "" ? null : +$("#p_lr").value, min_ride_temp_c: num("#p_rt") || 0, min_run_temp_c: num("#p_rn") == null ? -15 : num("#p_rn"),
      available_days: [...main.querySelectorAll("[name=ad]:checked")].map(i => +i.value), has_gym: $("#p_gym").checked, has_bike: $("#p_bike").checked, has_trainer: $("#p_tr").checked, has_treadmill: $("#p_tm").checked, has_power_meter: $("#p_pm").checked,
      lthr: num("#p_lthr"), threshold_pace_s: (() => { const t = $("#p_tp").value.trim().split(":").map(Number); return t.length === 2 && !t.some(isNaN) ? t[0] * 60 + t[1] : null; })(),
      bench_km: num("#p_bk"), bench_time_s: parseTime($("#p_bt").value), bench_date: $("#p_bd").value || null });
    toast("Sparat. Veckan är planerad om."); route();
  };
  $("#af").onsubmit = async e => { e.preventDefault(); await api("/api/agent", "POST", { model: $("#a_m").value, sync_hours: +$("#a_h").value, comment_new: $("#a_c").checked }); toast("Sparat"); };
}

// ---------- Ram ----------
// ---------- Ram ----------
const ROUTES = { coach: viewCoach, mal: viewGoals, installningar: viewSettings };      // fler vyer läggs till i ui.js
async function loadState() { S.state = await api("/api/state"); return S.state; }
async function route() {
  const parts = (location.hash || "#idag").slice(1).split("/"), key = ROUTES[parts[0]] ? parts[0] : "idag", fn = ROUTES[key];
  S.arg = parts[1] || null;                  // t.ex. #pass/123
  document.querySelectorAll("[data-r]").forEach(a => { const on = a.dataset.r === key; a.classList.toggle("on", on); on ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"); });
  document.body.dataset.view = key;
  try { if (!S.state) await loadState(); await fn(); }
  catch (e) { console.error(e); main.innerHTML = `<h1>Det gick inte att läsa in sidan</h1><p>${esc(e.message)}</p><p><button onclick="location.reload()">Försök igen</button></p>`; }
}
document.getElementById("topsync").onclick = e => doSync(e);
window.addEventListener("hashchange", () => { closeDrawer && closeDrawer(); route(); window.scrollTo(0, 0); });
// Klistrade rader (.tabs, passidans sammanfattning) lägger sig direkt under toppraden, oavsett hur hög den är.
(() => { const tb = document.querySelector(".topbar"); if (!tb) return;
  const set = () => document.documentElement.style.setProperty("--topbar-h", Math.ceil(tb.getBoundingClientRect().height) + "px");
  set(); if (window.ResizeObserver) new ResizeObserver(set).observe(tb); })();
