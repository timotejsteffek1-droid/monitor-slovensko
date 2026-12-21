"""Rozpoznávanie politikov, výrokov a tém. Pravidlá, žiadna AI."""
import re
import unicodedata

VERB = (r"povedal|povedala|uviedol|uviedla|vyhlasil|vyhlasila|tvrdi|tvrdil|tvrdila|mysli si|oznamil|oznamila|"
        r"reagoval|reagovala|kritizuje|kritizoval|kritizovala|skritizoval|skritizovala|odkazal|odkazala|"
        r"hovori|hovoril|hovorila|priznal|priznala|poprel|poprela|obvinil|obvinila|obvinuje|vyzval|vyzvala|vyzyva|"
        r"napisal|napisala|varuje|varoval|varovala|zdoraznil|zdoraznila|dodal|dodala|avizuje|avizoval|avizovala|"
        r"navrhuje|navrhol|navrhla|odmieta|odmietol|odmietla|odmietne|upozornil|upozornila|upozornuje|podotkol|"
        r"podotkla|nazval|nazvala|oznacil|oznacila|slubuje|slubil|slubila|veri|ocakava|pripustil|pripustila|"
        r"naznacil|naznacila|naznacoval|zopakoval|zopakovala|pripomenul|pripomenula|vysvetlil|vysvetlila|"
        r"spresnil|spresnila|potvrdil|potvrdila|ziada|poziadal|poziadala|zautocil|zautocila|konstatoval|konstatovala|"
        r"nevidi|obhajuje|obhajoval|pochvalil|pochvalila|ocenil|ocenila|vyjadril sa|vyjadrila sa|vidi|chce|nema problem|nemysli|trva na|stoji si za")
VERB_RE = re.compile(r"\b(?:%s)\b" % VERB)

POLITIKA = re.compile(
    r"\b(parlament\w*|nr sr|narodn\w+ rad\w+|poslan(?:ec|ci|ca|com|cov|kyn\w+)|vlad(?:a|y|e|u|ou|ny|na|ne|neho|nej|nu)|"
    r"koalici\w+|koalicn\w+|opozici\w+|opozicn\w+|minist(?:er|ra|rovi|rom|ri|rka|rky|rke|rku|erstv\w+)|rezort\w*|"
    r"premier\w*|prezident\w*|volb\w+|volebn\w+|novel[auy]\w*|zakon(?:a|y|om|ov|e|nik\w*)?|veto|vetoval\w*|referend\w+|"
    r"ustavn\w+ sud\w*|generaln\w+ prokur\w+|prokuratur\w+|naka|usp|sis|smer|smeru|smer-sd|hlas-sd|sas|kdh|progresivne slovensko|"
    r"demokrati|hnuti\w+ slovensko|europoslan\w+|konsolidaci\w+|rozpoct\w+|dochodk\w+|korupci\w+|najvyssi\w* sud\w*|sudn\w+ rad\w+)\b")
DOLEZITE = re.compile(
    r"\b(nehod\w+|poziar\w*|horel\w*|vybuch\w*|explozi\w+|evaku\w+|zomrel\w*|mrtv\w+|obet\w*|tragedi\w+|tragick\w+|"
    r"bez znamok zivota|nezvestn\w+|vrazd\w+|strelb\w+|strelc\w+|rukojemnik\w*|polici\w+|policajt\w*|obvinen\w*|obvinil\w*|zadrzal\w*|"
    r"stihan\w+|sud|sudu|odsuden\w*|vystrah\w+|shmu|snezeni\w+|snehov\w+|vichric\w+|burk\w+|povod\w+|zaplav\w+|poladovic\w+|"
    r"uzaver\w*|uzavret\w+|neprejazdn\w+|kolaps\w*|strajk\w*|protest\w*|demonstraci\w+|inflaci\w+|zdrazi\w+|zdrazov\w+|"
    r"nezamestnan\w+|prepusta\w*|prepusti\w*|hospodarstv\w+|hdp|dan[eí]?|dph|minimaln\w+ mzd\w+|energi\w+|plyn\w*|elektrin\w+|"
    r"epidemi\w+|chripk\w+|covid\w*|nemocnic\w+|kybernetick\w+|hackersk\w+|utok\w*|havari\w+|unik\w*|"
    r"mimoriadn\w+|krizov\w+|bezpecnost\w*|kolon\w*|zemetraseni\w+|vypad\w+)\b")
SPORT = re.compile(r"\b(hokej\w*|futbal\w*|florbal\w*|nhl|liga|ligy|lige|tenis\w*|biatlon\w*|biathlon|lyzov\w+|zapas\w*|golman\w*|slalom\w*|"
                   r"trener\w*|majstrovstv\w+|olympi\w+|world cup|ice hockey|football|soccer|fussball|fotbal\w*|hokejist\w*|"
                   r"bundesliga|weltcup|biathlon|shiffrin\w*|vlhov\w+|slovan\w*|laligy?|mistrovstv\w+|sampionat\w*|hrac\w*|kometa|slavia|sparta|medail\w*|gol\w*|rekordman\w*|hviezd\w+ nhl|slafkovsk\w+)\b|\b\d{1,2}:\d{1,2}(?:p|pp|sn)?\b(?! h)")
NAZOR = re.compile(r"\((?:komentar|nazor|glosa|analyza)\b|^shooty\b|^tyzdenny newsfilter|^podcast\b|^kviz\b|horoskop")
VYNECHAT_KAT = {"komentare", "komentare hn", "sport", "sport a pohyb", "kultura", "startupy", "travel", "culture & lifestyle",
                "svet krestanstva", "rodina", "lifestyle"}
ZAHR_KAT = {"svet", "zahranicie", "zahranicna ekonomika"}
DOMA_KAT = {"slovensko", "domov", "domace", "regiony"}
SVK = re.compile(r"\b(slovak\w*|slowak\w*|slovensk\w*|slovac\w*|bratislav\w*|fic(?:o|a|ovi|em|om|uv|ova|ove|ovy|os)|pellegrini\w*)\b")
CUDZI = re.compile(r"(rusk|americk|ukrajinsk|cesk|polsk|madarsk|nemeck|francuzsk|izraelsk|turec|srbsk|britsk|taliansk|cinsk|\bbyval|\bex)\w*\s*$")
PRE_STOP = {"slovensko", "slovenska", "pre", "ako", "aby", "ktore", "ktory", "ktora", "podla", "bude", "budu", "jeho", "jej", "ich",
            "proti", "pred", "pocas", "tiez", "este", "nie", "je", "su", "si", "sa", "na", "vo", "zo", "po", "do", "od", "ze", "ale",
            "uz", "aj", "pri", "tak", "novy", "nove", "roku", "rokov", "viac", "video", "foto", "vsetko", "moze", "chce", "hovori",
            "tvrdi", "povedal", "with", "from", "that", "the", "and", "for"}


# koniec vety; iniciály (E. Tomáš) vetu nekončia
VETY = re.compile(r"(?:(?<=\w\w[.!?])|(?<=[.!?][“”\"]))\s+(?=[A-ZÁČĎÉÍĽŇÓŠŤÚÝŽ„])")


def fold(s):
    """Bez diakritiky, malé písmená, rovnaká dĺžka ako vstup (pozície sedia)."""
    out = []
    for ch in s:
        b = unicodedata.normalize("NFD", ch)[0].lower()
        out.append(b if len(b) == 1 else ch)
    return "".join(out)


def _tvary(slovo):
    """(1. pád, regex všetkých pádov) pre krstné meno alebo priezvisko bez diakritiky."""
    f = fold(slovo)
    if slovo.endswith("á"):
        return f, f[:-1] + r"(?:a|ej|u|ou)"
    if slovo.endswith("ý"):
        return f, f[:-1] + r"(?:y|eho|emu|om|ym)"
    if f.endswith("ia"):
        return f, f[:-1] + r"(?:a|e|i|u|ou)"
    if f.endswith("a"):
        return f, f[:-1] + r"(?:a|u|ovi|om|y|e|ou)"
    if f.endswith("o"):
        return f, f[:-1] + r"(?:o|a|ovi|om)"
    if f.endswith(("i", "y")):
        return f, f + r"(?:ho|mu|m)?"
    if f.endswith("ek") or f.endswith("ok"):
        return f, "(?:%s(?:a|ovi|om)?|%sk(?:a|ovi|om))" % (f, f[:-2])
    return f, f + r"(?:a|ovi|om|e|i)?"


class Rozbor:
    def __init__(self, cfg):
        prisne = set(cfg.get("len_s_krstnym_menom", []))
        self.osoby = []
        priezviska = [m.split(" ", 1)[1] for m in cfg["politici"]]
        for meno in cfg["politici"]:
            krstne, priezvisko = meno.split(" ", 1)
            casti = [_tvary(c) for c in priezvisko.split()]
            nom = r"\s+".join(c[0] for c in casti)
            obl = r"\s+".join(c[1] for c in casti)
            kn, ko = _tvary(krstne)
            # Rovnaké priezvisko (Kaliňák): samotné priezvisko patrí prvému v zozname.
            musi = priezvisko in prisne or priezviska.index(priezvisko) != cfg["politici"].index(meno)
            q = "" if musi else "?"
            ini = re.escape(kn[0]) + r"\."
            if musi and priezviska.index(priezvisko) == cfg["politici"].index(meno):
                ini += r"|minister|ministra|ministrovi|ministrom|poslanec|poslanca|poslankyna"
            self.osoby.append((meno, re.compile(r"\b(?:(?:%s|%s)\s*)%s\b%s\b" % (kn, ini, q, nom)),
                               re.compile(r"\b(?:(?:%s|%s)\s*)%s\b%s\b" % (ko, ini, q, obl)), kn))
        self.funkcie = [(fold(k), v) for k, v in cfg.get("funkcie", {}).items()]
        self.krstne = {m.split()[0]: None for m in cfg["politici"]}
        self.strany_vzory = [(k, re.compile(v["vzor"])) for k, v in cfg.get("strany", {}).items()]
        self.clen = {c: k for k, v in cfg.get("strany", {}).items() for c in v["clenovia"]}

    def strany(self, text, osoby=()):
        """Strany spomenuté v texte (veľké písmená musia sedieť) a strany spomenutých politikov."""
        von = [k for k, vzor in self.strany_vzory if vzor.search(text)]
        return list(dict.fromkeys(von + [self.clen[o] for o in osoby if o in self.clen]))

    def _najdi(self, text, pad, funkcie=True):
        """Zmienky [(od, do, meno)]. pad=1: len prvý pád, inak všetky."""
        f, von = fold(text), []
        for meno, nom, obl, kn in self.osoby:
            for m in (nom if pad == 1 else obl).finditer(f):
                if not text[m.start():m.end()].split()[-1][0].isupper():
                    continue
                pred = re.search(r"([^\W\d_]+)\s+$", text[:m.start()])
                # "Milan Šimečka" nie je Michal Šimečka
                if pred and pred.group(1)[0].isupper() and not f[m.start():m.end()].startswith((kn, kn[0] + ".", "minist", "posl")):
                    p = fold(pred.group(1))
                    if p in KRSTNE and p[:4] != kn[:4]:
                        continue
                von.append((m.start(), m.end(), meno))
        if pad == 1 and funkcie:
            for funk, meno in self.funkcie:
                for m in re.finditer(r"\b%s\b" % funk, f):
                    za = text[m.end():]
                    if re.match(r"\s+(?:SR\s+)?[A-ZÁČĎÉÍĽŇÓŠŤÚÝŽ]\w", za) and not re.match(r"\s+(?:SR\s+)?(?:Fica|Ficovi|Pellegriniho)\b", za):
                        continue
                    if CUDZI.search(f[:m.start()]) or re.match(r"\s+(?:usa|ruska|ukrajiny|ceska|srbska|ceskej|europskej|americkej|ruskej)", f[m.end():]):
                        continue
                    von.append((m.start(), m.end(), meno))
        # dlhšia zmienka vyhráva nad kratšou na tom istom mieste
        von.sort(key=lambda x: (x[0], -(x[1])))
        cisto = []
        for z in von:
            if not any(z[0] >= c[0] and z[1] <= c[1] for c in cisto):
                cisto.append(z)
        return cisto

    def zmienky(self, text):
        return list(dict.fromkeys(m for _, _, m in self._najdi(text, 0)))

    def _recnici_vety(self, veta, funkcie=True):
        nom = self._najdi(veta, 1, funkcie)
        f = fold(veta)
        von = []
        # cudzie mená (dve slová s veľkým písmenom), ktoré nie sú naši politici
        vsetci = self._najdi(veta, 0)
        cudzie = [m.span() for m in re.finditer(r"\b[A-ZÁČĎÉÍĽŇÓŠŤÚÝŽ]\w+\s+(?:von der\s+)?[A-ZÁČĎÉÍĽŇÓŠŤÚÝŽ]\w+", veta)
                  if not any(m.start() < b and a < m.end() for a, b, _ in vsetci)
                  and not any(m.start() < b and a < m.end() for a, b, _ in nom)]
        for v in VERB_RE.finditer(f):
            vz = lambda a, b: max(a - v.end(), v.start() - b, 0)
            blizko = sorted((vz(a, b), a, m) for a, b, m in nom)
            if not blizko or blizko[0][0] > 70:
                continue
            if any(vz(a, b) < blizko[0][0] for a, b in cudzie):
                continue
            von.append(blizko[0][2])
        for m in re.finditer(r"\bpodla\s+(?:\w+\s+){0,3}?", f):
            for a, b, meno in vsetci:
                if a == m.end() or (m.end() <= a <= m.end() + 25 and "," not in veta[m.end():a]):
                    von.append(meno)
        return von

    def recnici(self, titulok, popis, funkcie=True):
        # funkcie: či samotné „prezident“/„premiér“ v titulku znamená nášho (pri zahraničných správach nie)
        von = []
        m = re.match(r"^(?:VIDEO:\s*|FOTO:\s*|AKTUALIZOVANÉ:\s*)?([^:„“]{2,40}):\s", titulok)
        if m:
            nom = self._najdi(m.group(1), 1, funkcie)
            if len(nom) == 1 and nom[0][1] >= len(m.group(1).rstrip()):
                von.append(nom[0][2])
        if not titulok.rstrip().endswith("?"):
            for veta in VETY.split(titulok):  # každá veta zvlášť: sloveso patrí len menu z tej istej vety
                m = re.match(r"^([^:„“]{2,40}):\s", veta)
                nom = self._najdi(m.group(1), 1, funkcie) if m else []
                if len(nom) == 1 and nom[0][1] >= len(m.group(1).rstrip()):
                    von.append(nom[0][2])
                von += self._recnici_vety(veta, funkcie)
        if von:
            return list(dict.fromkeys(von))
        # Titulok rečníka nemá: z popisu berieme len prvého a len ak neprotirečí titulku,
        # aby sme výrok nepripísali niekomu, kto je v texte iba spomenutý.
        v_titulku = {m for _, _, m in self._najdi(titulok, 1)}
        for veta in VETY.split(popis):
            for meno in self._recnici_vety(veta, False):
                return [meno] if not v_titulku or meno in v_titulku else []
        return []

    def citat(self, text):
        for m in re.finditer(r"[„“\"]([^„“”\"]{25,400})[“”\"]", text):
            if len(m.group(1).split()) >= 5:
                return m.group(1).strip(" ,")
        return ""

    def zarad(self, typ, titulok, popis, kategorie):
        """Vráti dict s kategóriou alebo None, ak správa nie je relevantná."""
        r = self._zarad(typ, titulok, popis, kategorie)
        if r is not None:
            r["strany"] = self.strany(titulok + ". " + popis, r["osoby"])
        return r

    def _zarad(self, typ, titulok, popis, kategorie):
        text = titulok + ". " + popis
        ft, f = fold(titulok), fold(text)
        kat = {fold(k.strip()) for k in kategorie if k}
        if kat & VYNECHAT_KAT or NAZOR.search(ft) or SPORT.search(ft):
            return None
        if typ == "google":
            if not SVK.search(ft) or not SVK.search(re.sub(r"pellegrini\w*", "", ft)) and "prezident" not in ft and "president" not in ft:
                return None
            return {"druh": "zahranicie", "recnici": [], "osoby": self.zmienky(text), "citat": ""}
        if typ == "zahranicie":
            return {"druh": "zahranicie", "recnici": [], "osoby": self.zmienky(text), "citat": ""}
        osoby = self.zmienky(text)
        svet = bool(kat & ZAHR_KAT) and not kat & DOMA_KAT
        recnici = self.recnici(titulok, popis, not svet)
        osoby = list(dict.fromkeys(recnici + osoby))
        if recnici:
            return {"druh": "vyrok", "recnici": recnici, "osoby": osoby, "citat": self.citat(text) if len(recnici) == 1 else ""}
        if svet and not osoby and not SVK.search(ft):
            return None
        if osoby or ((POLITIKA.search(ft) or any(v.search(titulok) for _, v in self.strany_vzory)) and (typ == "domace" or kat & DOMA_KAT or SVK.search(f))):
            return {"druh": "politika", "recnici": [], "osoby": osoby, "citat": ""}
        if (typ in ("domace", "google_sk") or kat & DOMA_KAT) and DOLEZITE.search(ft):
            if typ == "google_sk" and not SVK.search(f):
                return None
            return {"druh": "slovensko", "recnici": [], "osoby": [], "citat": ""}
        return None


KRSTNE = {fold(x) for x in ("Milan Martin Michal Peter Pavol Ján Jozef Juraj Marek Marián Tomáš Robert Andrej Anton Ivan Igor Erik Ladislav "
          "Štefan Mária Jana Eva Zuzana Katarína Lucia Veronika Monika Richard Boris Viktor Vladimír Miroslav Jaroslav Stanislav Karol "
          "František Ľubomír Daniel Dušan Matej Jakub Filip Adam Samuel Michaela Petra Martina Ľuboš Roman Rudolf Eduard Alexander").split()}


def znacky(text):
    """Korene slov na porovnanie, či ide o tú istú udalosť."""
    return {w[:5] for w in re.findall(r"[a-z0-9]{3,}", fold(text)) if w not in PRE_STOP}


def rovnake(a, b):
    """Dva titulky o tej istej veci?"""
    spolu = len(a & b)
    mensi = min(len(a), len(b))
    return bool(mensi) and (spolu >= 3 and spolu / mensi >= 0.5 or spolu >= 4 and spolu / mensi >= 0.4)
