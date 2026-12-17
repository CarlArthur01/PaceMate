# Träningsvetenskaplig kunskapsbas (v1, 2026-11-14)

Den här filen är grunden för appens regelmotor och för agentens råd. Varje regel pekar på en källa.
Underlaget är sammanfattningar och abstracts av metaanalyser, stora kohortstudier och konsensusdokument,
inte fulltextläsning av varje artikel. Regler märkta **(design)** är mina tolkningar, inte direkta forskningsfynd.

## 1. Intensitetsfördelning (löpning och cykling)

- Forskningen om fördelning använder tre områden: under första tröskeln, mellan trösklarna, över andra tröskeln.
  I appen visas de som lugnt, tempo och tröskel, över tröskel. Passen anges i fem pulszoner, se avsnitt 11.
- Polariserad (mest Z1, lite Z2, resten Z3) och pyramidal (Z1 > Z2 > Z3) fördelning ger i genomsnitt lika
  resultat på VO2max och tempoprestation. Motionärer verkar svara något bättre på pyramidal, tävlingsaktiva
  på polariserad. [Rosenblat m.fl. 2025]
- Polariserad träning höjer VO2peak något mer, men är inte bättre på övriga prestationsmått. [Oliveira m.fl. 2024]
- 151 813 maratonlopp från Strava: snabbare löpare har högre total volym och nästan hela skillnaden ligger i
  lugn Z1-löpning. Tiden i Z2 och Z3 är ungefär densamma på alla nivåer. Pyramidal fördelning dominerar.
  Observationsdata, alltså inget orsaksbevis. [Muniz-Pumares m.fl. 2024]

**Regler**
- Standard för motionär med lopp som mål: pyramidal, minst ca 75–80 % av uthållighetstiden i Z1. (design)
- Högst 2 hårda uthållighetspass per vecka vid 5–8 h/vecka. (design)
- Mer volym ska i första hand vara lugn volym.

## 2. Kombinerad styrka och kondition

- Uthållighetsträning hämmar inte styrka eller muskeltillväxt hos otränade och måttligt tränade. Hos tränade
  ses en hämning av benstyrka, och bara när styrka och kondition körs i samma pass. [Petré m.fl. 2021]
- Liten hämning av benstyrka hos män, ingen hos kvinnor. VO2max påverkas inte negativt. [Huiberts m.fl. 2024]
- Äldre metaanalys: störningen beror på konditionsträningens typ, frekvens och längd. [Wilson m.fl. 2012]

**Regler**
- Lägg benstyrka och hård kondition på olika dagar, eller med minst ca 6 h emellan. (design, stöds av Petré)
- Måste de ligga samma dag: det pass som är viktigast för målet först. (design)
- Tung benstyrka inte dagen före nyckelpass i löpning. (design)

## 3. Styrketräning för löpare

- Tung styrka förbättrar löpekonomi och tempoprestation mer än enbart plyometrisk träning. Laster nära max
  ger störst effekt, och program på 10 veckor eller mer ger mer än korta. [Eihara m.fl. 2022]
- Tunga laster (≥80 % 1RM), plyometri och kombinationer förbättrar löpekonomin. Submaximala laster och
  isometrisk träning gör det inte. Plyometri hjälper mest i farter upp till 12 km/h, tung styrka mest i högre
  farter. Kombination gav störst effekt. Studierna använde 1–4 pass/vecka i 6–24 veckor. [Llanos-Lagos m.fl. 2024]

**Regler**
- 2 styrkepass/vecka i uppbyggnad, 1 i tävlingsperiod. (design)
- Benövningar tungt med få repetitioner, kompletterat med hopp/plyometri. Minst 10 veckors sammanhängande block.

## 4. Styrkedos allmänt

- Fler set per vecka ger mer muskeltillväxt och styrka, med avtagande utbyte. Styrkan planar ut tidigare än
  tillväxten. Högre frekvens ger tydligt mer styrka, men knappt mer tillväxt vid samma volym.
  [Pelland m.fl. 2026]

**Regler**
- För den som har uthållighet som huvudmål: måttlig setvolym, hellre fördelad på 2 pass än ett långt. (design)

## 5. Belastning och skaderisk

- 5 205 löpare med Garmin, 18 månader: ett enskilt pass som är mer än 10 % längre än längsta passet de
  senaste 30 dagarna hänger ihop med klart högre överbelastningsrisk (HRR 1,64 vid +10–30 %, 2,28 vid mer än
  dubbelt). Veckoförändring visade inte samma samband. [Frandsen m.fl. 2025]
- Acute:chronic workload ratio saknar belägg som orsaksfaktor, är statistiskt problematisk och bör inte
  styra råd om skaderisk. [Impellizzeri m.fl. 2020a, 2020b, 2021]

**Regler**
- Hård spärr: inget planerat löppass längre än 110 % av längsta löppasset senaste 30 dagarna.
- ACWR visas inte som skadeprognos. Belastningstrender visas bara beskrivande.
- Efter uppehåll räknas spärren från det som faktiskt sprungits, inte från gammal form.

## 6. HRV och dagsform

- HRV-styrd träning ger små, inte statistiskt säkra, fördelar för VO2max och prestation jämfört med fast
  schema. Tydligare effekt på submaximala mått och färre som inte svarar alls på träningen.
  [Manresa-Rocamora m.fl. 2021; Düking m.fl. 2021]

**Regler**
- HRV används för att flytta hårda pass, inte för att bestämma hela schemat. (design)
- Trend över rullande 7 dagar mot personlig baslinje, aldrig ett enstaka morgonvärde. (design)
- Subjektiva signaler (känningar, sömn, stress) väger minst lika tungt som HRV. (design)

## 7. Formtoppning inför lopp

- Bäst effekt: upp till 21 dagar, volymen ned 41–60 % stegvis, intensitet och antal pass behålls.
  Hårdare träning före nedtrappningen förstärker effekten. [Wang m.fl. 2023; Bosquet m.fl. 2007]

**Regler**
- 1 vecka (≤10 km), 2 veckor (halvmara), 2–3 veckor (mara). (design inom ramen ≤21 dagar)
- Kapa volym, behåll fart.

## 8. Cykling som komplement till löpning

- Cykling kan ersätta en del av löpvolymen och behålla syreupptag och prestation på kort sikt, men ger inte
  löpspecifika anpassningar. Studierna är små och korta. [Paquette m.fl. 2018 m.fl.]

**Regler**
- Cykel ersätter i första hand lugna löppass, inte nyckelpass. (design)
- Vid känningar i löpning: byt löppass mot cykel i samma intensitetszon. (design)

## 9. Sömn

- Sömnbrist försämrar prestation. Sambandet mellan dålig sömn och skador hos vuxna idrottare är däremot inte
  säkert belagt. [Dobrosielski m.fl. 2021; Kong m.fl. 2025]

**Regler**
- Kort sömn flera nätter i rad sänker intensiteten på nästa hårda pass, men används inte som skadeprognos. (design)

## 10. Kyla och säsong

- Köldskaderisk bedöms med vindavkylningsindex, som väger ihop temperatur och vind. Aktiviteter med hög
  fartvind ökar risken. Fingrar fryser vid mildare förhållanden än kinder. [Castellani m.fl. 2021, ACSM]

**Regler (design, ska justeras efter användarens egna gränser)**
- Cykling ute: räkna effektiv temperatur med fartvind (ca 25–30 km/h). Avråd under ca 0 °C eller vid halkrisk.
- Löpning ute fungerar långt under noll. Flagga vid effektiv temperatur under ca −15 °C och vid is.
- Utan inomhustrainer: vintercykling ersätts av löpning, styrka eller annan inomhuskondition på gymmet.
- Väder hämtas per ort (SMHI) och schemat anpassas dag för dag.

## 11. Zoner, farter och hur ett pass bedöms

- Var trösklarna ligger i procent av maxpuls skiljer stort mellan personer (övre tröskeln låg mellan 75 och 97 % av
  maxpuls hos 100 testade). Fasta procentsatser av maxpuls styr därför belastningen dåligt. [Iannetta m.fl. 2020]
- Av fyra fälttest var det bara ett 30-minuters maxlopp som stämde med labbmätt tröskel för både fart och puls.
  [McGehee m.fl. 2005, återgivet av the5krunner]
- Fem pulszoner i procent av tröskelpuls för löpning: zon 1 under 85 %, zon 2 85–89 %, zon 3 90–94 %, zon 4 95–99 %,
  zon 5 från 100 %. [Friel]
- Riegels formel (tid växer med distansen upphöjt till 1,06) är väl kalibrerad för motionärer upp till halvmaraton
  men ger för snabba maratontider. [Vickers & Vertosick 2016]
- 4×8 min på ca 90 % av maxpuls gav större förbättring än 4×4 min hårdare och 4×16 min lugnare: något lägre
  intensitet som tillåter mer samlad arbetstid ger mest. [Seiler m.fl. 2013]

**Regler**
- Tröskelfart = farten som hålls i 60 min, räknad från lopp, test eller bästa 5/10 km senaste 10 veckorna.
- Tröskelpuls från test eller egen inmatning, annars skattad från de hårdaste jämna passen. Skattningar märks ut. (design)
- Löppass styrs på fart, puls är tak på lugna pass, ansträngning 1–10 är kontroll. (design)
- Farter i andel av tröskelfart: lugnt 120–133 %, maratonansträngning 107–112 %, tröskel 99–102 %,
  intervaller 91–94 %. (design, nära Daniels tabeller)
- Tröskelpass byggs mot 30–40 min samlad arbetstid i 8–15-minutersblock. Intervaller över tröskel 15–24 min.
- Ett pass bedöms efter klockans analys, tid i zoner och puls mot tröskeln. Snittpuls ensam avgör aldrig:
  intervaller med vila är hårda. (design)
- Kvalitetspass per vecka efter volym: ett plus långpass under 40 km/vecka, två därutöver. (design)
- 30-minuterstest när farterna bara är skattade, högst var åttonde vecka. (design)

## Källor
- Iannetta m.fl. 2020, Med Sci Sports Exerc. https://elmi.hbku.edu.qa/en/publications/a-critical-evaluation-of-current-methods-for-exercise-prescriptio/
- Friel, zoner från tröskelpuls. https://www.220triathlon.com/?p=2068
- the5krunner om tröskeltest. https://the5krunner.com/sports-science/training-zones/
- Vickers & Vertosick 2016, BMC Sports Sci Med Rehabil. https://synapse.mskcc.org/synapse/works/101585
- Seiler m.fl. 2013, Scand J Med Sci Sports. https://pubmed.ncbi.nlm.nih.gov/21812820/

- Rosenblat m.fl. 2025, Sports Med. https://www.fisiologiadelejercicio.com/wp-content/uploads/2025/02/Which-Training-Intensity-Distribution-Intervention-will.pdf
- Oliveira m.fl. 2024, Sports Med. https://link.springer.com/content/pdf/10.1007/s40279-024-02034-z.pdf
- Muniz-Pumares m.fl. 2024, Sports Med. https://openrepository.aut.ac.nz/items/54cba16f-a942-47e5-9e58-05f63c89cf9f
- Petré m.fl. 2021, Sports Med. https://pmc.ncbi.nlm.nih.gov/articles/PMC8053170
- Huiberts m.fl. 2024, Sports Med. https://link.springer.com/content/pdf/10.1007/s40279-023-01943-9.pdf
- Wilson m.fl. 2012, J Strength Cond Res. https://bvbvf1.bib-bvb.de/vufind/PrimoRecord/cdi_proquest_miscellaneous_1027372546
- Eihara m.fl. 2022, Sports Med Open. https://pubmed.ncbi.nlm.nih.gov/36370207/
- Llanos-Lagos m.fl. 2024, Sports Med. https://pmc.ncbi.nlm.nih.gov/articles/PMC11052887
- Pelland m.fl. 2026, Sports Med. https://sponet.de/sponet/Record/4097139?lng=en
- Frandsen m.fl. 2025, Br J Sports Med. https://pmc.ncbi.nlm.nih.gov/articles/PMC12421110
- Impellizzeri m.fl. 2020a, IJSPP. https://opus.lib.uts.edu.au/citation/handle/10453/141898
- Impellizzeri m.fl. 2020b, J Athl Train. https://pmc.ncbi.nlm.nih.gov/articles/PMC7534938
- Impellizzeri m.fl. 2021, Sports Med. https://iris.univr.it/handle/11562/1139126
- Manresa-Rocamora m.fl. 2021, IJERPH. https://www.pubmed.gov/34639599/
- Düking m.fl. 2021, J Sci Med Sport. https://pubmed.ncbi.nlm.nih.gov/34489178/
- Wang m.fl. 2023, PLoS One. https://pubmed.ncbi.nlm.nih.gov/37163550/
- Bosquet m.fl. 2007, Med Sci Sports Exerc. https://pubmed.ncbi.nlm.nih.gov/17762369/
- Paquette m.fl. 2018, J Strength Cond Res. https://pubmed.ncbi.nlm.nih.gov/29194186/
- Dobrosielski m.fl. 2021, Sports Med. https://link.springer.com/article/10.1007/s40279-020-01416-3
- Kong m.fl. 2025, Front Physiol. https://frontiersin.org/journals/physiology/articles/10.3389/fphys.2025.1544286/pdf
- Castellani m.fl. 2021, Curr Sports Med Rep (ACSM). https://discovery.ucl.ac.uk/10138556/1/Montgormery_ACSM_Expert_Consensus%20Accepted%20Final.pdf

## 11. Pulszoner (uppdaterat 2026-11-15)

- Var trösklarna ligger i procent av maxpuls skiljer mellan personer. I en studie av 165 motionslöpare var felet vid
  andra tröskeln några slag med uppmätt maxpuls och större när maxpulsen var skattad. [Nuuttila m.fl. 2025; Meixner m.fl. 2025]
- Zonerna utgår därför från tröskelpulsen (LT2), framtagen i ordningen: test eller egen inmatning, klockans mätning,
  snittpuls under de hårdaste 20 minuterna i tröskelpass (räknat från tid i klockans zoner), sist procent av maxpuls.
- Zon 1 under 85 %, zon 2 85–90 %, zon 3 90–95 %, zon 4 95–102 %, zon 5 över 102 % av tröskelpulsen upp till maxpuls.

Källor:
- Nuuttila m.fl. 2025, Eur J Appl Physiol. https://jyx.jyu.fi/jyx/Record/jyx_123456789_101037
- Meixner m.fl. 2025, Transl Sports Med. https://pubmed.ncbi.nlm.nih.gov/40225831/

## Så räknar appen fram dina värden (uppdaterat 2026-11-17)

Allt räknas ur sekunddatan från klockan. Inga procent av maxpuls och inga standardvärden från klockan används.

- **Tröskelpuls (LTHR)** kommer från tröskeltestet enligt Friel: 30 minuter jämnt och så hårt du orkar. Snittpulsen de
  sista 20 minuterna är tröskelpulsen. Appen hittar testet själv som passets snabbaste sammanhängande 30 minuter, så
  uppvärmning och nedvarvning får ligga i samma pass. Sprangs testet negativt (snabbare och högre puls mot slutet) säger
  appen det, eftersom tröskelpulsen då ofta är några slag högre. Utan test: mittvärdet av de tre högsta
  20-minuterssnitten i tröskel- och tempopass de senaste 120 dagarna. Pass där klockan visat över 25 °C räknas bort,
  eftersom värme driver upp pulsen utan att tröskeln ändras.
- **Tröskelfart** är farten du orkar i cirka 60 minuter (Daniels T-fart). Den räknas från testets 30 minuter eller
  din bästa 5 eller 10 km med Riegels formel (exponent 1,06). Den är därför några sekunder per km långsammare än farten i
  ett 30-minuterstest. Det är avsiktligt, inte ett fel.
- **Maxpuls** är den högsta puls du hållit i minst 5 sekunder i löp- eller cykelpass det senaste året. Klockans inställda
  maxpuls används inte, eftersom den ofta är 220 minus ålder. Ett eget värde under Inställningar går före.
- **Vilopuls** är medianen av klockans dagliga vilopuls de senaste 14 dagarna, annars den vilopuls Garmin räknar fram.
  Den används som kontroll: tröskelpulsen brukar ligga på ungefär 80–90 % av pulsreserven.
- **Pulszoner** är procent av tröskelpulsen enligt Friel: under 85, 85–90, 90–95, 95–102 och över 102 %.

### Löpande uppdatering (2026-11-20)

Värdena räknas om varje gång appen behöver dem, ur all sekunddata. Ett test är ett underlag bland flera, inte facit.

- **Tröskelfart:** den snabbaste omräknade 60-minutersfarten (Riegel) från testet och dina längsta sträckor på 20, 30, 40
  och 60 sammanhängande minuter i vanliga pass de senaste 10 veckorna. Springer du snabbare stiger värdet. Äldre bästa
  faller bort efter 10 veckor, så värdet sjunker om formen går ned. Säkerheten är hög när flera dagar pekar på samma fart.
- **Tröskelpuls:** det högsta av testet och mittvärdet av de tre högsta 20-minuterssnitten i svala pass de senaste 90
  dagarna. Ett vanligt pass är sällan maximalt, så de är undre gränser: har du hållit 174 i 20 minuter ligger tröskeln
  inte under det. Ett test där du inte tog i fullt drar därför inte ned värdet. Pass i värme, och fönster där farten är
  mer än 12 % långsammare än tröskelfart (oftast mätfel), räknas bort.
- **Kontroll:** puls mot fart i jämna 5-minutersblock de senaste 6 veckorna. Den visar vilken puls du brukar ha i
  30-minutersfart. Avviker den 5 slag eller mer från tröskelpulsen säger appen till och föreslår ett nytt test.


## 12. Styrka per muskelgrupp och träningsvärk (2026-12-06)

- Styrkepass märks med muskelgrupper: ben, push (bröst, axlar, triceps), pull (rygg, biceps) och bål. Ett pass kan ha
  flera. Ditt eget val går före klockans övningsigenkänning, som går före det planerade passet.
- Samma muskelgrupp tränas inte två dagar i rad, och benen helst med minst tre dygns mellanrum. Rekommendationen är
  48–72 timmar mellan tunga pass för samma muskelgrupp. [ACSM 2009, Med Sci Sports Exerc 41(3):687–708]
  Regeln räknar på faktiska datum, så ett benpass på fredag påverkar måndagen i nästa vecka. Bålen räknas inte, den tål
  tätare träning.
- Två överkroppspass i veckan delas i ett push- och ett pullpass. Ett pass tar båda.
- Träningsvärk (snabbvalet på Idag-sidan eller en notering från coachen) spärrar styrka för den muskelgruppen så länge
  den gäller: dagen den rapporteras och dagen efter, eftersom värken toppar 1–3 dygn efter passet. Ömma ben spärrar dessutom hårda löppass och långpass, som flyttas eller blir
  lugn distans. Vid träningsvärk ändras löpsteget och kraftutvecklingen sjunker, så lugn löpning går bra men
  kvalitetspass ger sämre utdelning och högre skaderisk. [Cheung m.fl. 2003, Sports Med 33(2):145–164]
- Dagar du var sjuk räknas inte som missade pass, och ett pass som gjordes en eller två dagar tidigare eller senare räknas
  som gjort. Annars drar en förkylning ned de kommande veckorna i onödan.
- Avlastningsveckan (var fjärde vecka) hoppas över om du nyss varit sjuk eller de två senaste veckorna var lättare än 85 %
  av din normala belastning. Vilan är då redan tagen, och två lätta veckor i rad bryter ned i stället för att bygga.
