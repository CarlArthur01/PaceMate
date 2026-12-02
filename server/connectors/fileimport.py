"""Filimport: FIT, GPX, TCX och zip med sådana filer. Fungerar för alla klockmärken."""
import datetime as dt
import hashlib
import io
import math
import xml.etree.ElementTree as ET
import zipfile

from .. import analysis, fit, streams


def _iso(s):
    s = s.strip().replace("Z", "+00:00")
    if "." in s:                      # Python 3.9 klarar inte alla decimalantal
        head, rest = s.split(".", 1)
        tz = ""
        for sep in ("+", "-"):
            if sep in rest:
                tz = sep + rest.split(sep, 1)[1]
                break
        s = head + tz
    d = dt.datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.timestamp()


def _tag(el):
    return el.tag.rsplit("}", 1)[-1]


def parse_gpx(data):
    root = ET.fromstring(data)
    pts, hrs, sport = [], [], "other"
    for el in root.iter():
        t = _tag(el)
        if t == "type" and el.text:
            sport = el.text
        elif t == "trkpt":
            tm = next((c.text for c in el.iter() if _tag(c) == "time"), None)
            if tm:
                pts.append((float(el.get("lat")), float(el.get("lon")), _iso(tm)))
            h = next((c.text for c in el.iter() if _tag(c) == "hr"), None)
            if h:
                hrs.append(float(h))
    if len(pts) < 2:
        return []
    dist = 0.0
    for (a, b, _), (c, d, _) in zip(pts, pts[1:]):
        p1, p2 = math.radians(a), math.radians(c)
        x = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
        dist += 2 * 6371000 * math.asin(math.sqrt(x))
    return [{"sport": sport, "start_utc": pts[0][2], "duration_s": pts[-1][2] - pts[0][2], "distance_m": dist,
             "avg_hr": round(sum(hrs) / len(hrs)) if hrs else None, "max_hr": max(hrs) if hrs else None,
             "elev_m": None, "avg_power": None}]


def parse_tcx(data):
    root = ET.fromstring(data)
    out = []
    for act in (e for e in root.iter() if _tag(e) == "Activity"):
        dur = dist = 0.0
        start, hrs, mx = None, [], []
        for lap in (e for e in act if _tag(e) == "Lap"):
            start = start or _iso(lap.get("StartTime"))
            lt = 0.0
            for c in lap:
                t = _tag(c)
                if t == "TotalTimeSeconds":
                    lt = float(c.text)
                    dur += lt
                elif t == "DistanceMeters":
                    dist += float(c.text)
                elif t == "AverageHeartRateBpm":
                    hrs.append((float(c[0].text), lt))
                elif t == "MaximumHeartRateBpm":
                    mx.append(float(c[0].text))
        if start and dur:
            w = sum(t for _, t in hrs)
            out.append({"sport": act.get("Sport") or "other", "start_utc": start, "duration_s": dur, "distance_m": dist or None,
                        "avg_hr": round(sum(h * t for h, t in hrs) / w) if w else None, "max_hr": max(mx) if mx else None,
                        "elev_m": None, "avg_power": None})
    return out


def import_bytes(uid, filename, data):
    """Returnerar (antal nya pass, antal lästa pass)."""
    name = filename.lower()
    if name.endswith(".zip") or data[:2] == b"PK":
        new = seen = 0
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                if n.lower().endswith((".fit", ".gpx", ".tcx")):
                    a, b = import_bytes(uid, n, z.read(n))
                    new, seen = new + a, seen + b
        return new, seen
    is_fit = name.endswith(".fit") or data[8:12] == b".FIT"
    if is_fit:
        items = fit.parse(data)
    elif name.endswith(".gpx"):
        items = parse_gpx(data)
    elif name.endswith(".tcx"):
        items = parse_tcx(data)
    else:
        raise ValueError("Filtypen stöds inte. Använd .fit, .gpx, .tcx eller .zip.")
    new = 0
    for i, it in enumerate(items):
        sid = hashlib.sha1(data).hexdigest()[:16] + "-%d" % i
        aid = analysis.add_activity(uid, "fil", sid, it["sport"], None, it["start_utc"], it["duration_s"], it["distance_m"],
                                    it["avg_hr"], it["max_hr"], it["elev_m"], it["avg_power"], {"file": filename}, hr_hist=it.get("hr_hist"))
        if aid:
            new += 1
            if is_fit and len(items) == 1:      # sekunddata och varv från filen
                try:
                    streams.store(uid, aid, data)
                except Exception:
                    pass                        # passet finns ändå, bara utan detaljer
    return new, len(items)
