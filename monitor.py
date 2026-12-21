#!/usr/bin/env python3
"""Monitor Slovensko: sleduje slovenské médiá, posiela správy cez WhatsApp, ukladá archív.

  python3 monitor.py            beží stále (zber + prehľad na http://localhost:8765)
  python3 monitor.py --skuska   raz stiahne zdroje a vypíše, čo by poslal (nič neposiela ani neukladá)
  python3 monitor.py --stranka PRIECINOK MENO/REPO   pripraví verejnú stránku
  python3 monitor.py --raz      jedna kontrola a koniec (beh na GitHub Actions, číslo a kľúč berie z prostredia)
  python3 monitor.py --test     pošle skúšobnú správu na WhatsApp
"""
import concurrent.futures as cf
import datetime as dt
import email.utils
import html
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse
from zoneinfo import ZoneInfo

import siete
from rozbor import Rozbor, fold, rovnake, znacky

TU = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(TU, "data")
WA_URL = "https://api.callmebot.com/whatsapp.php"
PORT = int(os.environ.get("MONITOR_PORT", "8765"))
BA = ZoneInfo("Europe/Bratislava")
SIETE = ("Telegram", "Bluesky")
IKONA = {"vyrok": "🗣", "politika": "🏛", "slovensko": "🇸🇰", "zahranicie": "🌍"}
NAZOV = {"vyrok": "Výrok", "politika": "Politika", "slovensko": "Slovensko", "zahranicie": "Zo zahraničia"}
GOOGLE_DUPLICITY = ("sme.sk", "teraz.sk", "dennikn", "aktuality", "pravda", "hnonline", "stvr", "topky", "postoj", "spectator", "tasr", "standard.sk")
plan = {}  # url zdroja -> (kedy najbližšie, počet neúspechov za sebou)
stav = {"posledna": None, "zdroje": {}, "whatsapp": ""}


def log(*a):
    print(dt.datetime.now().strftime("%d.%m. %H:%M:%S"), *a, flush=True)


def nacitaj(subor, inak):
    try:
        with open(os.path.join(TU, subor), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return inak


def cisti(s):
    s = re.sub(r"<[^>]+>", " ", html.unescape(s or ""))
    s = re.sub(r"\s+", " ", html.unescape(s)).strip()
    return re.sub(r"\s*The post .{3,} appeared first on .*$", "", s)


def cas(s):
    s = (s or "").strip()
    d = None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except (TypeError, ValueError, IndexError):
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return time.time()
    if d.tzinfo is None:
        d = d.replace(tzinfo=BA)
    return min(d.timestamp(), time.time())


def kedy(ts):
    return dt.datetime.fromtimestamp(ts, BA).strftime("%-d.%-m. %H:%M")


def stiahni(z):
    req = urllib.request.Request(z["url"], headers={"User-Agent": "Mozilla/5.0 (Macintosh) RSS reader"})
    with urllib.request.urlopen(req, timeout=25) as r:
        raw = r.read(5_000_000)
    if z["typ"] in ("telegram", "bluesky"):
        polozky = getattr(siete, z["typ"])(z, raw)
        if not polozky and z["typ"] == "telegram":
            raise ValueError("na stránke nie sú príspevky")
        return polozky
    if b"<!ENTITY" in raw:
        raise ValueError("podozrivé XML")
    von = []
    for i in ET.fromstring(raw).iter("item"):
        t = cisti(i.findtext("title"))
        popis = cisti(i.findtext("description"))
        link = (i.findtext("link") or "").strip()
        zdroj = z["nazov"]
        if not t or not link.startswith(("https://", "http://")):
            continue
        if z["typ"].startswith("google"):
            zdroj = (i.findtext("source") or zdroj).strip()
            url = (i.find("source").get("url") or "") if i.find("source") is not None else ""
            if any(g in fold(zdroj + url) for g in GOOGLE_DUPLICITY) or re.search(r"sport|fotbal|football|hokej", fold(zdroj + url)):
                continue
            if t.endswith(" - " + zdroj):
                t = t[: -len(zdroj) - 3]
            popis = ""
        elif t.endswith("...") and popis:  # Minúta: titulok je skrátený začiatok textu
            casti = re.split(r"(?<=[.!?])\s+(?=[A-ZÁČĎÉÍĽŇÓŠŤÚÝŽ„])", popis, maxsplit=1)
            t, popis = casti[0], casti[1] if len(casti) > 1 else ""
        von.append({"id": re.sub(r"[?&](utm_\w+|oc)=[^&]*", "", link), "titulok": t, "popis": popis[:1200],
                    "link": re.sub(r"\?utm_.*$", "", link), "zdroj": zdroj, "url": z["url"], "typ": z["typ"],
                    "cas": cas(i.findtext("pubDate")), "kat": [c.text or "" for c in i.findall("category")]})
    return von


def zozbieraj(cfg):
    """Stiahne zdroje, ktoré sú na rade. Keď web odmietne, skúšame ho čoraz redšie."""
    vsetko, teraz = [], time.time()
    na_rade = [z for z in cfg["zdroje"] if teraz >= plan.get(z["url"], (0, 0))[0]]
    with cf.ThreadPoolExecutor(8) as ex:
        ulohy = {ex.submit(stiahni, z): z for z in na_rade}
        for u in cf.as_completed(ulohy):
            z = ulohy[u]
            kluc = z["nazov"] + " | " + urlparse(z["url"]).netloc + urlparse(z["url"]).path
            try:
                polozky = u.result()
                vsetko += polozky
                plan[z["url"]] = (teraz + z.get("interval_minut", 0) * 60 - 30, 0)
                stav["zdroje"][kluc] = "ok"
            except Exception as e:
                pokus = plan.get(z["url"], (0, 0))[1]
                if isinstance(e, OSError) and not isinstance(e, urllib.error.HTTPError):
                    plan[z["url"]] = (0, pokus)  # výpadok internetu (napr. Mac spal): skúsime hneď nabudúce
                else:
                    plan[z["url"]] = (teraz + min(120, 5 * 2 ** (pokus + 1)) * 60, pokus + 1)
                if stav["zdroje"].get(kluc) != "chyba":
                    log("Zdroj nefunguje:", z["nazov"], "-", e)
                stav["zdroje"][kluc] = "chyba"
    return sorted(vsetko, key=lambda p: p["cas"])


def databaza(cesta=None):
    if cesta is None:
        os.makedirs(DATA, exist_ok=True)
        cesta = os.path.join(DATA, "archiv.db")
    db = sqlite3.connect(cesta, timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript("""
      CREATE TABLE IF NOT EXISTS videne(id TEXT PRIMARY KEY, cas REAL);
      CREATE TABLE IF NOT EXISTS zdroje(url TEXT PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS spravy(
        n INTEGER PRIMARY KEY, id TEXT UNIQUE, cas REAL, druh TEXT, titulok TEXT, popis TEXT, link TEXT, zdroj TEXT,
        recnici TEXT, osoby TEXT, citat TEXT, hladaj TEXT, dalsie TEXT DEFAULT '[]', odoslane INTEGER DEFAULT 0);
      CREATE INDEX IF NOT EXISTS spravy_cas ON spravy(cas);""")
    if "strany" not in [r[1] for r in db.execute("PRAGMA table_info(spravy)")]:
        db.execute("ALTER TABLE spravy ADD COLUMN strany TEXT")
    return db


def dopln_strany(db, rozbor):
    """Strany pre správy uložené skôr, než ich appka sledovala."""
    riadky = db.execute("SELECT n,titulok,popis,osoby FROM spravy WHERE strany IS NULL").fetchall()
    db.executemany("UPDATE spravy SET strany=? WHERE n=?", [
        (json.dumps(rozbor.strany(r["titulok"] + ". " + r["popis"], json.loads(r["osoby"])), ensure_ascii=False), r["n"]) for r in riadky])
    db.commit()


def spracuj(db, rozbor, cfg, polozky, vsetko_poslat=False):
    """Uloží nové správy. Prvé načítanie zdroja ide len do archívu, aby neprišli desiatky starých správ."""
    zname = {r[0] for r in db.execute("SELECT url FROM zdroje")}
    db.executemany("INSERT OR IGNORE INTO zdroje VALUES(?)", {(p["url"],) for p in polozky})
    teraz, nove = time.time(), 0
    nedavne = [(r["n"], znacky(r["titulok"]), set(json.loads(r["recnici"])), r["druh"], r["zdroj"], r["cas"]) for r in
               db.execute("SELECT * FROM spravy WHERE cas > ?", (teraz - 36 * 3600,))]
    for p in polozky:
        if db.execute("SELECT 1 FROM videne WHERE id=?", (p["id"],)).fetchone():
            continue
        db.execute("INSERT INTO videne VALUES(?,?)", (p["id"], teraz))
        if p["cas"] < teraz - 36 * 3600:
            continue
        r = p.get("vysledok") or rozbor.zarad(p["typ"], p["titulok"], p["popis"], p["kat"])
        if not r:
            continue
        zn, rec = znacky(p["titulok"]), set(r["recnici"])
        siet = p["zdroj"] in SIETE  # príspevok politika je pôvodný výrok, so správami o ňom ho nespájame
        dupl = None if siet else next((n for n, z2, rec2, d2, zdroj2, c2 in nedavne
                     if zdroj2 not in SIETE and abs(c2 - p["cas"]) < 18 * 3600 and (d2 == "zahranicie") == (r["druh"] == "zahranicie")
                     and not (rec and rec2 and not rec & rec2) and rovnake(zn, z2)), None)
        if dupl:
            d = json.loads(db.execute("SELECT dalsie FROM spravy WHERE n=?", (dupl,)).fetchone()[0])
            d.append({"zdroj": p["zdroj"], "link": p["link"], "titulok": p["titulok"]})
            db.execute("UPDATE spravy SET dalsie=? WHERE n=?", (json.dumps(d, ensure_ascii=False), dupl))
            continue
        stary = p["cas"] < teraz - cfg["max_vek_hodin"] * 3600
        poslat = (vsetko_poslat or p["url"] in zname) and not stary and r["druh"] in cfg["posielat"]
        j = lambda x: json.dumps(x, ensure_ascii=False)
        strany = r.get("strany") or rozbor.strany(p["titulok"] + ". " + p["popis"], r["osoby"])
        c = db.execute("INSERT INTO spravy(id,cas,druh,titulok,popis,link,zdroj,recnici,osoby,strany,citat,hladaj,odoslane) "
                       "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (p["id"], p["cas"], r["druh"], p["titulok"], p["popis"], p["link"], p["zdroj"], j(r["recnici"]),
                        j(r["osoby"]), j(strany), r["citat"], fold(" ".join([p["titulok"], p["popis"], p["zdroj"]] + r["osoby"] + strany)),
                        0 if poslat else 2))
        nedavne.append((c.lastrowid, zn, rec, r["druh"], p["zdroj"], p["cas"]))
        nove += 1
    db.execute("DELETE FROM videne WHERE cas < ?", (teraz - 60 * 86400,))
    db.commit()
    return nove


def text_spravy(r, kratko=False):
    rec = json.loads(r["recnici"])
    hlava = "%s %s" % (IKONA[r["druh"]], ", ".join(rec) if rec else NAZOV[r["druh"]])
    if kratko:
        return "%s: %s\n%s" % (hlava, r["titulok"], r["link"])
    casti = [hlava, r["titulok"]]
    if r["citat"] and r["citat"] not in r["titulok"]:
        casti.append("„%s“" % r["citat"])
    elif r["popis"]:
        casti.append(r["popis"][:280] + ("…" if len(r["popis"]) > 280 else ""))
    casti.append("🕒 %s · %s" % (kedy(r["cas"]), r["zdroj"]))
    casti.append(r["link"])
    return "\n".join(casti)


class ZlyKluc(RuntimeError):
    pass


def wa_nastavenie():
    """Na GitHube sú číslo a kľúč v tajných nastaveniach, na Macu v súbore."""
    tel, kluc = (re.sub(r"\s", "", os.environ.get(k, "")) for k in ("WHATSAPP_TELEFON", "WHATSAPP_KLUC"))
    return {"telefon": tel, "kluc": kluc} if tel and kluc else nacitaj("whatsapp.json", {})


def posli(text):
    """Pošle správu cez CallMeBot. Chyby nikdy neobsahujú adresu, lebo je v nej číslo aj kľúč."""
    w = wa_nastavenie()
    if not w.get("kluc"):
        raise RuntimeError("WhatsApp ešte nie je nastavený")
    url = WA_URL + "?" + urlencode({"phone": w["telefon"], "text": text, "apikey": w["kluc"]})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Monitor/1.0"}), timeout=60) as o:
            kod, telo = o.status, o.read(20000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise RuntimeError("CallMeBot odmietol správu (HTTP %d)" % e.code) from None
    except OSError:
        raise RuntimeError("CallMeBot je nedostupný") from None
    # Služba v odpovedi opakuje text správy, číslo aj kľúč: do chyby a logu nesmú ísť.
    telo = cisti(telo).replace(cisti(text), "")
    for tajne in (w["telefon"], w["telefon"].lstrip("+"), w["kluc"]):
        telo = telo.replace(tajne, "***")
    f = fold(telo)
    if "apikey is invalid" in f or "invalid apikey" in f:
        raise ZlyKluc("CallMeBot hlási neplatný kľúč pre toto číslo")
    prijate = re.search(r"message (?:is )?(?:queued|sent)|will receive it", f) and "not sent" not in f
    if not prijate and (kod != 200 or re.search(r"\berror\b|paused|too many|not sent", f)):
        dovod = re.sub(r"^.*?Text to send:\s*", "", telo).strip()[:300]
        raise RuntimeError("CallMeBot správu neprijal (HTTP %d): %s" % (kod, dovod or "bez vysvetlenia"))


def davky_sprav(cakaju, n):
    """Po jednej; keď ich čaká veľa (napr. po zobudení Macu), spojí ich do správ do 10 kusov a 1500 znakov."""
    if len(cakaju) <= n:
        return [([r], text_spravy(r)) for r in cakaju]
    von = []
    for r in cakaju:
        t = text_spravy(r, True)
        if von and len(von[-1][0]) < 10 and len(von[-1][1]) + len(t) < 1500:
            von[-1] = (von[-1][0] + [r], von[-1][1] + "\n\n" + t)
        else:
            von.append(([r], t))
    return von


def odosli(db, cfg):
    db.execute("UPDATE spravy SET odoslane=2 WHERE odoslane=0 AND cas < ?", (time.time() - cfg["max_vek_hodin"] * 3600,))
    db.commit()
    cakaju = db.execute("SELECT * FROM spravy WHERE odoslane=0 ORDER BY cas").fetchall()
    if not cakaju:
        return
    for spravy, text in davky_sprav(cakaju, cfg["samostatnych_sprav_naraz"]):
        posli(text)
        db.executemany("UPDATE spravy SET odoslane=1 WHERE n=?", [(r["n"],) for r in spravy])
        db.commit()
        time.sleep(5)  # bezplatná služba, posielame pomaly
    log("Odoslané:", len(cakaju))


def priprav_web(db, kam, repo=""):
    """Zapíše verejnú stránku: len titulky, autori, časy a odkazy z posledných 14 dní."""
    os.makedirs(kam, exist_ok=True)
    spravy = []
    for r in db.execute("SELECT * FROM spravy WHERE cas > ? ORDER BY cas DESC LIMIT 1500", (time.time() - 14 * 86400,)):
        spravy.append({"cas": int(r["cas"]), "druh": r["druh"], "titulok": r["titulok"], "link": r["link"], "zdroj": r["zdroj"],
                       "recnici": json.loads(r["recnici"]), "osoby": json.loads(r["osoby"]), "strany": json.loads(r["strany"] or "[]"),
                       "dalsie": [{"zdroj": d["zdroj"], "link": d["link"], "titulok": d["titulok"]} for d in json.loads(r["dalsie"])]})
    with open(os.path.join(TU, "prehlad.html"), encoding="utf-8") as f:
        stranka = f.read()
    znacka = 'const VEREJNE=false,ZIVE="";'
    assert znacka in stranka
    zive = "https://raw.githubusercontent.com/%s/data/spravy.json" % repo if repo else ""
    obsah = {"index.html": stranka.replace(znacka, 'const VEREJNE=true,ZIVE="%s";' % zive), ".nojekyll": "",
             "spravy.json": json.dumps({"posledna": int(time.time()), "spravy": spravy}, ensure_ascii=False)}
    for meno, text in obsah.items():
        with open(os.path.join(kam, meno), "w", encoding="utf-8") as f:
            f.write(text)


def slucka():
    db = databaza()
    chyba = None
    while True:
        try:
            cfg = nacitaj("nastavenia.json", {})
            rozbor = Rozbor(cfg)
            dopln_strany(db, rozbor)
            nove = spracuj(db, rozbor, cfg, zozbieraj(cfg))
            stav["posledna"] = time.time()
            if nove:
                log("Nové správy:", nove)
            try:
                odosli(db, cfg)
                stav["whatsapp"], chyba = "ok", None
            except Exception as e:
                stav["whatsapp"] = str(e)
                if str(e) != chyba:
                    log("WhatsApp:", e)
                chyba = str(e)
            pauza = max(1, cfg["interval_minut"]) * 60
        except Exception as e:
            log("Chyba:", repr(e))
            pauza = 120
        # kontrola hodín, aby sa po zobudení Macu nečakalo zbytočne
        koniec = time.time() + pauza
        while time.time() < koniec:
            time.sleep(5)


def obnov_archiv(db, cesta):
    """Doplní do archívu zverejnené správy, ktoré v ňom chýbajú (stratený alebo starší archív). Znova sa neposielajú."""
    if not os.path.exists(cesta):
        return 0
    pred = db.total_changes
    with open(cesta, encoding="utf-8") as f:
        stare = json.load(f)["spravy"]
    for s in stare:
        if db.execute("SELECT 1 FROM videne WHERE id=?", (re.sub(r"[?&](utm_\w+|oc)=[^&]*", "", s["link"]),)).fetchone():
            continue
        j = lambda k: json.dumps(s[k], ensure_ascii=False)
        idcka = [re.sub(r"[?&](utm_\w+|oc)=[^&]*", "", x["link"]) for x in [s] + s["dalsie"]]
        s.setdefault("strany", None)
        db.execute("INSERT OR IGNORE INTO spravy(id,cas,druh,titulok,popis,link,zdroj,recnici,osoby,strany,citat,hladaj,dalsie,odoslane) "
                   "VALUES(?,?,?,?,'',?,?,?,?,?,'',?,?,2)",
                   (idcka[0], s["cas"], s["druh"], s["titulok"], s["link"], s["zdroj"], j("recnici"), j("osoby"),
                    None if s["strany"] is None else j("strany"),
                    fold(" ".join([s["titulok"], s["zdroj"]] + s["osoby"])), j("dalsie")))
        db.executemany("INSERT OR IGNORE INTO videne VALUES(?,?)", [(i, time.time()) for i in idcka])
    db.commit()
    return db.total_changes - pred


def raz():
    """Jedna kontrola. Archív aj plán zdrojov sú v priečinku data, ktorý si GitHub medzi behmi ukladá."""
    db, cfg = databaza(), nacitaj("nastavenia.json", {})
    kam = os.path.join(DATA, "web")
    obnovene = obnov_archiv(db, os.path.join(kam, "spravy.json"))
    if obnovene:
        log("Archív doplnený zo stránky")
    plan.update({u: tuple(v) for u, v in nacitaj(os.path.join(DATA, "plan.json"), {}).items()})
    polozky = zozbieraj(cfg)
    with open(os.path.join(DATA, "plan.json"), "w", encoding="utf-8") as f:
        json.dump(plan, f)
    rozbor = Rozbor(cfg)
    dopln_strany(db, rozbor)
    nove = spracuj(db, rozbor, cfg, polozky)
    log("Skontrolované zdroje: %d, nefungujú: %d, nové správy: %d" % (
        len(stav["zdroje"]), list(stav["zdroje"].values()).count("chyba"), nove))
    if wa_nastavenie().get("kluc"):
        try:
            odosli(db, cfg)
        except Exception as e:
            log("WhatsApp:", e)  # neodoslané ostanú v archíve a skúsia sa pri ďalšom behu
    else:
        db.execute("UPDATE spravy SET odoslane=2 WHERE odoslane=0")
        db.commit()
        log("WhatsApp nie je nastavený, správy sa len zverejňujú")
    priprav_web(db, kam)
    db.close()


class Web(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def odpoved(self, kod, typ, telo):
        telo = telo.encode()
        self.send_response(kod)
        self.send_header("Content-Type", typ + "; charset=utf-8")
        self.send_header("Content-Length", str(len(telo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(telo)

    def do_GET(self):
        if (self.headers.get("Host") or "").split(":")[0] not in ("localhost", "127.0.0.1"):
            return self.odpoved(403, "text/plain", "Len lokálne.")
        u = urlparse(self.path)
        if u.path == "/":
            with open(os.path.join(TU, "prehlad.html"), encoding="utf-8") as f:
                return self.odpoved(200, "text/html", f.read())
        if u.path != "/api":
            return self.odpoved(404, "text/plain", "Nenájdené")
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        kde, par = ["1"], []
        if q.get("druh") == "siete":
            kde.append("zdroj IN (?, ?)"); par += SIETE
        elif q.get("druh"):
            kde.append("druh=?"); par.append(q["druh"])
        if q.get("strana"):
            kde.append("strany LIKE ?"); par.append('%"' + q["strana"] + '"%')
        if q.get("osoba"):
            kde.append("%s LIKE ?" % ("recnici" if q.get("druh") == "vyrok" else "osoby")); par.append('%"' + q["osoba"] + '"%')
        for slovo in fold(q.get("q", "")).split():
            kde.append("instr(hladaj, ?) > 0"); par.append(slovo)
        db = databaza()
        try:
            riadky = [dict(r) for r in db.execute("SELECT n,cas,druh,titulok,popis,link,zdroj,recnici,osoby,strany,citat,dalsie FROM spravy WHERE "
                                                  + " AND ".join(kde) + " ORDER BY cas DESC LIMIT 300", par)]
            osoby, strany = {}, {}
            for o, s in db.execute("SELECT osoby, strany FROM spravy"):
                for m in json.loads(o):
                    osoby[m] = osoby.get(m, 0) + 1
                for m in json.loads(s or "[]"):
                    strany[m] = strany.get(m, 0) + 1
        finally:
            db.close()
        for r in riadky:
            for k in ("recnici", "osoby", "strany", "dalsie"):
                r[k] = json.loads(r[k] or "[]")
        self.odpoved(200, "application/json", json.dumps(
            {"spravy": riadky, "osoby": sorted(osoby.items(), key=lambda x: -x[1]),
             "strany": sorted(strany.items(), key=lambda x: -x[1]), "stav": stav}, ensure_ascii=False))


def skuska():
    cfg = nacitaj("nastavenia.json", {})
    db = databaza(":memory:")
    polozky = zozbieraj(cfg)
    spracuj(db, Rozbor(cfg), cfg, polozky, vsetko_poslat=True)
    for r in db.execute("SELECT * FROM spravy ORDER BY druh, cas"):
        d = json.loads(r["dalsie"])
        print("[%s] %s | %s | %s (%s)%s" % (r["druh"], ", ".join(json.loads(r["recnici"])) or "-", r["titulok"][:150], r["zdroj"],
                                          kedy(r["cas"]), " +%d: %s" % (len(d), " // ".join(x["titulok"][:60] for x in d)) if d else ""))
    print("\nStiahnuté:", len(polozky), "| relevantné:", db.execute("SELECT count(*) FROM spravy").fetchone()[0], "| zdroje:", stav["zdroje"])


if __name__ == "__main__":
    if "--skuska" in sys.argv:
        skuska()
    elif "--raz" in sys.argv:
        raz()
    elif "--stranka" in sys.argv:
        priprav_web(databaza(), *sys.argv[2:4])
    elif "--test" in sys.argv:
        try:
            posli("✅ Monitor Slovensko je nastavený. Sem budú chodiť správy a výroky politikov.")
        except RuntimeError as e:
            print(e)
            sys.exit(2 if isinstance(e, ZlyKluc) else 1)
        print("Skúšobná správa odoslaná.")
    else:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Web)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        log("Beží. Prehľad: http://localhost:%d" % PORT)
        slucka()
