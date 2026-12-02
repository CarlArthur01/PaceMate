# Arkitekturplan (v1, 2026-11-14)

## Beslut hittills
- Form: responsiv webbapp som också fungerar på dator och kan installeras på mobilen (PWA).
- Drift: lokalt på Mac först, med konton och datamodell förberedda för moln och fler användare.
- Agent: går på Claude-abonnemanget via Claude Code på datorn, händelsestyrd för låg förbrukning.

## Datakällor
Alla källor byggs som kopplingar bakom samma gränssnitt och normaliseras till en gemensam modell
(pass, tidsserier, dagliga hälsovärden). Ny källa = ny koppling, inget annat ändras.

| Källa | Väg | Status |
|---|---|---|
| Garmin | Garmin Connect personlig API-nyckel (egen data, hämtning på begäran, pass som JSON och FIT, hälsodata som JSON). Nyckeln hämtas inloggad på Garmin Connect, ingen ansökan. | Lanserad okt 2026. Oklart: historik, exakt vilka hälsofält (HRV, sömn), och VO2max kan saknas i API-filerna. |
| Wahoo | Wahoo Cloud API, OAuth 2.0, pass och FIT-filer, webhook vid nytt pass. Kräver registrerad utvecklarapp, sandlåda först. | Öppet. |
| FIT/GPX/TCX-import | Dra in fil manuellt. | Fungerar för alla märken och som reserv. |
| Senare | Polar, Suunto, Coros, Strava, Apple Health, Oura m.fl. | För flera Garmin-användare krävs Garmins företagsnivå (push, ingen historik, granskning). |

Dubbletter (samma pass från Garmin och Wahoo) slås ihop på starttid och längd.

## Planeringsmotor
1. Regelmotor i kod (deterministisk): zoner, veckostruktur, 110 %-spärren, nedtrappning, väderregler,
   placering av styrka mot hårda pass. Reglerna kommer från `traningsvetenskap.md`.
2. Agenten justerar inom reglernas ramar och förklarar varför.

## Agent med låg förbrukning
- Anropas bara vid: nytt pass synkat, fråga eller känning från användaren, veckoplanering (en gång/vecka).
- Får en komprimerad kontext: profil, mål, senaste 4 veckornas sammanfattning, aktuell plan, relevanta
  regler, och en rad per pass om innehållet (intervaller, pulsfall, pulsdrift).
- Djupdykning på begäran: coachen svarar `{"need": [{"pass": id}]}` och får då varv, analys per arbetsdel och
  en översikt per minut i ett nytt anrop, eller med `from_s`/`to_s`/`step_s` tät data för en del av passet.
  Högst två sådana rundor per fråga och högst 300 rader per del. Nya hårda pass får varv och intervaller direkt.
- Alla beräkningar görs i kod före anropet.
- Körs som `claude -p` på datorn. Sedan 15 juni 2026 dras sådana anrop från en separat månadskredit för
  Agent SDK som hör till abonnemanget, inte från den vanliga chattkvoten.
- Agentens minne (känningar, preferenser, beslut) sparas i databasen, inte i modellen.

## Sekunddata (2026-11-17)
- Vid varje synk laddas FIT-filen ner för nya pass: Garmin `GET /download-service/files/activity/{id}` (ZIP med
  FIT-filen), Wahoo länken `workout_summary.file.url` från `GET /v1/workouts/{id}`. Äldre pass hämtas i bakgrunden.
- Originalfilerna sparas i `data/fit/<pass-id>.fit`. Tidsserier (puls, fart, kadens i steg/min, watt, höjd, position),
  klockans varv och analys per arbetsdel ligger komprimerat i tabellen `activity_streams` (`server/streams.py`).
- Arbetsdelar tas från klockans strukturerade varv (uppvärmning, aktiv, vila, nedvarvning). Saknas sådana letar appen
  efter fartökningar i datan. Per del: fart, puls vid start och slut, tid till nära maxpuls, pulsfall 60 s efter,
  tempovariation och första mot andra halvan. Jämna pass: pulsdrift (fart per pulsslag, andra halvan mot första).
- Pass utan fil markeras och försöks inte igen. Fel försöks igen efter ett dygn. `streams.reingest_all` läser om
  arkivet om analysen ändras, utan nya nedladdningar.
- Strava används inte: deras API-villkor förbjuder att data används i AI-tillämpningar, och Garmin och Wahoo ger
  samma data direkt.

## Teknik (uppdaterat efter bygget)
- Backend: Python med enbart standardbiblioteket (http.server, sqlite3). Inga installationer, startas med ett kommando.
  Alla tabeller har user_id, så inloggning och byte till Postgres berör bara `server/db.py` och `server/app.py`.
- Frontend: en sida i ren HTML, CSS och JavaScript utan byggsteg, installerbar som webbapp.
- Väder: Open-Meteo (ingen nyckel, fungerar för alla orter).
- All hälsodata stannar lokalt tills molndrift väljs.

## Byggt i version 1
Datamodell, filimport (FIT/GPX/TCX/zip), Garmin- och Wahoo-koppling med guider, mönsteranalys, regelmotor med
väder, mål, veckovy, coach med känningar och omplanering, automatisk synk.

## Kvar
Konton och inloggning, molndrift, fler direktkopplingar, diagram med tidsserier i passpanelen, skicka pass till klockan.
