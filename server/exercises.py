"""Övningsbibliotek och styrkeprogram. Varje övning har utförande, vanligt fel och alternativ.

Programmet är periodiserat i tre steg (tillvänjning, maxstyrka, underhåll) och anpassat för löpare och cyklister:
tunga flerledsövningar för löpekonomi, vadträning för hälsena och soleus, hopp för spänst, bål för hållning.
"""

LIB = {
    "knaboj": {"name": "Knäböj med skivstång", "muscles": "Framsida lår, säte, bål", "log": True,
               "how": ["Stången på övre ryggen, fötterna axelbrett, tårna lätt utåt.",
                       "Andas in och spänn bålen. Sätt dig ned mellan hälarna tills höften är i knähöjd eller strax under.",
                       "Tryck ifrån med hela foten och res dig snabbt. Knäna pekar åt samma håll som tårna."],
               "mistake": "Hälarna lyfter eller knäna faller inåt. Sänk vikten och ställ dig lite bredare.",
               "alt": "Benpress eller goblet squat med hantel"},
    "benpress": {"name": "Benpress", "muscles": "Framsida lår, säte", "log": True,
                 "how": ["Fötterna höftbrett mitt på plattan, ländryggen kvar i dynan.",
                         "Sänk tills knäna är i ungefär 90 grader utan att bäckenet rullar.",
                         "Tryck ifrån snabbt utan att låsa knäna hårt i toppen."],
                 "mistake": "För kort rörelse med för tung vikt.", "alt": "Knäböj"},
    "rdl": {"name": "Rumänsk marklyft", "muscles": "Baksida lår, säte, rygg", "log": True,
            "how": ["Stå höftbrett med stången mot låren, knäna lätt böjda och stilla.",
                    "Skjut höften bakåt och låt stången glida längs benen till strax under knäna. Rak rygg hela vägen.",
                    "Res dig genom att trycka fram höften. Du ska känna sträckning i baksida lår i botten."],
            "mistake": "Ryggen rundas eller rörelsen blir en knäböj. Tänk: stäng en bildörr med rumpan.",
            "alt": "Enbens marklyft med hantel eller höftlyft med skivstång"},
    "bulg": {"name": "Bulgarisk utfallsböj", "muscles": "Framsida lår, säte, höftstabilitet", "log": True,
             "how": ["Bakre foten på en bänk, främre foten så långt fram att knät hamnar över foten i botten.",
                     "Sänk dig rakt ned tills bakre knät nästan nuddar golvet. Överkroppen lätt framåtlutad.",
                     "Tryck upp med främre benet. Hantlar i händerna när kroppsvikten är lätt."],
             "mistake": "Du trycker ifrån med bakre benet. Det ska bara vara med för balansen.",
             "alt": "Utfall bakåt eller step-up på låda"},
    "tahav_st": {"name": "Tåhävning stående, raka knän", "muscles": "Vad (gastrocnemius), hälsena", "log": True,
                 "how": ["Stå med trampdynorna på en kant, i maskin eller med hantel i handen.",
                         "Pressa upp så högt du kan på 1–2 s och håll kvar en sekund.",
                         "Sänk långsamt på 3 s tills hälen är under kanten."],
                 "mistake": "Studsande, korta repetitioner. Hela rörelsen och långsam sänkning är poängen.",
                 "alt": "Enbens tåhävning på trappsteg"},
    "tahav_si": {"name": "Tåhävning sittande, böjda knän", "muscles": "Vad (soleus), hälsena", "log": True,
                 "how": ["Sitt i vadmaskin eller med en tung hantel på knät, knät i 90 grader.",
                         "Pressa upp fullt och håll en sekund.", "Sänk långsamt på 3 s."],
                 "mistake": "För lätt vikt. Soleus tar flera gånger kroppsvikten i varje löpsteg och tål mycket.",
                 "alt": "Enbens tåhävning med böjt knä mot vägg"},
    "pogo": {"name": "Pogohopp", "muscles": "Vader, hälsenor, spänst", "log": False,
             "how": ["Hoppa på stället med nästan raka ben, som med hopprep.",
                     "Så kort markkontakt som möjligt, landa på främre delen av foten.", "Håll kroppen spänd och blicken framåt."],
             "mistake": "Djupa knäböjningar i landningen. Det ska studsa, inte dämpas.", "alt": "Hopprep"},
    "ladhopp": {"name": "Lådhopp", "muscles": "Explosiv styrka i ben och säte", "log": False,
                "how": ["Stå en fotlängd från en låda på 40–60 cm.", "Sving med armarna och hoppa så explosivt du kan. Landa mjukt med hela foten.",
                        "Kliv ned, hoppa inte. Vila 10–15 s mellan varje hopp."],
                "mistake": "För hög låda så att du landar djupt hopsjunken. Höjden på hoppet räknas, inte lådan.",
                "alt": "Jämfotahopp på stället för maximal höjd"},
    "jamfota": {"name": "Jämfotahopp framåt", "muscles": "Explosiv styrka, landningskontroll", "log": False,
                "how": ["Hoppa så långt du kan med båda fötterna.", "Landa mjukt och stilla, håll landningen i 2 s.", "Gå tillbaka och vila 15 s."],
                "mistake": "Att rusa igenom hoppen. Varje hopp ska vara maximalt.", "alt": "Lådhopp"},
    "enbenshopp": {"name": "Enbenshopp framåt", "muscles": "Spänst och stabilitet, ett ben i taget", "log": False,
                   "how": ["Hoppa 5 korta, snabba hopp framåt på samma ben.", "Kort markkontakt, höften stilla.", "Byt ben. Vila 60 s mellan seten."],
                   "mistake": "Höften sjunker ihop i sidled. Korta då hoppen.", "alt": "Pogohopp på ett ben"},
    "pallof": {"name": "Pallofpress", "muscles": "Bål, motstår rotation", "log": True,
               "how": ["Stå i sidled mot en kabelmaskin eller ett gummiband, greppet mot bröstet.",
                       "Pressa händerna rakt fram och håll 2 s utan att överkroppen vrids.", "Dra tillbaka långsamt. Byt sida."],
               "mistake": "Höften roterar med. Stå bredare och sänk motståndet.", "alt": "Sidoplanka"},
    "chins": {"name": "Chins eller latsdrag", "muscles": "Rygg, biceps", "log": True,
              "how": ["Axelbrett grepp. Börja från raka armar.", "Dra armbågarna ned mot höfterna tills hakan är över stången.", "Sänk kontrollerat på 2–3 s."],
              "mistake": "Halva repetitioner. Använd gummiband eller latsdrag tills du klarar hela rörelsen.", "alt": "Latsdrag i maskin"},
    "bank": {"name": "Bänkpress eller hantelpress", "muscles": "Bröst, axlar, triceps", "log": True,
             "how": ["Skulderbladen ihop och ned mot bänken, fötterna i golvet.", "Sänk till bröstet med armbågarna i ungefär 45 grader från kroppen.", "Pressa rakt upp."],
             "mistake": "Axlarna åker fram i toppen. Håll skulderbladen kvar.", "alt": "Armhävningar med fötterna högt"},
    "rodd": {"name": "Sittande rodd", "muscles": "Mellersta ryggen, bakre axlar", "log": True,
             "how": ["Sitt upprätt med lätt böjda knän.", "Dra handtaget mot naveln och kläm ihop skulderbladen i 1 s.", "Sträck ut kontrollerat utan att runda ryggen."],
             "mistake": "Du gungar med överkroppen för att få med vikten.", "alt": "Hantelrodd med stöd på bänk"},
    "axelpress": {"name": "Axelpress med hantlar", "muscles": "Axlar, triceps, bål", "log": True,
                  "how": ["Stå eller sitt med hantlarna i axelhöjd.", "Pressa rakt upp utan att svanka.", "Sänk kontrollerat till axelhöjd."],
                  "mistake": "Svank i ländryggen. Spänn säte och mage.", "alt": "Landmine press"},
    "copenhagen": {"name": "Copenhagenplanka", "muscles": "Ljumskar (adduktorer), sneda magmuskler", "log": False,
                   "how": ["Sidoplanka med övre benets knä eller fot på en bänk.", "Lyft höften så att kroppen är rak och håll.", "Börja med knät på bänken, gå vidare till foten."],
                   "mistake": "Höften sjunker. Korta tiden hellre än att tappa positionen.", "alt": "Sidoliggande adduktorlyft"},
    "sidoplanka": {"name": "Sidoplanka", "muscles": "Sneda magmuskler, höftens utsida", "log": False,
                   "how": ["Armbågen under axeln, kroppen i rak linje.", "Tryck höften uppåt och framåt.", "Lyft övre benet för svårare variant."],
                   "mistake": "Höften faller bakåt.", "alt": "Sidoplanka från knä"},
    "knalyft": {"name": "Hängande knälyft", "muscles": "Nedre mage, höftböjare", "log": False,
                "how": ["Häng i en stång med aktiva axlar.", "Dra knäna mot bröstet utan att gunga.", "Sänk långsamt."],
                "mistake": "Du tar fart med kroppen.", "alt": "Dead bug på golvet"},
    "hoftlyft1": {"name": "Höftlyft på ett ben", "muscles": "Säte, baksida lår", "log": False,
                  "how": ["Ligg på rygg med en fot i golvet och andra benet i luften.", "Tryck upp höften tills kroppen är rak från knä till axel.", "Håll 1 s och sänk långsamt."],
                  "mistake": "Du svankar i stället för att sträcka höften.", "alt": "Höftlyft med båda benen och vikt på höften"},
    "stepup": {"name": "Step-up", "muscles": "Framsida lår, säte", "log": True,
               "how": ["En fot på en stol eller låda i knähöjd.", "Res dig med det övre benet utan att skjuta ifrån med det nedre.", "Sänk dig långsamt på 3 s."],
               "mistake": "Avstamp från golvet. Det övre benet ska göra jobbet.", "alt": "Bulgarisk utfallsböj"},
    "tahav1": {"name": "Enbens tåhävning på trappsteg", "muscles": "Vad, hälsena", "log": True,
               "how": ["Stå på ett ben med trampdynan på kanten, håll i väggen för balans.", "Upp på 1–2 s, håll en sekund.", "Ned på 3 s till under kanten. Ryggsäck när 12 blir lätt."],
               "mistake": "Halva rörelser.", "alt": "Tåhävning med båda benen"},
    "tricepspress": {"name": "Tricepspress i kabel eller med hantel", "muscles": "Triceps", "log": True,
                     "how": ["Armbågarna intill kroppen och stilla.", "Sträck armarna helt utan att armbågarna glider framåt.",
                             "Sänk kontrollerat tillbaka till ungefär 90 grader."],
                     "mistake": "Armbågarna flyger ut och axlarna tar över. Sänk vikten.", "alt": "Dips med fötterna på en bänk"},
    "facepull": {"name": "Face pull", "muscles": "Bakre axlar, rotatorkuff, övre rygg", "log": True,
                 "how": ["Repet i ögonhöjd, tummarna mot dig.", "Dra repet mot ansiktet och för isär händerna så att armbågarna hamnar högt.",
                         "Håll 1 s och släpp kontrollerat."],
                 "mistake": "Du lutar dig bakåt och drar med ryggen. Stå stadigt och ta lättare vikt.", "alt": "Omvända flyes med hantlar"},
    "bicepscurl": {"name": "Bicepscurl med hantlar", "muscles": "Biceps, underarmar", "log": True,
                   "how": ["Stå rakt med armarna längs sidorna.", "Böj i armbågen utan att gunga med kroppen.",
                           "Sänk långsamt hela vägen ned."],
                   "mistake": "Du svingar vikten med ryggen. Sänk vikten.", "alt": "Curl med skivstång eller kabel"},
    "armhavning": {"name": "Armhävningar", "muscles": "Bröst, axlar, triceps, bål", "log": False,
                   "how": ["Händerna strax bredare än axlarna, kroppen som en planka.", "Sänk bröstet till golvet.", "Pressa upp. Fötterna på en stol när det blir lätt."],
                   "mistake": "Höften hänger eller sticker upp.", "alt": "Armhävningar från knä"},
    "bandrodd": {"name": "Rodd med gummiband eller ryggsäck", "muscles": "Rygg, bakre axlar", "log": False,
                 "how": ["Fäst bandet i höjd med bröstet, eller luta dig fram med en tung ryggsäck i handen.", "Dra armbågen bakåt och kläm ihop skulderbladen.", "Sänk kontrollerat."],
                 "mistake": "Axeln dras upp mot örat.", "alt": "Inverterad rodd under ett bord"},
}

WARMUP = ["5 min lätt kondition: roddmaskin, cykel eller rask gång i lutning.",
          "Bensving fram och bak samt i sidled, 10 per ben.",
          "Djup utfallsställning med rotation, 5 per sida.",
          "Höftlyft 2×10 och knäböj med kroppsvikt 2×8.",
          "Två uppvärmningsset i första övningen: halva vikten × 8, sedan tre fjärdedelar × 4."]

STAGE_INFO = {
    "tillvänjning": "Lär in tekniken och vänj senor och muskler. Vikterna ska kännas kontrollerade hela vägen.",
    "maxstyrka": "Tunga lyft med få repetitioner. Det är här löpekonomin förbättras: varje steg kostar mindre energi.",
    "underhåll": "Behåll styrkan med liten volym så att benen är fräscha till nyckelpassen och loppet.",
}


def stage_for(phase, step):
    if phase in ("specifik", "formtoppning", "tavling"):
        return "underhåll"
    if step < 3 and phase in ("grund", "allman"):
        return "tillvänjning"
    return "maxstyrka"


def _rx(stage, role):
    """(set, repetitioner, vila, belastning, tempo)"""
    T = {
        "main": {"tillvänjning": (3, "8–10", "90 s", "3 repetitioner kvar i tanken", "2 s ned, lugnt upp"),
                 "maxstyrka": (4, "4–6", "2–3 min", "2 repetitioner kvar, ca 80–85 % av max", "kontrollerat ned, explosivt upp"),
                 "underhåll": (2, "4", "2–3 min", "3 repetitioner kvar, samma vikt som förra blocket", "kontrollerat ned, explosivt upp")},
        "assist": {"tillvänjning": (3, "8 per ben", "60 s", "3 repetitioner kvar", "2 s ned"),
                   "maxstyrka": (3, "6 per ben", "90 s", "2 repetitioner kvar", "2 s ned, snabbt upp"),
                   "underhåll": (2, "6 per ben", "90 s", "3 repetitioner kvar", "2 s ned, snabbt upp")},
        "calf": {"tillvänjning": (3, "10–12", "60 s", "3 repetitioner kvar", "1 s upp, 1 s håll, 3 s ned"),
                 "maxstyrka": (3, "6–8", "90 s", "tungt, 2 repetitioner kvar", "1 s upp, 1 s håll, 3 s ned"),
                 "underhåll": (2, "8", "90 s", "tungt, 3 repetitioner kvar", "1 s upp, 1 s håll, 3 s ned")},
        "upper": {"tillvänjning": (3, "8–10", "90 s", "3 repetitioner kvar", "kontrollerat"),
                  "maxstyrka": (3, "6–8", "90 s", "2 repetitioner kvar", "kontrollerat ned, snabbt upp"),
                  "underhåll": (2, "6–8", "90 s", "3 repetitioner kvar", "kontrollerat ned, snabbt upp")},
    }
    return T[role][stage]


def _row(eid, sets, reps, rest, load, tempo=None, note=None):
    e = LIB[eid]
    return {"id": eid, "name": e["name"], "muscles": e["muscles"], "sets": sets, "reps": reps, "rest": rest, "load": load,
            "tempo": tempo, "how": e["how"], "mistake": e["mistake"], "alt": e["alt"], "log": e["log"], "note": note}


def program(kind, stage, gym=True, minutes=50):
    short = minutes < 40
    rows = []
    if kind == "strength_legs":
        if gym:
            rows += [_row("knaboj", *_rx(stage, "main")), _row("rdl", *_rx(stage, "main")), _row("bulg", *_rx(stage, "assist")),
                     _row("tahav_st", *_rx(stage, "calf")), _row("tahav_si", *_rx(stage, "calf"))]
        else:
            rows += [_row("bulg", 4, "8 per ben", "90 s", "ryggsäck eller hantlar, 2 repetitioner kvar", "2 s ned, snabbt upp"),
                     _row("hoftlyft1", 3, "10 per ben", "60 s", "kroppsvikt, håll 1 s i toppen"),
                     _row("stepup", 3, "8 per ben", "60 s", "vikt i händerna", "3 s ned"),
                     _row("tahav1", 4, "10 per ben", "60 s", "ryggsäck när 12 blir lätt", "1 s upp, 1 s håll, 3 s ned")]
        if short:
            rows = rows[:2] + rows[3:4]
        plyo = {"tillvänjning": [_row("pogo", 3, "10", "60 s", "mjuka, snabba landningar")],
                "maxstyrka": [_row("ladhopp" if gym else "jamfota", 3, "5", "90 s", "varje hopp maximalt"), _row("pogo", 3, "12", "60 s", "så kort markkontakt som möjligt")],
                "underhåll": [_row("pogo", 3, "10", "60 s", "så kort markkontakt som möjligt"), _row("enbenshopp", 2, "5 per ben", "60 s", "korta, snabba hopp")]}[stage]
        rows = plyo[:1] + rows + plyo[1:] if stage != "tillvänjning" else rows + plyo      # hopp först när du är utvilad
        if gym and not short:
            rows.append(_row("pallof", 3, "10 per sida", "45 s", "håll 2 s framme"))
    elif kind == "strength_push":       # bröst, axlar, triceps, plus bål
        if gym:
            rows += [_row("bank", *_rx(stage, "upper")), _row("axelpress", *_rx(stage, "upper")),
                     _row("armhavning", 3, "max minus 2", "60 s", "fötterna högt när 15 blir lätt"),
                     _row("tricepspress", 3, "10–12", "60 s", "2 repetitioner kvar"),
                     _row("sidoplanka", 3, "30–40 s per sida", "30 s", "rak linje från huvud till fot"),
                     _row("knalyft", 3, "10", "45 s", "utan att gunga")]
        else:
            rows += [_row("armhavning", 4, "max minus 2", "90 s", "fötterna högt när 15 blir lätt"),
                     _row("sidoplanka", 3, "30–40 s per sida", "30 s", "rak linje")]
        if short:
            rows = rows[:3] + rows[4:5]
    elif kind == "strength_pull":       # rygg, bakre axlar, biceps, plus bål
        if gym:
            rows += [_row("chins", *_rx(stage, "upper")), _row("rodd", *_rx(stage, "upper")),
                     _row("facepull", 3, "12–15", "60 s", "lätt, fokus på hållningen"),
                     _row("bicepscurl", 3, "10–12", "60 s", "2 repetitioner kvar"),
                     _row("pallof", 3, "10 per sida", "45 s", "håll 2 s framme"),
                     _row("copenhagen", 2, "20 s per sida", "45 s", "knät på bänken först, sedan foten")]
        else:
            rows += [_row("bandrodd", 4, "10", "60 s", "kläm ihop skulderbladen 1 s"),
                     _row("copenhagen", 2, "20 s per sida", "45 s", "knät på en stol")]
        if short:
            rows = rows[:3] + rows[4:5]
    else:
        if gym:
            rows += [_row("chins", *_rx(stage, "upper")), _row("bank", *_rx(stage, "upper")), _row("rodd", *_rx(stage, "upper")),
                     _row("axelpress", 2, "8", "90 s", "2 repetitioner kvar"),
                     _row("copenhagen", 2, "20 s per sida", "45 s", "knät på bänken först, sedan foten"),
                     _row("sidoplanka", 3, "30–40 s per sida", "30 s", "rak linje från huvud till fot"),
                     _row("knalyft", 3, "10", "45 s", "utan att gunga")]
            if short:
                rows = rows[:3] + rows[4:6]
        else:
            rows += [_row("armhavning", 4, "max minus 2", "90 s", "fötterna högt när 15 blir lätt"), _row("bandrodd", 4, "10", "60 s", "kläm ihop skulderbladen 1 s"),
                     _row("copenhagen", 2, "20 s per sida", "45 s", "knät på en stol"), _row("sidoplanka", 3, "30–40 s per sida", "30 s", "rak linje"),
                     _row("hoftlyft1", 3, "10 per ben", "45 s", "håll 1 s i toppen")]
    return rows


def as_text(rows):
    return "\n".join("– %s: %d × %s, vila %s. %s." % (r["name"], r["sets"], r["reps"], r["rest"], r["load"][0].upper() + r["load"][1:]) for r in rows)
