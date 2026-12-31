import json, os, time, urllib.parse, urllib.request
UA = "MasterskayaKSiK-edu-fetch/1.0 (educational project; GitHub Actions)"
def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for i in range(5):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:
            print("retry", i, url, e); time.sleep(5 * (i + 1))
    raise RuntimeError(url)
items = json.load(open("list.json", encoding="utf-8"))
os.makedirs("originals", exist_ok=True)
meta = {}
for it in items:
    q = urllib.parse.urlencode({"action": "query", "titles": it["title"], "prop": "imageinfo",
        "iiprop": "url|size|extmetadata|mime", "format": "json"})
    info = json.loads(get("https://commons.wikimedia.org/w/api.php?" + q))
    page = next(iter(info["query"]["pages"].values()))
    if "imageinfo" not in page:
        print("MISSING", it); meta[it["id"]] = {"title": it["title"], "error": "missing"}; continue
    ii = page["imageinfo"][0]
    ext = os.path.splitext(urllib.parse.urlparse(ii["url"]).path)[1].lower() or ".jpg"
    data = get(ii["url"])
    fn = f"originals/{it['id']}{ext}"
    open(fn, "wb").write(data)
    em = ii.get("extmetadata", {})
    pick = lambda k: (em.get(k) or {}).get("value")
    meta[it["id"]] = {"title": it["title"], "file": fn, "url": ii["url"], "page": ii.get("descriptionurl"),
        "width": ii.get("width"), "height": ii.get("height"), "bytes": len(data),
        "artist": pick("Artist"), "license": pick("LicenseShortName"), "licenseUrl": pick("LicenseUrl")}
    print("OK", it["id"], ii.get("width"), ii.get("height"), len(data))
    time.sleep(1.5)
json.dump(meta, open("originals/meta.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
