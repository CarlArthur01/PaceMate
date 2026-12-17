"""FIT-läsare utan beroenden.

parse(data)       lista av pass (sammanfattningar), som används vid filimport.
parse_full(data)  alla datapunkter (record), varv (lap) och sessioner, för djupanalys av passet.
"""
import struct

FIT_EPOCH = 631065600  # 1989-12-31 00:00:00 UTC
SPORTS = {0: "other", 1: "run", 2: "ride", 4: "other", 5: "other", 10: "strength", 11: "other", 17: "other",
          20: "strength", 21: "ride", 62: "strength"}
# basetyp (nedre 5 bitar) -> (structformat, storlek, ogiltigt värde)
BASE = {0: ("B", 1, 0xFF), 1: ("b", 1, 0x7F), 2: ("B", 1, 0xFF), 3: ("h", 2, 0x7FFF), 4: ("H", 2, 0xFFFF),
        5: ("i", 4, 0x7FFFFFFF), 6: ("I", 4, 0xFFFFFFFF), 10: ("B", 1, 0), 11: ("H", 2, 0), 12: ("I", 4, 0),
        8: ("f", 4, None), 9: ("d", 8, None), 13: ("B", 1, 0xFF), 14: ("q", 8, None), 15: ("Q", 8, None), 16: ("Q", 8, 0)}
SESSION, LAP, RECORD, SET = 18, 19, 20, 225
KEEP = (SESSION, LAP, RECORD, SET)
SEMI = 180.0 / 2 ** 31            # semicirklar -> grader


def _messages(data):
    """Ger (globalt meddelandenummer, {fältnummer: värde}) för session, varv och datapunkter.
    Tidsstämplar följs genom hela filen så att komprimerade tidsstämplar blir rätt."""
    if len(data) < 14 or data[8:12] != b".FIT":
        raise ValueError("Inte en FIT-fil")
    hsize = data[0]
    dsize = struct.unpack_from("<I", data, 4)[0]
    pos, end = hsize, min(len(data), hsize + dsize)
    defs = {}
    last_ts = None
    try:
        while pos < end:
            hdr = data[pos]
            pos += 1
            comp = bool(hdr & 0x80)
            if comp:                         # komprimerad tidsstämpel: 5 bitar offset
                local, offset, is_def = (hdr >> 5) & 0x3, hdr & 0x1F, False
            else:
                local, is_def = hdr & 0x0F, bool(hdr & 0x40)
            if is_def:
                arch = data[pos + 1]
                en = ">" if arch else "<"
                gnum = struct.unpack_from(en + "H", data, pos + 2)[0]
                n = data[pos + 4]
                pos += 5
                fields = []
                for _ in range(n):
                    fields.append((data[pos], data[pos + 1], data[pos + 2] & 0x1F))
                    pos += 3
                dev = 0
                if hdr & 0x20:               # utvecklarfält: hoppas över
                    nd = data[pos]
                    pos += 1
                    for _ in range(nd):
                        dev += data[pos + 1]
                        pos += 3
                defs[local] = (en, gnum, fields, dev)
                continue
            if local not in defs:
                raise ValueError("Trasig FIT-fil (data före definition)")
            en, gnum, fields, dev = defs[local]
            keep = gnum in KEEP
            vals = {}
            for num, size, bt in fields:
                if keep or num == 253:
                    fmt, bsz, inv = BASE.get(bt, (None, size, None))
                    if fmt and (size == bsz or (gnum == SET and size % bsz == 0)):
                        v = struct.unpack_from(en + fmt, data, pos)[0]      # listor: första värdet (klockans bästa gissning)
                        if v == v and (inv is None or v != inv):      # v == v utesluter NaN
                            vals[num] = v
                pos += size
            pos += dev
            if comp and last_ts is not None:
                last_ts = last_ts + ((offset - (last_ts & 0x1F)) & 0x1F)
                vals.setdefault(253, last_ts)
            elif 253 in vals:
                last_ts = vals[253]
            if keep:
                yield gnum, vals
    except (struct.error, IndexError):
        return                               # avklippt fil: använd det som gick att läsa


def _get(d, *keys, scale=1.0, offset=0.0):
    for k in keys:
        if k in d:
            return d[k] / scale - offset
    return None


def parse_full(data):
    """Returnerar {"sessions": [...], "laps": [...], "records": [...]}.
    records: t (unix), hr, cad, v (m/s), dist (m), alt (m), pw (W), lat, lon, temp. Saknade värden utelämnas."""
    sessions, laps, records, sets = [], [], [], []
    for gnum, m in _messages(data):
        if gnum == SET:
            if m.get(5) == 1:                       # 1 = arbetsset, 0 = vila
                sets.append({"category": m.get(7), "reps": m.get(3), "kg": (m[4] / 16.0) if 4 in m else None})
            continue
        if gnum == RECORD:
            if 253 not in m:
                continue
            r = {"t": m[253] + FIT_EPOCH}
            for key, val in (("hr", m.get(3)), ("pw", m.get(7)), ("temp", m.get(13)),
                             ("v", _get(m, 73, 6, scale=1000.0)), ("dist", _get(m, 5, scale=100.0)),
                             ("alt", _get(m, 78, 2, scale=5.0, offset=500.0))):
                if val is not None:
                    r[key] = val
            if 4 in m:
                r["cad"] = m[4] + (m.get(53) or 0) / 128.0
            if 0 in m and 1 in m:
                r["lat"], r["lon"] = m[0] * SEMI, m[1] * SEMI
            records.append(r)
        elif gnum == LAP:
            start = m.get(2) or m.get(253)
            if start is None:
                continue
            laps.append({"start": start + FIT_EPOCH, "end": (m.get(253) or start) + FIT_EPOCH,
                         "elapsed_s": _get(m, 7, scale=1000.0), "timer_s": _get(m, 8, scale=1000.0),
                         "dist": _get(m, 9, scale=100.0), "v": _get(m, 110, 13, scale=1000.0),
                         "v_max": _get(m, 111, 14, scale=1000.0), "hr": m.get(15), "hr_max": m.get(16),
                         "cad": m.get(17), "pw": m.get(19), "intensity": m.get(23), "trigger": m.get(24),
                         "step": m.get(71)})
        elif gnum == SESSION:
            sessions.append(m)
    return {"sessions": sessions, "laps": laps, "records": records, "sets": sets}


# Garmins övningskategorier (FIT exercise_category) grupperade efter kroppsdel
LEG_CATS = {1, 8, 10, 12, 15, 17, 20, 28}           # vadpress, marklyft, höftlyft, kettlebellsving, lårcurl, utfall, hopp, knäböj
PUSH_CATS = {0, 9, 14, 22, 24, 30}                  # bänk, flyes, sidolyft, armhävning, axelpress, triceps
PULL_CATS = {7, 21, 23, 25, 26}                     # curl, chins, rodd, axelstabilitet (face pull), shrugs
UPPER_CATS = PUSH_CATS | PULL_CATS
CORE_CATS = {4, 5, 6, 11, 13, 16, 19, 27}


def strength_split(sets):
    """{"legs", "upper", "core", "kind"} från klockans övningsigenkänning. kind är legs, upper eller None (oklart)."""
    n = {"legs": 0, "upper": 0, "core": 0, "push": 0, "pull": 0}
    for s in sets:
        c = s.get("category")
        if c in LEG_CATS:
            n["legs"] += 1
        elif c in UPPER_CATS:
            n["upper"] += 1
            n["push" if c in PUSH_CATS else "pull"] += 1
        elif c in CORE_CATS:
            n["core"] += 1
    total = n["legs"] + n["upper"] + n["core"]
    # Grupper med minst 3 set eller en fjärdedel av de igenkända seten räknas som tränade.
    n["groups"] = [g for g in ("legs", "push", "pull", "core") if n[g] >= 3 or (total and n[g] >= 0.25 * total and n[g] >= 2)]
    known = n["legs"] + n["upper"]
    n["kind"] = None
    if known >= 4:
        n["kind"] = "legs" if n["legs"] >= 4 and n["legs"] >= 0.6 * n["upper"] else "upper" if n["upper"] > n["legs"] * 2 else None
    return n


def parse(data):
    """Returnerar lista av pass: dict(sport,start_utc,duration_s,distance_m,avg_hr,max_hr,elev_m,avg_power)."""
    P = parse_full(data)
    records = P["records"]
    out = []
    for s in P["sessions"]:
        start = s.get(2) or s.get(253)
        dur = (s.get(8) or s.get(7) or 0) / 1000.0
        if not start or not dur:
            continue
        out.append({"sport": SPORTS.get(s.get(5), "other"), "start_utc": start + FIT_EPOCH, "duration_s": dur,
                    "distance_m": s[9] / 100.0 if 9 in s else None, "avg_hr": s.get(16), "max_hr": s.get(17),
                    "elev_m": s.get(22), "avg_power": s.get(20)})
    hist, prev_t = {}, None                    # sekunder per pulsvärde, för tid i zoner
    for r in records:
        t = r["t"]
        if "hr" in r:
            step = min(10, t - prev_t) if prev_t is not None and t > prev_t else 1
            hist[r["hr"]] = hist.get(r["hr"], 0) + step
        prev_t = t
    if len(out) == 1 and sum(hist.values()) > 120:
        out[0]["hr_hist"] = hist
    if not out and len(records) > 10:
        hr = [r["hr"] for r in records if "hr" in r]
        dist = [r["dist"] for r in records if "dist" in r]
        out.append({"sport": "other", "start_utc": records[0]["t"], "duration_s": float(records[-1]["t"] - records[0]["t"]),
                    "distance_m": dist[-1] if dist else None,
                    "avg_hr": round(sum(hr) / len(hr)) if hr else None, "max_hr": max(hr) if hr else None,
                    "elev_m": None, "avg_power": None})
    return out


def sport_of(P):
    """Sporten enligt första sessionen i en parse_full-tolkning."""
    for s in P["sessions"]:
        if s.get(5) is not None:
            return SPORTS.get(s[5], "other")
    return None


def encode_session(sport, start_unix, duration_s, distance_m, avg_hr, max_hr):
    """Skriver en liten FIT-fil med en session. Används i tester."""
    body = bytes([0x40, 0, 0]) + struct.pack("<H", 18) + bytes([7])
    for num, size, bt in ((253, 4, 0x86), (2, 4, 0x86), (8, 4, 0x86), (9, 4, 0x86), (5, 1, 0x00), (16, 1, 0x02), (17, 1, 0x02)):
        body += bytes([num, size, bt])
    st = int(start_unix - FIT_EPOCH)
    body += bytes([0x00]) + struct.pack("<IIIIBBB", st + int(duration_s), st, int(duration_s * 1000),
                                        int(distance_m * 100), sport, avg_hr, max_hr)
    head = bytes([12, 0x10]) + struct.pack("<HI", 100, len(body)) + b".FIT"
    return head + body + b"\x00\x00"
