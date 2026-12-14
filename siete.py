"""Verejné príspevky politikov z Telegramu a Bluesky. Autor je vždy majiteľ overeného účtu."""
import datetime as dt
import html
import json
import re


def _text(s):
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    s = re.sub(r"https?://\S+", "", s)
    return re.sub(r"[ \t]+", " ", s).strip()


def _polozka(z, siet, text, link, cas):
    riadky = [r.strip() for r in text.split("\n") if r.strip()]
    if sum(ch.isalpha() for ch in text) < 20:  # len emoji, odkaz alebo video bez textu
        return None
    prvy = next((r for r in riadky if sum(ch.isalpha() for ch in r) >= 10), riadky[0])
    zvysok = " ".join(riadky[riadky.index(prvy) + 1:])
    if len(prvy) > 180:
        zvysok = "…" + prvy[180:] + " " + zvysok
        prvy = prvy[:180].rstrip() + "…"
    return {"id": link, "titulok": prvy, "popis": zvysok.strip()[:1200], "link": link, "zdroj": siet, "url": z["url"], "typ": z["typ"],
            "cas": dt.datetime.fromisoformat(cas.replace("Z", "+00:00")).timestamp(), "kat": [],
            "vysledok": {"druh": "vyrok", "recnici": [z["osoba"]], "osoby": [z["osoba"]], "citat": ""}}


def telegram(z, raw):
    von = []
    for b in raw.decode("utf-8", "replace").split("tgme_widget_message_wrap")[1:]:
        post = re.search(r'data-post="([A-Za-z0-9_]+/\d+)"', b)
        cas = re.findall(r'<time datetime="([^"]+)"', b)
        text = re.search(r'(?s)class="tgme_widget_message_text js-message_text"[^>]*>(.*?)</div>', b)
        if post and cas and text and "tgme_widget_message_forwarded_from" not in b:  # preposlané nie sú jeho slová
            von.append(_polozka(z, "Telegram", _text(text.group(1)), "https://t.me/" + post.group(1), cas[-1]))
    return [p for p in von if p]


def bluesky(z, raw):
    von = []
    for x in json.loads(raw).get("feed", []):
        p = x["post"]
        if x.get("reason") or p["record"].get("reply"):
            continue
        link = "https://bsky.app/profile/%s/post/%s" % (p["author"]["did"], p["uri"].rsplit("/", 1)[-1])
        von.append(_polozka(z, "Bluesky", _text(html.escape(p["record"].get("text", ""))), link, p["record"]["createdAt"]))
    return [p for p in von if p]
