"use strict";
/* Små SVG-diagram utan beroenden. Alla tar ett element och ritar i dess bredd. Värden visas vid hovring. */
const C = (() => {
  // Validerade mot mörk yta #0F1714 (ljushet, mättnad, färgblindhet, kontrast). Zon 3 och 4 ligger i varningsbandet
  // för deuteranopi och visas därför alltid med zonnummer i text bredvid färgen.
  // Färgerna läses från CSS-variablerna i style.css (en enda källa). Värdena här är reserv om de saknas.
  const css = getComputedStyle(document.documentElement), tok = (n, f) => css.getPropertyValue(n).trim() || f;
  const SPORT = { run: tok("--run", "#3A8AD0"), ride: tok("--ride", "#2FA572"), strength: tok("--strength", "#9168DA"), other: tok("--other", "#BE8735") };
  const ZONE = [tok("--z1", "#3A8AD0"), tok("--z2", "#2FA572"), tok("--z3", "#B58C24"), tok("--z4", "#D24F3A"), tok("--z5", "#B5449A")];
  const LEVEL = [tok("--lvl1", "#3A8AD0"), tok("--lvl2", "#B58C24"), tok("--lvl3", "#CF3F5C")];
  const INK = tok("--text", "#E6EFEA"), MUTED = tok("--muted", "#8A9C94"), GRID = tok("--grid", "rgba(150,255,205,.07)"), SURF = tok("--panel", "#0F1714"), ACCENT = tok("--accent", "#5BEFA8");
  const e = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const num = (v, d) => (d == null ? String(Math.round(v * 10) / 10) : v.toFixed(d)).replace(".", ",");

  function ticks(lo, hi, n) {
    if (hi <= lo) hi = lo + 1;
    const raw = (hi - lo) / (n || 4), mag = Math.pow(10, Math.floor(Math.log10(raw))), r = raw / mag;
    const step = (r <= 1 ? 1 : r <= 2 ? 2 : r <= 5 ? 5 : 10) * mag, out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + step * 0.001; v += step) out.push(Math.round(v * 1e6) / 1e6);
    return out;
  }
  function frame(el, h, pad) {
    const w = Math.max(260, el.clientWidth || 600);
    const p = Object.assign({ l: 40, r: 12, t: 16, b: 26 }, pad || {});
    return { w, h, p, iw: w - p.l - p.r, ih: h - p.t - p.b };
  }
  /* Textalternativ för skärmläsare: period, och per serie senaste värde och spann. */
  const describe = (series, xs, fmt) => {
    const f = fmt || num, span = xs && xs.length ? xs[0] + " till " + xs[xs.length - 1] + ". " : "";
    return span + series.map(s => { const v = (s.values || []).filter(x => x != null); if (!v.length) return s.name + ": ingen data";
      return s.name + ": senast " + f(v[v.length - 1]) + ", mellan " + f(Math.min(...v)) + " och " + f(Math.max(...v)); }).join(". ");
  };
  const svg = (f, body, label) => `<svg viewBox="0 0 ${f.w} ${f.h}" width="100%" height="${f.h}" role="img" aria-label="${e(label || "Diagram")}">${body}</svg>`;
  function grid(f, tk, y, fmt) {
    return tk.map(v => `<line x1="${f.p.l}" x2="${f.w - f.p.r}" y1="${y(v)}" y2="${y(v)}" stroke="${GRID}"/><text x="${f.p.l - 8}" y="${y(v) + 4}" text-anchor="end" class="ax">${e(fmt ? fmt(v) : num(v))}</text>`).join("");
  }
  function legend(items) {
    return items.length < 2 ? "" : `<div class="legend">${items.map(i => `<span><i style="background:${i.color}"></i>${e(i.name)}</span>`).join("")}</div>`;
  }

  /* Staplar, valfritt staplade. series: [{name,color,values}], labels: text per stapel */
  function bars(el, o) {
    const f = frame(el, o.height || 200), n = o.labels.length;
    const tot = o.labels.map((_, i) => o.series.reduce((a, s) => a + (s.values[i] || 0), 0));
    const max = Math.max(o.min || 0, ...tot, ...(o.line ? o.line.values.filter(v => v != null) : [])) * 1.08 || 1;
    const tk = ticks(0, max, 4), y = v => f.p.t + f.ih * (1 - v / (tk[tk.length - 1] || 1));
    const slot = f.iw / n, bw = Math.min(24, slot * 0.62);
    let g = grid(f, tk, y, o.yfmt);
    o.labels.forEach((lab, i) => {
      const x = f.p.l + slot * i + (slot - bw) / 2;
      let acc = 0;
      const parts = o.series.map(s => ({ s, v: s.values[i] || 0 })).filter(p => p.v > 0);
      const tip = `${o.tips ? o.tips[i] : lab}: ` + (parts.length > 1 ? parts.map(p => `${p.s.name} ${o.fmt ? o.fmt(p.v) : num(p.v)}`).join(", ") + ` (totalt ${o.fmt ? o.fmt(tot[i]) : num(tot[i])})` : (o.fmt ? o.fmt(tot[i]) : num(tot[i])));
      parts.forEach((p, k) => {
        const y1 = y(acc + p.v), hh = Math.max(1, y(acc) - y1 - (k ? 2 : 0)), top = k === parts.length - 1;
        g += top ? `<path d="M${x},${y1 + hh}V${y1 + 4}q0,-4 4,-4h${bw - 8}q4,0 4,4V${y1 + hh}z" fill="${p.s.color}"${o.dim && o.dim[i] ? ' opacity=".45"' : ""}/>`
          : `<rect x="${x}" y="${y1}" width="${bw}" height="${hh}" fill="${p.s.color}"${o.dim && o.dim[i] ? ' opacity=".45"' : ""}/>`;
        acc += p.v;
      });
      g += `<rect class="hit" data-tip="${e(tip)}" x="${f.p.l + slot * i}" y="${f.p.t}" width="${slot}" height="${f.ih}" fill="transparent"/>`;
      if (n <= 9 || i % Math.ceil(n / 8) === (n - 1) % Math.ceil(n / 8)) g += `<text x="${x + bw / 2}" y="${f.h - 8}" text-anchor="middle" class="ax">${e(lab)}</text>`;
    });
    if (o.line) {
      const pts = o.line.values.map((v, i) => v == null ? null : [f.p.l + slot * i + slot / 2, y(v)]).filter(Boolean);
      g += `<polyline points="${pts.map(p => p.join(",")).join(" ")}" fill="none" stroke="${o.line.color}" stroke-width="2" stroke-linejoin="round"/>` +
        pts.map(p => `<circle cx="${p[0]}" cy="${p[1]}" r="4" fill="${o.line.color}" stroke="${SURF}" stroke-width="2"/>`).join("");
    }
    el.innerHTML = svg(f, g, o.label || describe(o.series.concat(o.line ? [o.line] : []), o.labels, o.fmt)) + legend(o.series.concat(o.line ? [o.line] : []));
  }

  /* Linjer. x: etiketter, series: [{name,color,values,area}], band: {lo,hi,name} */
  function line(el, o) {
    const f = frame(el, o.height || 200, o.pad), n = o.x.length;
    const all = o.series.flatMap(s => s.values).filter(v => v != null).concat(o.band ? [o.band.lo, o.band.hi] : []);
    if (!all.length) { el.innerHTML = '<p class="muted small">Inga värden ännu.</p>'; return; }
    let lo = Math.min(...all), hi = Math.max(...all);
    const padv = (hi - lo) * 0.12 || 1; lo = o.zero ? 0 : lo - padv; hi += padv;
    const tk = ticks(lo, hi, 4), t0 = Math.min(lo, tk[0]), t1 = Math.max(hi, tk[tk.length - 1]);
    const y = v => f.p.t + f.ih * (o.invert ? (v - t0) / (t1 - t0) : 1 - (v - t0) / (t1 - t0)), x = i => f.p.l + (n > 1 ? f.iw * i / (n - 1) : f.iw / 2);
    let g = grid(f, tk, y, o.yfmt);
    if (o.band) g += `<rect x="${f.p.l}" y="${Math.min(y(o.band.lo), y(o.band.hi))}" width="${f.iw}" height="${Math.abs(y(o.band.lo) - y(o.band.hi))}" fill="${o.band.color || ACCENT}" opacity=".1"/>`;
    o.series.forEach(s => {
      const pts = s.values.map((v, i) => v == null ? null : [x(i), y(v)]).filter(Boolean);
      if (!pts.length) return;
      if (s.area) g += `<path d="M${pts[0][0]},${f.p.t + f.ih}L${pts.map(p => p.join(",")).join("L")}L${pts[pts.length - 1][0]},${f.p.t + f.ih}z" fill="${s.color}" opacity=".1"/>`;
      g += `<polyline points="${pts.map(p => p.join(",")).join(" ")}" fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"${s.dash ? ' stroke-dasharray="1 5"' : ""}/>`;
      if (s.dots || n <= 20) g += pts.map(p => `<circle cx="${p[0]}" cy="${p[1]}" r="${n <= 20 ? 3.5 : 2.5}" fill="${s.color}" stroke="${SURF}" stroke-width="1.5"/>`).join("");
      const last = pts[pts.length - 1];
      if (s.end) g += `<circle cx="${last[0]}" cy="${last[1]}" r="5" fill="${s.color}" stroke="${SURF}" stroke-width="2"/><text x="${f.w - f.p.r}" y="${f.p.t + 2}" text-anchor="end" class="lab">${e(s.end)}</text>`;
    });
    const step = Math.max(1, Math.ceil(n / Math.max(3, Math.floor(f.iw / 70))));
    for (let i = n - 1; i >= 0; i -= step) g += `<text x="${x(i)}" y="${f.h - 8}" text-anchor="${i === n - 1 ? "end" : "middle"}" class="ax">${e(o.x[i])}</text>`;
    for (let i = 0; i < n; i++) {
      const vals = o.series.map(s => s.values[i] == null ? null : `${s.name} ${o.fmt ? o.fmt(s.values[i]) : num(s.values[i])}`).filter(Boolean);
      if (vals.length) g += `<rect class="hit" data-tip="${e((o.tips ? o.tips[i] : o.x[i]) + ": " + vals.join(", "))}" x="${x(i) - f.iw / n / 2}" y="${f.p.t}" width="${Math.max(6, f.iw / n)}" height="${f.ih}" fill="transparent"/>`;
    }
    el.innerHTML = svg(f, g, o.label || describe(o.series, o.x, o.fmt)) + legend(o.series.concat(o.band && o.band.name ? [{ name: o.band.name, color: (o.band.color || ACCENT) + "40" }] : []));
  }

  /* Punkter. points: [{x,y,color,tip}], trend: glidande median ritas som linje */
  function scatter(el, o) {
    const f = frame(el, o.height || 220, { l: 46, b: 34 });
    const P = o.points.filter(p => p.x != null && p.y != null);
    if (P.length < 2) { el.innerHTML = '<p class="muted small">För få pass för att rita.</p>'; return; }
    const xs = P.map(p => p.x), ys = P.map(p => p.y);
    const xk = ticks(Math.min(...xs), Math.max(...xs), 5), yk = ticks(Math.min(...ys), Math.max(...ys), 4);
    const x0 = Math.min(xk[0], ...xs), x1 = Math.max(xk[xk.length - 1], ...xs), y0 = Math.min(yk[0], ...ys), y1 = Math.max(yk[yk.length - 1], ...ys);
    const x = v => f.p.l + f.iw * (v - x0) / (x1 - x0 || 1), y = v => f.p.t + f.ih * (o.invertY ? (v - y0) / (y1 - y0 || 1) : 1 - (v - y0) / (y1 - y0 || 1));
    let g = grid(f, yk, y, o.yfmt) + xk.map(v => `<text x="${x(v)}" y="${f.h - 16}" text-anchor="middle" class="ax">${e(o.xfmt ? o.xfmt(v) : num(v))}</text>`).join("");
    g += `<text x="${f.p.l + f.iw / 2}" y="${f.h - 2}" text-anchor="middle" class="ax">${e(o.xlab || "")}</text>`;
    if (o.trend) {
      const s = P.slice().sort((a, b) => a.x - b.x), pts = [];
      for (let i = 0; i < s.length; i++) { const w = s.slice(Math.max(0, i - 3), i + 4).map(p => p.y).sort((a, b) => a - b); pts.push([x(s[i].x), y(w[Math.floor(w.length / 2)])]); }
      g += `<polyline points="${pts.map(p => p.join(",")).join(" ")}" fill="none" stroke="${INK}" stroke-width="2" opacity=".55" stroke-linejoin="round"/>`;
    }
    g += P.map(p => `<circle class="hit" data-tip="${e(p.tip)}" cx="${x(p.x)}" cy="${y(p.y)}" r="5" fill="${p.color}" stroke="${SURF}" stroke-width="2"/>`).join("");
    el.innerHTML = svg(f, g, o.label || "Punktdiagram med " + o.points.length + " pass") + legend(o.legend || []);
  }

  /* Rutnät: mörkare = fler. */
  function heat(el, o) {
    const max = Math.max(1, ...o.grid.flat());
    el.innerHTML = `<div class="heat" style="grid-template-columns:54px repeat(${o.cols.length},1fr)"><span></span>${o.cols.map(c => `<b>${e(c)}</b>`).join("")}` +
      o.rows.map((r, i) => `<b class="r">${e(r)}</b>` + o.grid[i].map((v, j) => `<i data-tip="${e(o.cols[j] + " " + r + ": " + v + " pass")}" style="background:${v ? `rgba(91,239,168,${0.1 + 0.7 * v / max})` : "rgba(255,255,255,.03)"};color:${v / max > 0.55 ? "#04130B" : INK}">${v || ""}</i>`).join("")).join("") + "</div>";
  }

  /* Liggande staplar med värde i änden. items: [{name,value,color}] */
  function hbar(el, items, fmt) {
    const max = Math.max(1, ...items.map(i => i.value));
    el.innerHTML = `<div class="hbar">${items.map(i => `<span>${e(i.name)}</span><div><i style="width:${Math.max(2, 100 * i.value / max)}%;background:${i.color || SPORT.run}"></i></div><b>${e(fmt ? fmt(i.value) : i.value)}</b>`).join("")}</div>`;
  }

  /* Passprofil: block med bredd efter tid och höjd efter zon. */
  function profile(blocks, h) {
    if (!blocks || !blocks.length) return "";
    h = h || 64;
    const tot = blocks.reduce((a, b) => a + b.m, 0), W = 600, gap = 2;
    let x = 0, g = "";
    blocks.forEach(b => {
      const w = Math.max(3, (W - gap * (blocks.length - 1)) * b.m / tot), bh = h * (0.28 + 0.18 * (b.z - 1));
      g += `<rect class="hit" data-tip="${e(b.l + ", " + num(b.m) + " min, zon " + b.z)}" x="${x}" y="${h - bh}" width="${w}" height="${bh}" rx="3" fill="${ZONE[b.z - 1]}"/>`;
      x += w + gap;
    });
    return `<svg class="profile" viewBox="0 0 ${W} ${h}" preserveAspectRatio="none" width="100%" height="${h}" role="img" aria-label="Passets upplägg">${g}</svg>`;
  }

  /* Fördelning i en rad: delar med etiketter under. */
  function split(mins, colors, names) {
    const tot = mins.reduce((a, b) => a + b, 0);
    if (!tot) return "";
    return `<div class="split">${mins.map((m, i) => m > 0 ? `<i data-tip="${e(names[i] + ": " + num(m) + " min (" + Math.round(100 * m / tot) + " %)")}" style="flex:${m};background:${colors[i]}"></i>` : "").join("")}</div>`;
  }

  function spark(vals, color, w, h) {
    const v = vals.filter(x => x != null); if (v.length < 2) return "";
    w = w || 120; h = h || 32;
    const lo = Math.min(...v), hi = Math.max(...v), pts = v.map((y, i) => [w * i / (v.length - 1), 3 + (h - 6) * (1 - (y - lo) / (hi - lo || 1))]);
    return `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true"><polyline points="${pts.map(p => p.join(",")).join(" ")}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/><circle cx="${pts[pts.length - 1][0] - 1}" cy="${pts[pts.length - 1][1]}" r="3" fill="${color}"/></svg>`;
  }

  // gemensam ruta för värden vid hovring och tryck
  const tip = document.createElement("div"); tip.id = "tip"; tip.setAttribute("role", "tooltip");
  document.addEventListener("DOMContentLoaded", () => document.body.appendChild(tip));
  function show(ev) {
    const t = ev.target.closest && ev.target.closest("[data-tip]");
    if (!t) { tip.classList.remove("on"); return; }
    tip.textContent = t.dataset.tip; tip.classList.add("on");
    const pt = ev.touches ? ev.touches[0] : ev, r = tip.getBoundingClientRect();
    tip.style.left = Math.max(8, Math.min(window.innerWidth - r.width - 8, pt.clientX - r.width / 2)) + "px";
    tip.style.top = Math.max(8, pt.clientY - r.height - 14) + "px";
  }
  document.addEventListener("mousemove", show); document.addEventListener("touchstart", show, { passive: true });
  document.addEventListener("scroll", () => tip.classList.remove("on"), true);

  return { SPORT, ZONE, LEVEL, INK, MUTED, ACCENT, bars, line, scatter, heat, hbar, profile, split, spark, num };
})();
