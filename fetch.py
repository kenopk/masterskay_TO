import json, os, time, urllib.parse, urllib.request
UA = "MasterskayaKSiK-edu-fetch/1.0 (educational project; GitHub Actions)"
def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(5):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:
            print("retry", i, url, e); time.sleep(60 * (i + 1))
    return None
STD = [3840, 1920, 1280, 960]
items = json.load(open("list.json", encoding="utf-8"))
os.makedirs("originals", exist_ok=True)
meta = {}
for it in items:
    q = urllib.parse.urlencode({"action": "query", "titles": it["title"], "prop": "imageinfo",
        "iiprop": "url|size|extmetadata|mime", "format": "json"})
    raw = get("https://commons.wikimedia.org/w/api.php?" + q)
    if raw is None:
        meta[it["id"]] = {"title": it["title"], "error": "api"}; continue
    info = json.loads(raw)
    page = next(iter(info["query"]["pages"].values()))
    if "imageinfo" not in page:
        print("MISSING", it); meta[it["id"]] = {"title": it["title"], "error": "missing"}; continue
    ii = page["imageinfo"][0]
    w = ii.get("width") or 0
    tw = next((x for x in STD if x < w), None)
    src = ii["url"]
    if tw:
        q2 = urllib.parse.urlencode({"action": "query", "titles": it["title"], "prop": "imageinfo",
            "iiprop": "url", "iiurlwidth": tw, "format": "json"})
        r2 = get("https://commons.wikimedia.org/w/api.php?" + q2)
        if r2:
            p2 = next(iter(json.loads(r2)["query"]["pages"].values()))
            src = p2["imageinfo"][0].get("thumburl") or src
    ext = os.path.splitext(urllib.parse.urlparse(src).path)[1].lower() or ".jpg"
    data = get(src)
    if data is None:
        meta[it["id"]] = {"title": it["title"], "error": "download"}; continue
    fn = f"originals/{it['id']}{ext}"
    open(fn, "wb").write(data)
    em = ii.get("extmetadata", {})
    pick = lambda k: (em.get(k) or {}).get("value")
    meta[it["id"]] = {"title": it["title"], "file": fn, "url": ii["url"], "fetched": src, "fetchedWidth": tw or w, "page": ii.get("descriptionurl"),
        "width": ii.get("width"), "height": ii.get("height"), "bytes": len(data),
        "artist": pick("Artist"), "license": pick("LicenseShortName"), "licenseUrl": pick("LicenseUrl")}
    print("OK", it["id"], ii.get("width"), ii.get("height"), len(data))
    time.sleep(8)
json.dump(meta, open("originals/meta.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
