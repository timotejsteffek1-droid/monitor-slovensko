"""Spustenie: python3 testy.py"""
import json, pathlib, sqlite3, time, unittest
import monitor
from rozbor import Rozbor, rovnake, znacky

CFG = json.load(open("nastavenia.json", encoding="utf-8"))
R = Rozbor(CFG)


class Recnici(unittest.TestCase):
    def ok(self, kto, titulok, popis=""):
        self.assertEqual(R.recnici(titulok, popis), kto, titulok)

    def test_vyroky(self):
        self.ok(["Andrej Danko"], "Danko: Myslím si, že veto neprelomíme")
        self.ok(["Erik Tomáš"], "E. Tomáš: Hlas-SD podmieni vstup do vlády 13. dôchodkom")
        self.ok(["Matúš Šutaj Eštok"], "Predseda Hlasu Matúš Šutaj Eštok tvrdí, že nejde obhajovať slová premiéra Fica")
        self.ok(["Zuzana Čaputová"], "Ťažko vykonávať moc, odkázala Čaputová premiérovi Ficovi")
        self.ok(["Peter Pellegrini"], "Prezident: Kontroverznú osobu nevymenujem", "Premiér Robert Fico, ktorý vyzval Žilinku, má právo vyzývať.")
        self.ok(["Peter Pellegrini"], "Sám sa stal obeťou, kritizoval prezident Fica")
        self.ok(["Erik Tomáš"], "Minister Tomáš si nemyslí, že Fico vyfúkol Hlasu tému")

        self.ok(["Andrej Danko", "Michal Šimečka"], "Danko tvrdí, že veto neprelomia. Šimečka: Ukončite toto trápenie")
        self.ok(["Robert Kaliňák"], "„Nevybuchli preto, že by ich trafil ruský dron.“ Kaliňák reagoval na Naďovu kritiku")

    def test_nepripisat_nespravne(self):
        self.ok([], "Fico je hlboko traumatizovaný, píše v Newsfiltri Nataša Holinová.")
        self.ok([], "Rusko sa pripravilo na útok, vyhlásil ruský prezident Vladimir Putin")
        self.ok([], "Prezident Volodymyr Zelenskyj vyzval lídrov G20")
        self.ok([], "Milan Šimečka povedal, že kniha je hotová")
        self.ok([], "Kolíková prišla s vyjadrením", "Premiér Fico ju obvinil zo smrti advokáta.")
        self.ok([], "Blaha daroval Medvedevovi valašku. Ruský exprezident hovoril o snahe zosadiť Ficovu vládu, ponúkol pomoc")
        srbsko = "Srbsko sprísnilo opatrenia, uviedol predseda parlamentu a úradujúci prezident krajiny Aleksandar Čupić."
        self.ok([], "Srbsko sprísnilo ochranu objektov", srbsko)
        self.assertIsNone(R.zarad("mix", "Srbsko sprísnilo ochranu objektov", srbsko, ["Svet"]))
        self.assertIsNone(R.zarad("mix", "Prezident vyzval na pokoj po výbuchoch", "", ["Svet"]))
        self.ok([], "Novinár Peter Novák kritizoval Fica")

    def test_sport_a_komentare(self):
        self.assertIsNone(R.zarad("domace", "Slovan zdolal lídra zo Žiliny 3:1", "", ["Šport"]))
        self.assertIsNone(R.zarad("domace", "Fico to prehnal (komentár Petra Weissa)", "", []))
        self.assertIsNone(R.zarad("google", "Pellegrini mezi rekordmany LaLigy", "", []))

    def test_duplicity(self):
        a = znacky("Prezident nemá problém odobriť vyplácanie 13. dôchodkov už v septembri")
        self.assertTrue(rovnake(a, znacky("Pellegrini nemá problém so skoršími 13. dôchodkami: Vyplatiť by ich mohli už v septembri 2027")))
        self.assertFalse(rovnake(a, znacky("Požiar bytovky vo Zvolene: Hasiči evakuovali 40 ľudí")))


class Odosielanie(unittest.TestCase):
    def polozka(self, n, titulok):
        return {"id": "x%d" % n, "titulok": titulok, "popis": "", "link": "https://a.sk/%d" % n, "zdroj": "T", "url": "u",
                "typ": "domace", "cas": time.time(), "kat": []}

    def setUp(self):
        self.db, self.von = monitor.databaza(":memory:"), []
        self.povodne, monitor.posli = monitor.posli, self.von.append
        monitor.time.sleep, self.spi = (lambda s: None), monitor.time.sleep

    def tearDown(self):
        monitor.posli, monitor.time.sleep = self.povodne, self.spi

    def test_priebeh(self):
        monitor.spracuj(self.db, R, CFG, [self.polozka(1, "Danko: Stará správa spred spustenia")])
        monitor.odosli(self.db, CFG)
        self.assertEqual(self.von, [])  # prvé načítanie sa neposiela
        p = self.polozka(2, "Požiar bytovky vo Zvolene, hasiči evakuovali ľudí")
        for _ in range(2):
            monitor.spracuj(self.db, R, CFG, [p])
            monitor.odosli(self.db, CFG)
        self.assertEqual(len(self.von), 1)  # práve raz
        self.assertIn("https://a.sk/2", self.von[0])

    def test_vypadok_whatsappu(self):
        monitor.spracuj(self.db, R, CFG, [self.polozka(1, "Danko: Niečo staré úplne iné")])
        monitor.spracuj(self.db, R, CFG, [self.polozka(2, "Šimečka: Vláda musí skončiť")])
        def zle(t): raise RuntimeError("offline")
        monitor.posli = zle
        with self.assertRaises(RuntimeError):
            monitor.odosli(self.db, CFG)
        monitor.posli = self.von.append
        monitor.odosli(self.db, CFG)
        self.assertEqual(len(self.von), 1)  # po obnovení sa doručí

    def test_vela_naraz_sa_spoji(self):
        monitor.spracuj(self.db, R, CFG, [self.polozka(0, "Danko: Niečo staré úplne iné")])
        mena = ["Danko", "Šimečka", "Matovič", "Gröhling", "Majerský", "Uhrík", "Blanár", "Susko", "Huliak", "Drucker", "Saková", "Raši"]
        monitor.spracuj(self.db, R, CFG, [self.polozka(i + 1, m + ": Moje vyhlásenie") for i, m in enumerate(mena)])
        monitor.odosli(self.db, CFG)
        self.assertEqual(len(self.von), 2)


class Siete(unittest.TestCase):
    Z = {"nazov": "T", "osoba": "Ľuboš Blaha", "url": "u", "typ": "telegram"}

    def sprava(self, cislo, text, navyse=""):
        return ('<div class="tgme_widget_message_wrap x"><div data-post="Kanal/%d">%s<div class="tgme_widget_message_text js-message_text" dir="auto">%s</div>'
                '<time datetime="2026-12-13T08:00:00+00:00"></time></div></div>' % (cislo, navyse, text))

    def test_telegram(self):
        import siete
        raw = (self.sprava(1, "<b>PRVÁ VETA PRÍSPEVKU</b> 👏<br/><br/>Druhý odsek &amp; text.") + self.sprava(2, "❤️🇸🇰")
               + self.sprava(3, "Cudzie slová, ktoré len preposlal ďalej", '<div class="tgme_widget_message_forwarded_from"></div>')).encode()
        v = siete.telegram(self.Z, raw)
        self.assertEqual(len(v), 1)
        self.assertEqual((v[0]["titulok"], v[0]["popis"], v[0]["link"]), ("PRVÁ VETA PRÍSPEVKU 👏", "Druhý odsek & text.", "https://t.me/Kanal/1"))
        self.assertEqual(v[0]["vysledok"]["recnici"], ["Ľuboš Blaha"])

    def test_bluesky(self):
        import siete
        post = lambda **k: {"post": {"uri": "at://d/app.bsky.feed.post/abc", "author": {"did": "did:plc:x"},
                            "record": dict({"text": "Toto je môj názor na <rozpočet> Únie", "createdAt": "2026-12-13T08:00:00.000Z"}, **k)}}
        v = siete.bluesky(self.Z, json.dumps({"feed": [post(), dict(post(), reason={"x": 1}), post(reply={"x": 1})]}).encode())
        self.assertEqual([p["titulok"] for p in v], ["Toto je môj názor na <rozpočet> Únie"])
        self.assertEqual(v[0]["link"], "https://bsky.app/profile/did:plc:x/post/abc")


class VerejnyWeb(unittest.TestCase):
    def test_nahratie(self):
        import os, tempfile
        with tempfile.TemporaryDirectory() as d:
            db = monitor.databaza(":memory:")
            p = {"id": "https://a.sk/1", "titulok": "Danko: Veto neprelomíme", "popis": "TAJNY POPIS „Toto je dlhý citát z článku novinára“",
                 "link": "https://a.sk/1", "zdroj": "T", "url": "u", "typ": "domace", "cas": time.time(), "kat": []}
            monitor.spracuj(db, R, CFG, [p])
            monitor.priprav_web(db, d, "meno/repo")
            j = pathlib.Path(d, "spravy.json").read_text("utf-8")
            self.assertIn("Veto neprelomíme", j)
            for zle in ("TAJNY", "dlhý citát"):
                self.assertNotIn(zle, j)
            stranka = pathlib.Path(d, "index.html").read_text("utf-8")
            self.assertIn('VEREJNE=true,ZIVE="https://raw.githubusercontent.com/meno/repo/data/spravy.json"', stranka)
            # po strate archívu sa obnoví zo stránky a známa správa sa neuloží ani nepošle znova
            db2 = monitor.databaza(":memory:")
            self.assertTrue(monitor.obnov_archiv(db2, d + "/spravy.json"))
            self.assertEqual(monitor.spracuj(db2, R, CFG, [p], vsetko_poslat=True), 0)
            self.assertEqual([r[0] for r in db2.execute("SELECT odoslane FROM spravy")], [2])
            self.assertEqual(monitor.obnov_archiv(db2, d + "/spravy.json"), 0)

    def test_vypadok(self):
        """Výpadok internetu zdroj neodloží, odmietnutie webom áno."""
        import urllib.error
        from unittest import mock
        z = {"nazov": "T", "url": "https://a.sk/rss", "typ": "domace"}
        for chyba, odlozi in ((urllib.error.URLError("dns"), False), (TimeoutError(), False),
                              (urllib.error.HTTPError(z["url"], 429, "x", {}, None), True)):
            with mock.patch.object(monitor, "stiahni", side_effect=chyba), mock.patch.dict(monitor.plan, clear=True), \
                    mock.patch.dict(monitor.stav["zdroje"], clear=True):
                monitor.zozbieraj({"zdroje": [z]})
                self.assertEqual(monitor.plan[z["url"]][0] > time.time(), odlozi, chyba)

    def test_raz(self):
        """Dva behy po sebe ako na GitHube: prvý nič nepošle, druhý pošle len novú správu."""
        import os, tempfile
        from unittest import mock
        sprava = lambda n, t: {"id": "https://a.sk/%d" % n, "titulok": t, "popis": "", "link": "https://a.sk/%d" % n, "zdroj": "T",
                               "url": "u", "typ": "domace", "cas": time.time(), "kat": []}
        davky, poslane = [[sprava(1, "Danko: Veto neprelomíme")]], []
        davky.append(davky[0] + [sprava(2, "Šimečka: Vláda musí skončiť")])
        with tempfile.TemporaryDirectory() as d, mock.patch.object(monitor, "DATA", d), \
                mock.patch.object(monitor, "zozbieraj", lambda cfg: davky.pop(0)), mock.patch.object(monitor, "posli", poslane.append), \
                mock.patch.object(monitor.time, "sleep", lambda s: None), \
                mock.patch.dict(os.environ, {"WHATSAPP_TELEFON": "+421900000000", "WHATSAPP_KLUC": "x"}):
            monitor.raz()
            self.assertEqual(poslane, [])
            monitor.raz()
            self.assertEqual(len(poslane), 1)
            self.assertIn("Šimečka", poslane[0])


class Strany(unittest.TestCase):
    def test_strany(self):
        ok = lambda kto, text, osoby=(): self.assertEqual(R.strany(text, osoby), kto, text)
        ok(["Smer-SD"], "Smer chce zmeniť ústavu")
        ok(["Hlas-SD", "Progresívne Slovensko"], "Predseda Hlasu odmietol návrh Progresívneho Slovenska")
        ok(["SaS", "KDH"], "Opozičná SaS a KDH zbierajú podpisy")
        ok(["Republika"], "Republika chce referendum")
        ok(["Hnutie Slovensko"], "Na tretie miesto poskočilo hnutie Slovensko")
        ok([], "Česká republika zvyšuje dane, smerom na východ sa zhoršuje počasie")
        ok([], "Slovenská republika podpísala zmluvu")
        ok(["Smer-SD"], "Fico pricestoval do Bruselu", ["Robert Fico"])
        ok([], "Pellegrini podpísal zákon", ["Peter Pellegrini"])

    def test_sprava_o_strane(self):
        r = R.zarad("domace", "KDH zbiera podpisy pod petíciu", "", [])
        self.assertEqual((r["druh"], r["strany"]), ("politika", ["KDH"]))
        self.assertEqual(R.zarad("domace", "Danko: Veto neprelomíme", "", [])["strany"], ["SNS"])


class WhatsApp(unittest.TestCase):
    def test_http(self):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from urllib.parse import parse_qs, urlparse
        prijate, odpoved = [], ["Message queued. You will receive it in a few seconds."]

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                prijate.append(parse_qs(urlparse(self.path).query))
                self.send_response(200); self.end_headers(); self.wfile.write(odpoved[0].encode())
        srv = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        pov = monitor.WA_URL, monitor.nacitaj
        monitor.WA_URL = "http://127.0.0.1:%d/" % srv.server_port
        monitor.nacitaj = lambda *a: {"telefon": "+421900000000", "kluc": "tajne"}
        try:
            monitor.posli("🗣 Šimečka & Danko\n„Áno?“ https://a.sk/?x=1&y=2")
            self.assertEqual(prijate[0]["text"], ["🗣 Šimečka & Danko\n„Áno?“ https://a.sk/?x=1&y=2"])
            self.assertEqual(prijate[0]["phone"], ["+421900000000"])
            odpoved[0] = "Text to send: Error 404: too many<br> Message queued."
            monitor.posli("Error 404: too many")
            odpoved[0] = "Message to: +421900000000 Text to send: ahoj<br> Bot is paused, key tajne"
            with self.assertRaises(RuntimeError) as e:
                monitor.posli("ahoj")
            self.assertIn("Bot is paused", str(e.exception))
            for x in ("tajne", "421900000000"):
                self.assertNotIn(x, str(e.exception))
            odpoved[0] = "<b>APIKey is invalid</b>"
            with self.assertRaises(RuntimeError) as e:
                monitor.posli("x")
            self.assertNotIn("tajne", str(e.exception))
        finally:
            monitor.WA_URL, monitor.nacitaj = pov
            srv.shutdown(); srv.server_close()


if __name__ == "__main__":
    unittest.main()
