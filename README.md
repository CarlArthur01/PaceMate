# Pacemate

Träningsplattform som läser in dina pass, lär sig hur du tränar och lägger ett veckoschema för löpning,
cykling och styrka. Körs lokalt på din dator. Inga installationer utöver Python 3.9 eller nyare.

## Starta

Dubbelklicka på `start.command`, eller kör i Terminal:

    cd sökväg/till/pacemate
    python3 -m server

Appen öppnas på http://localhost:8765. Den fungerar i webbläsaren på datorn och går att lägga till på
hemskärmen. All data ligger i `data/pt.sqlite` på din dator.

## Kom igång

1. **Inställningar, Datakällor.** Följ guiden för Garmin (personlig API-nyckel) och Wahoo. Andra märken: dra in
   FIT-, GPX- eller TCX-filer.
2. **Mål.** Lägg in ditt lopp, datum och gärna måltid. Vill du ha startvärden från början: kopiera `data/seed.example.json` till `data/seed.json` och ändra innan första start.
3. **Vecka.** Schemat byggs om automatiskt när nya pass, känningar eller ändrade inställningar kommer in.
4. **Coach.** Skriv frågor eller känningar. Kräver Claude Code installerat och inloggat på datorn.

## Så anpassas schemat

- Dina vanliga träningsdagar, vilodagar, passlängder och veckovolym läses av från de senaste 8 veckorna.
- Inget löppass planeras mer än 10 % längre än ditt längsta de senaste 30 dagarna.
- Fas (grund, uppbyggnad, loppspecifik, formtoppning) räknas baklänges från huvudmålet.
- Väderprognos per dag: för kallt eller halt för cykling ger inomhuskondition i stället.
- Låg HRV, kort sömn och känningar tar bort eller byter hårda pass.
- Under varje vecka står varför den ser ut som den gör.

Reglerna och deras källor finns i `docs/traningsvetenskap.md`.

## Coachen och förbrukning

Coachen körs som `claude -p` med ditt Claude-abonnemang. Den anropas bara när du skriver till den och, om
du vill, en gång när nya pass synkats. Modell och automatisk synk ställs in under Inställningar.

## Passdetaljer

Vid varje synk hämtas passets FIT-fil från Garmin eller Wahoo, utan att du behöver göra något. Appen sparar då varje
datapunkt (puls, fart, kadens, höjd) och klockans varv, och räknar ut hur varje intervall gick: fart, hur pulsen steg,
hur mycket den föll efteråt och om farten höll. Äldre pass hämtas i bakgrunden efter första synken. Coachen ser en
kort rad per pass och kan be om alla detaljer, ner till sekundnivå, när du frågar om ett pass. Filerna ligger i
`data/fit/`. FIT-filer du drar in för hand får samma analys.

Tryck på ett pass för att öppna passidan. Där finns synkade grafer för fart, puls (med dina zoner), kadens, effekt och
höjd. Dra i en graf för att markera en del och se statistik för just den, eller zooma in. Under graferna finns
intervallerna med puls och pulsfall per intervall, pulsåterhämtningen efter varje intervall, tid i zoner, pulsdrift
på jämna pass, rutten färgad efter puls och klockans varv.

## Använda från mobilen

Servern lyssnar bara på den egna datorn. För att nå den från mobilen på samma wifi:

    PT_HOST=0.0.0.0 python3 -m server

och öppna `http://<datorns-ip>:8765` i mobilen. Det finns ingen inloggning ännu, så gör bara detta på ett
nätverk du litar på.

## Testa

    python3 -m tests.test_core
    python3 -m tests.test_streams

## Struktur

    server/app.py          webbserver och API
    server/planner.py      regelmotorn som bygger veckan
    server/sessions.py     passbibliotek för löpning och cykling, med progression
    server/exercises.py    övningsbibliotek och periodiserat styrkeprogram
    server/fitness.py      tröskelfart, tröskelpuls, zoner och farter
    server/insights.py     dataserier till diagram, insikter, dagsläge
    server/analysis.py     inläsning av pass och mönsteranalys
    server/agent.py        coachen
    server/streams.py      sekunddata, varv och analys per intervall
    server/weather.py      väder och säsongsregler
    server/connectors/     Garmin, Wahoo, filimport. Ny källa = ny fil här
    web/app.js             grund, coach, mål, inställningar
    web/ui.js              Idag, Vecka, Analys, Pass och passpanelen
    web/charts.js          diagram
    web/passview.js        passidan med grafer över hela passet
    data/seed.json         startvärden vid första körningen

## Låt Pacemate gå hela tiden

- Dubbelklicka **installera-autostart.command** en gång. Pacemate startar då i bakgrunden varje gång du loggar in (kör filen igen för att stänga av). Låt fönstret vara minimerat.
- Datorn hålls vaken när den sitter i laddaren, men får somna på batteri.
- Telefonen sparar dagens pass, den här och nästa veckas schema och alla passdetaljer. När datorn sover visas det sparade, och vikter och "gjort" köas och skickas när datorn svarar igen.
