"use strict";
/* 3D-karta för rutten på passidan. MapLibre GL JS laddas från jsDelivr först när en rutt ska visas.
   Bakgrundskarta: OpenFreeMap (mörk stil, OpenStreetMap-data). Terräng: AWS Terrain Tiles (Terrarium-PNG).
   Ingen av källorna kräver API-nyckel. Går något av det inte att ladda (ingen uppkoppling, ingen WebGL)
   behåller passidan den platta SVG-rutten. */
const RM = (() => {
  const VER = "5.24.0", CDN = `https://cdn.jsdelivr.net/npm/maplibre-gl@${VER}/dist/maplibre-gl`;
  const SRI = { js: "sha384-5+cfbwT0iiub6VsQAdn6yz16nr6sDiQoHx6tm4O8OVYXHYOxcffFmCJBL0dgdvGp", css: "sha384-uTttxo/aOKbdE5RlD/SPzSDoDmNvGlUYPjONi2MN/b7c9HPSvW07OIuyP7uL6jxK" };
  const STYLE = "https://tiles.openfreemap.org/styles/dark";
  const DEM = { type: "raster-dem", tiles: ["https://elevation-tiles-prod.s3.amazonaws.com/terrarium/{z}/{x}/{y}.png"], encoding: "terrarium", tileSize: 256, maxzoom: 15,
    attribution: '<a href="https://registry.opendata.aws/terrain-tiles/" target="_blank" rel="noopener">Höjddata: Mapzen, AWS Terrain Tiles</a>' };
  const PITCH = 55, EXAG = 1.5;
  const NIGHT = "#070B09", PANEL = "#0F1714", INK = "#E6EFEA", START = "#5BEFA8";
  const SV = {
    "Map.Title": "Karta över rutten. Piltangenter flyttar, Skift och piltangenter vrider och lutar, plus och minus zoomar.",
    "NavigationControl.ZoomIn": "Zooma in", "NavigationControl.ZoomOut": "Zooma ut", "NavigationControl.ResetBearing": "Vrid tillbaka till norr. Dra för att vrida och luta.",
    "FullscreenControl.Enter": "Visa kartan i helskärm", "FullscreenControl.Exit": "Lämna helskärm",
    "AttributionControl.ToggleAttribution": "Visa källor för kartan", "AttributionControl.MapFeedback": "Rapportera fel i kartan",
    "CooperativeGesturesHandler.WindowsHelpText": "Håll Ctrl och scrolla för att zooma kartan",
    "CooperativeGesturesHandler.MacHelpText": "Håll ⌘ och scrolla för att zooma kartan",
    "CooperativeGesturesHandler.MobileHelpText": "Använd två fingrar för att flytta, vrida och luta kartan",
  };
  const reduce = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  let lib = null, cur = null;

  function webgl() {
    try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch (e) { return false; }
  }
  function load() {
    if (window.maplibregl) return Promise.resolve(window.maplibregl);
    if (lib) return lib;
    lib = new Promise((ok, no) => {
      if (!document.querySelector("link[data-ml]")) {
        const l = document.createElement("link");
        Object.assign(l, { rel: "stylesheet", href: CDN + ".css", integrity: SRI.css, crossOrigin: "anonymous" }); l.dataset.ml = "1";
        document.head.appendChild(l);
      }
      const s = document.createElement("script");
      Object.assign(s, { src: CDN + ".js", integrity: SRI.js, crossOrigin: "anonymous", async: true });
      s.onload = () => window.maplibregl ? ok(window.maplibregl) : no(new Error("Kartbiblioteket saknas"));
      s.onerror = () => { lib = null; s.remove(); no(new Error("Kartbiblioteket gick inte att hämta")); };
      document.head.appendChild(s);
    });
    return lib;
  }

  // Egen knappgrupp: 3D av/på och tillbaka till hela rutten.
  function controls(map, fit) {
    const g = document.createElement("div"); g.className = "maplibregl-ctrl maplibregl-ctrl-group pv-mapctl";
    g.innerHTML = `<button type="button" class="pv-m3d" aria-pressed="true" title="Visa kartan platt">3D</button><button type="button" class="pv-mfit" title="Visa hela rutten" aria-label="Visa hela rutten"><svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3.5 15.5c3.5 0 2.5-11 6.5-11s3 11 6.5 11"/><circle cx="3.5" cy="15.5" r="1.6"/><circle cx="16.5" cy="15.5" r="1.6"/></svg></button>`;
    const b3 = g.querySelector(".pv-m3d");
    b3.onclick = () => {
      const on = !map.getTerrain();
      map.setTerrain(on ? { source: "pv-dem", exaggeration: EXAG } : null);
      if (map.getLayer("pv-hill")) map.setLayoutProperty("pv-hill", "visibility", on ? "visible" : "none");
      fit(on ? PITCH : 0, reduce() ? 0 : 600);
      b3.setAttribute("aria-pressed", on); b3.title = on ? "Visa kartan platt" : "Visa kartan i 3D";
    };
    g.querySelector(".pv-mfit").onclick = () => fit(map.getTerrain() ? PITCH : 0, reduce() ? 0 : 700);
    return { onAdd: () => g, onRemove: () => g.remove() };
  }

  const fc = f => ({ type: "FeatureCollection", features: f });
  const line = c => ({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: c } });
  const pt = (c, p) => ({ type: "Feature", properties: p || {}, geometry: { type: "Point", coordinates: c } });

  /* Visar kartan i box. r = { segs: [{ color, coords: [[lon, lat], ...] }], start, end, bounds: [[w, s], [e, n]] }.
     Returnerar ett löfte om { sel(coords|null), dot(lonlat|null), remove() } när kartan har ritats. */
  function mount(box, r) {
    if (!webgl()) return Promise.reject(new Error("Webbläsaren saknar WebGL"));
    if (cur) { cur.remove(); cur = null; }
    return load().then(ml => new Promise((ok, no) => {
      const el = document.createElement("div"); el.className = "pv-map"; box.appendChild(el);
      const pad = () => { const w = el.clientWidth; return w < 500 ? { top: 60, bottom: 40, left: 36, right: 64 } : { top: 70, bottom: 50, left: 70, right: 80 }; };
      let map;
      try {
        map = new ml.Map({ container: el, style: STYLE, bounds: r.bounds, fitBoundsOptions: { padding: 30 }, maxPitch: 80, cooperativeGestures: true,
          attributionControl: { compact: true }, locale: SV, fadeDuration: 0, maplibreLogo: false });
      } catch (e) { el.remove(); no(e); return; }
      // fitBounds räknar som om kartan vore platt, så en lutad karta hamnar för långt ut. Mät rutten på skärmen och rätta.
      const all = r.segs.flatMap(x => x.coords), sample = all.filter((_, i) => i % Math.max(1, Math.floor(all.length / 300)) === 0);
      const frame = pitch => {
        const p = pad(), W = el.clientWidth, H = el.clientHeight, bearing = pitch ? map.getBearing() : 0;
        const was = { center: map.getCenter(), zoom: map.getZoom(), pitch: map.getPitch(), bearing: map.getBearing() };
        map.jumpTo(Object.assign(map.cameraForBounds(r.bounds, { padding: p, bearing }) || {}, { pitch, bearing }));
        for (let k = 0; k < 3; k++) {
          let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
          sample.forEach(c => { const q = map.project(c); x0 = Math.min(x0, q.x); x1 = Math.max(x1, q.x); y0 = Math.min(y0, q.y); y1 = Math.max(y1, q.y); });
          const iw = W - p.left - p.right, ih = H - p.top - p.bottom, f = Math.min(iw / Math.max(1, x1 - x0), ih / Math.max(1, y1 - y0));
          const dx = (x0 + x1) / 2 - (p.left + iw / 2), dy = (y0 + y1) / 2 - (p.top + ih / 2);
          map.jumpTo({ center: map.unproject([W / 2 + dx, H / 2 + dy]), zoom: Math.min(17, map.getZoom() + Math.max(-2, Math.min(2, Math.log2(f)))) });
        }
        const cam = { center: map.getCenter(), zoom: map.getZoom(), pitch, bearing };
        map.jumpTo(was);
        return cam;
      };
      const fit = (pitch, duration) => map.easeTo(Object.assign(frame(pitch), { duration }));
      let done = false;
      const fail = e => { if (done) return; done = true; map.remove(); el.remove(); no(e); };
      // Ge upp bara om kartstilen inte har kommit efter 20 s med sidan synlig. En flik i bakgrunden ritar inte, så där väntar vi.
      let waited = 0, timer;
      const check = () => {
        if (done || map.isStyleLoaded()) return;
        if (!document.hidden) waited += 2000;
        if (waited >= 20000) fail(new Error("Kartan laddades inte")); else timer = setTimeout(check, 2000);
      };
      timer = setTimeout(check, 2000);
      map.on("error", e => { if (!done && e && e.error && /style/i.test(String(e.error.message || ""))) fail(e.error); });
      map.on("styleimagemissing", e => { if (!map.hasImage(e.id)) map.addImage(e.id, { width: 1, height: 1, data: new Uint8Array(4) }); });   // stilens skogsmönster saknas i dess sprite
      map.on("load", () => {
        clearTimeout(timer);
        const first = (map.getStyle().layers.find(l => l.id === "waterway") || {}).id;
        map.addSource("pv-dem", DEM);
        map.addSource("pv-hs", Object.assign({}, DEM, { attribution: undefined }));
        map.addLayer({ id: "pv-hill", type: "hillshade", source: "pv-hs", paint: { "hillshade-exaggeration": 0.85, "hillshade-shadow-color": "#000000", "hillshade-highlight-color": "#6E9384", "hillshade-accent-color": "#0B120F" } }, first);
        map.setTerrain({ source: "pv-dem", exaggeration: EXAG });
        map.setSky({ "sky-color": NIGHT, "horizon-color": "#13201B", "fog-color": PANEL, "sky-horizon-blend": 0.6, "horizon-fog-blend": 0.7, "fog-ground-blend": 0.85, "atmosphere-blend": 0 });
        if (map.getLayer("background")) map.setPaintProperty("background", "background-color", NIGHT);
        map.addSource("pv-sel", { type: "geojson", data: fc([]) });
        map.addSource("pv-route", { type: "geojson", data: fc(r.segs.map(s => Object.assign(line(s.coords), { properties: { c: s.color } }))) });
        map.addSource("pv-pts", { type: "geojson", data: fc([pt(r.end, { k: "end" }), pt(r.start, { k: "start" })]) });
        map.addSource("pv-dot", { type: "geojson", data: fc([]) });
        const round = { "line-cap": "round", "line-join": "round" };
        map.addLayer({ id: "pv-sel", type: "line", source: "pv-sel", layout: round, paint: { "line-color": INK, "line-width": 11, "line-opacity": 0.85 } });
        map.addLayer({ id: "pv-case", type: "line", source: "pv-route", layout: round, paint: { "line-color": NIGHT, "line-width": 6.5, "line-opacity": 0.9 } });
        map.addLayer({ id: "pv-route", type: "line", source: "pv-route", layout: round, paint: { "line-color": ["get", "c"], "line-width": 4 } });
        map.addLayer({ id: "pv-pts", type: "circle", source: "pv-pts", paint: { "circle-radius": 6.5, "circle-color": ["match", ["get", "k"], "start", START, PANEL], "circle-stroke-color": ["match", ["get", "k"], "start", PANEL, INK], "circle-stroke-width": ["match", ["get", "k"], "start", 2, 2.5], "circle-pitch-alignment": "map" } });
        map.addLayer({ id: "pv-dot", type: "circle", source: "pv-dot", paint: { "circle-radius": 7, "circle-color": INK, "circle-stroke-color": PANEL, "circle-stroke-width": 2.5 } });
        map.addControl(new ml.NavigationControl({ visualizePitch: true, showZoom: !matchMedia("(pointer: coarse)").matches }), "top-right");   // på pekskärm zoomar man med två fingrar
        map.addControl(controls(map, fit), "top-right");
        map.addControl(new ml.FullscreenControl({ container: el }), "top-right");
        fit(PITCH, 0);
        const ready = () => {                          // visa kartan när rutornas första omgång är klar, eller efter högst 3 s
          if (done) return; done = true; clearTimeout(slow);
          fit(map.getPitch(), 0);                       // terrängen kan ha flyttat rutten när höjddatan kom
          const at = el.querySelector(".maplibregl-ctrl-attrib.maplibregl-compact"); if (at) { at.removeAttribute("open"); at.classList.remove("maplibregl-compact-show"); }   // källorna fälls ut med i-knappen
          const api = {
            sel: c => { const s = map.getSource("pv-sel"); if (s) s.setData(fc(c && c.length > 1 ? [line(c)] : [])); },
            dot: c => { const s = map.getSource("pv-dot"); if (s) s.setData(fc(c ? [pt(c)] : [])); },
            remove: () => { map.remove(); el.remove(); if (cur === api) cur = null; },
          };
          cur = api; ok(api);
        };
        const slow = setTimeout(ready, 3000);
        map.once("idle", ready);
      });
    }));
  }
  // Lämnar man passidan försvinner kartans element. Släpp då WebGL-kontexten också.
  addEventListener("hashchange", () => setTimeout(() => { if (cur && !document.querySelector(".pv-map")) cur.remove(); }, 0));
  return { mount };
})();
