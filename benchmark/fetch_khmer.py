"""One-time: pin Khmer sentences and article titles from km.wikipedia (CC BY-SA 4.0) into data/khmer.json.
gen.py reads that file, so this only needs running to change the corpus."""
import json, pathlib, re, time, unicodedata, urllib.parse, urllib.request

API = "https://km.wikipedia.org/w/api.php?"
OUT = pathlib.Path(__file__).parent / "data" / "khmer.json"


def get(**q):
    req = urllib.request.Request(API + urllib.parse.urlencode(dict(q, format="json")),
                                 headers={"User-Agent": "doc-to-markdown-benchmark/1.0"})
    for i in range(5):
        try:
            return json.load(urllib.request.urlopen(req, timeout=60))
        except Exception:
            time.sleep(5 * (i + 1))
    raise SystemExit("fetch failed")


ok_sent = re.compile("^[\u1780-\u17d3\u17d4-\u17d6\u17e0-\u17e9\u200b ()«»,\\-]+\u17d4$")
ok_title = re.compile("^[\u1780-\u17d3 ]{6,28}$")
sent, sources, titles = [], [], []
for _ in range(60):
    d = get(action="query", generator="random", grnnamespace=0, grnlimit=20, prop="extracts|info",
            explaintext=1, exintro=1, exlimit=20)
    for p in d["query"]["pages"].values():
        if ok_title.match(p["title"]):
            titles.append(p["title"])
        for s in re.findall("[^\u17d4\n]+\u17d4", p.get("extract", "")):
            s = unicodedata.normalize("NFC", s.strip().replace("\u200b", ""))
            if 30 <= len(s) <= 220 and ok_sent.match(s) and s not in sent:
                sent.append(s)
                sources.append({"title": p["title"], "revision": p.get("lastrevid")})
    if sum(map(len, sent)) > 12000 and len(titles) > 40:
        break
    time.sleep(1)
OUT.write_text(json.dumps({"licence": "CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/",
                           "source": "https://km.wikipedia.org (sentences from article introductions)",
                           "sentences": sent, "sentence_sources": sources, "titles": titles[:60]},
                          ensure_ascii=False, indent=1), encoding="utf-8")
print("sentences", len(sent), "chars", sum(map(len, sent)), "titles", len(titles))
