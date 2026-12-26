"""Fetch real sources for each topic: Wikipedia text plus licensed images.

Writes studio/research/<slug>.json. Scripts are written only from these packs.
"""
import json, pathlib, re, sys, time, urllib.error, urllib.parse, urllib.request

HERE = pathlib.Path(__file__).parent
UA = "EchoesOfHistory/2.0 (https://github.com/rimurukingdemon313/echoes-of-history-)"
OK = re.compile(r"^(public domain|pd\b|cc0|cc[ -]by([ -]sa)?([ -]\d|$))", re.I)
SKIP = re.compile(r"\.(svg|ogg|ogv|webm|gif|pdf|mid|wav|stl)$|icon|logo|flag of|edit-|disambig|question_book", re.I)


def api(host, **params):
    params.update(format="json", formatversion="2", maxlag="5")
    url = f"https://{host}/w/api.php?" + urllib.parse.urlencode(params)
    for attempt in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                data = json.load(r)
            if "error" not in data:
                return data
            problem = data["error"]
        except (urllib.error.URLError, TimeoutError) as exc:
            problem = exc
        time.sleep(3 * 2 ** attempt)
    raise RuntimeError(f"{host}: {problem}")


def plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()


def images(titles):
    """Licence, author and size for each file; anything not clearly free is dropped."""
    out = {}
    for i in range(0, len(titles), 40):
        d = api("en.wikipedia.org", action="query", titles="|".join(titles[i:i + 40]), prop="imageinfo",
                iiprop="url|size|extmetadata", iiurlwidth="2560")
        for p in d["query"].get("pages", []):
            info = (p.get("imageinfo") or [None])[0]
            if not info:
                continue
            m = {k: plain(str(v.get("value", ""))) for k, v in info.get("extmetadata", {}).items()}
            lic = m.get("LicenseShortName", "")
            if not OK.search(lic) or min(info["width"], info["height"]) < 500:
                continue
            out[p["title"]] = {"file": p["title"], "url": info.get("thumburl") or info["url"],
                               "page": info["descriptionurl"], "w": info["width"], "h": info["height"],
                               "licence": lic, "author": m.get("Artist", "")[:120],
                               "caption": m.get("ImageDescription", "")[:260]}
    return list(out.values())


def build(topic):
    pack = {**topic, "articles": [], "images": []}
    files = []
    for page in topic["pages"]:
        d = api("en.wikipedia.org", action="query", titles=page, prop="extracts|info|images", explaintext="1",
                inprop="url", redirects="1", imlimit="max")
        p = d["query"]["pages"][0]
        if p.get("missing"):
            print("  missing page:", page)
            continue
        text = re.split(r"\n== (See also|References|Notes|Further reading|External links) ==", p.get("extract", ""))[0]
        pack["articles"].append({"title": p["title"], "url": p["fullurl"], "revision": p["lastrevid"], "text": text})
        files += [f["title"] for f in p.get("images", []) if not SKIP.search(f["title"])]
    pack["images"] = images(list(dict.fromkeys(files)))
    return pack


if __name__ == "__main__":
    (HERE / "research").mkdir(exist_ok=True)
    failed = 0
    for t in json.loads((HERE / "topics.json").read_text()):
        dest = HERE / "research" / f"{t['slug']}.json"
        if dest.exists():
            continue
        try:
            pack = build(t)
        except Exception as exc:
            failed += 1
            print("FAILED", t["slug"], exc)
            continue
        dest.write_text(json.dumps(pack, ensure_ascii=False, indent=1))
        print(t["slug"], len(pack["articles"]), "articles", sum(len(a["text"]) for a in pack["articles"]), "chars", len(pack["images"]), "images")
    sys.exit(1 if failed else 0)
