"""Väderprognos från Open-Meteo (ingen nyckel krävs) och säsongsregler för utomhuspass."""
import datetime as dt
import json
import urllib.parse
import urllib.request

from . import db


def _get(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "Pacemate/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def geocode(city):
    d = _get("https://geocoding-api.open-meteo.com/v1/search?count=1&language=sv&name=" + urllib.parse.quote(city))
    res = (d.get("results") or [None])[0]
    if not res:
        return None
    return {"city": res["name"], "lat": res["latitude"], "lon": res["longitude"], "country": res.get("country")}


def wind_chill(temp_c, wind_kmh):
    """Vindavkylningsindex (Environment Canada / NWS). Gäller under 10 °C och vind över ca 5 km/h."""
    if temp_c is None:
        return None
    if temp_c > 10 or (wind_kmh or 0) < 4.8:
        return temp_c
    v = wind_kmh ** 0.16
    return round(13.12 + 0.6215 * temp_c - 11.37 * v + 0.3965 * temp_c * v, 1)


def forecast(lat, lon):
    """Dygnsprognos 14 dagar: {datum: {tmax,tmin,wind,precip,snow}}. Tom dict om nätet inte nås."""
    key = "wx:%.2f,%.2f" % (lat, lon)
    c = db.cache_get(key, 3 * 3600)
    if c is not None:
        return c
    try:
        d = _get("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&forecast_days=14&timezone=auto"
                 "&wind_speed_unit=kmh&daily=temperature_2m_max,temperature_2m_min,wind_speed_10m_max,"
                 "precipitation_sum,snowfall_sum" % (lat, lon))["daily"]
        out = {}
        for i, day in enumerate(d["time"]):
            out[day] = {"tmax": d["temperature_2m_max"][i], "tmin": d["temperature_2m_min"][i],
                        "wind": d["wind_speed_10m_max"][i], "precip": d["precipitation_sum"][i],
                        "snow": d["snowfall_sum"][i]}
        db.cache_put(key, out)
        return out
    except Exception:
        return {}


# Normal dygnsmedeltemperatur per månad används bara när prognos saknas (längre fram än 14 dagar eller offline).
def _season_guess(date, lat):
    m = date.month
    if abs(lat) < 35:
        return {"tmax": 20, "tmin": 12, "wind": 12, "precip": 0, "snow": 0, "guess": True}
    north = lat > 0
    winter = m in (12, 1, 2) if north else m in (6, 7, 8)
    shoulder = m in (11, 3) if north else m in (5, 9)
    cold = 6 if abs(lat) > 55 else 0
    if winter:
        t = (2 - cold, -4 - cold)
    elif shoulder:
        t = (6 - cold / 2, -1 - cold / 2)
    else:
        t = (16, 8)
    return {"tmax": t[0], "tmin": t[1], "wind": 14, "precip": 1, "snow": 0, "guess": True}


def day_conditions(profile, date, fc=None):
    """Bedömer en dag för cykling och löpning ute. date: datetime.date."""
    fc = fc if fc is not None else forecast(profile["lat"], profile["lon"])
    w = fc.get(date.isoformat()) or _season_guess(date, profile["lat"])
    tmid = (w["tmax"] + w["tmin"]) / 2.0 if w["tmax"] is not None and w["tmin"] is not None else w["tmax"]
    tday = w["tmax"] - 1 if w["tmax"] is not None else None       # ungefär när man tränar dagtid
    ride_eff = wind_chill(tday, max(w["wind"] or 0, 0) * 0.5 + 27)   # fartvind ca 27 km/h + halva vinden
    run_eff = wind_chill(tmid, (w["wind"] or 0) * 0.7 + 8)
    icy = (w["snow"] or 0) > 0.5 or (w["tmin"] is not None and w["tmin"] <= 0 and (w["precip"] or 0) > 1)
    ride_ok, ride_why = True, ""
    if ride_eff is not None and ride_eff < profile.get("min_ride_temp_c", 0):
        ride_ok, ride_why = False, "för kallt för cykling ute (känns som %d °C i fartvinden)" % round(ride_eff)
    elif icy:
        ride_ok, ride_why = False, "risk för halka"
    elif (w["precip"] or 0) > 8:
        ride_ok, ride_why = False, "mycket regn"
    run_ok, run_why = True, ""
    if run_eff is not None and run_eff < profile.get("min_run_temp_c", -15):
        run_ok, run_why = False, "mycket kallt (känns som %d °C)" % round(run_eff)
    return {"tmax": w["tmax"], "tmin": w["tmin"], "wind": w["wind"], "precip": w["precip"], "snow": w["snow"],
            "guess": bool(w.get("guess")), "ride_eff": ride_eff, "run_eff": run_eff, "icy": icy,
            "ride_ok": ride_ok, "ride_why": ride_why, "run_ok": run_ok, "run_why": run_why}


def week_conditions(profile, monday):
    fc = forecast(profile["lat"], profile["lon"])
    return [day_conditions(profile, monday + dt.timedelta(days=i), fc) for i in range(7)]
