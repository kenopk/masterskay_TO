"""tools/add_photos.py: партия фото → реестр общих баз (лицензии, дубли, пережатие, зоны)."""
import contextlib
import io
import json
import random
import shutil
import tempfile
import unittest
from pathlib import Path

from tools import add_photos

ROOT = Path(__file__).resolve().parent.parent.parent

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None


def noise(path: Path, seed: int, size=(1400, 1050)):
    """Картинка-шум с крупными пятнами (dHash различает разные seed и узнаёт тот же снимок после пережатия)."""
    r = random.Random(seed)
    small = Image.new("RGB", (14, 10))
    small.putdata([(r.randrange(256), r.randrange(256), r.randrange(256)) for _ in range(140)])
    small.resize(size, Image.BICUBIC).save(path, "PNG")


@unittest.skipIf(Image is None, "нужен Pillow")
class AddPhotos(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ksik-add-"))
        self.c = self.tmp / "content"
        (self.c / "media").mkdir(parents=True)
        (self.c / "photos").mkdir()
        shutil.copy2(ROOT / "content" / "media" / "zone-kinds.json", self.c / "media" / "zone-kinds.json")
        noise(self.tmp / "old.png", 1)
        Image.open(self.tmp / "old.png").convert("RGB").save(self.c / "media" / "mb-old.jpg", "JPEG", quality=85)
        reg = {"photos": {"mb-old": {"file": "mb-old.jpg", "width": 1400, "height": 1050, "caption": "старая плата", "base": "mb",
                                     "credit": {"title": "Old board.jpg", "author": "A", "license": "CC0", "licenseUrl": "u",
                                                "sourceUrl": "https://commons.wikimedia.org/wiki/File:Old_board.jpg"},
                                     "zones": [{"id": "background", "name": "фон", "background": True, "kind": "background"}]}}}
        (self.c / "media" / "photos.json").write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
        (self.c / "photos" / "credits.json").write_text("{}", encoding="utf-8")
        self.folder = self.tmp / "batch"
        self.folder.mkdir()
        noise(self.folder / "good.png", 2)
        noise(self.folder / "nc.png", 3)
        noise(self.folder / "dup-name.png", 4)
        shutil.copy2(self.tmp / "old.png", self.folder / "same-image.png")   # тот же снимок, другое имя

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def photo(self, file, commons, lic="CC BY-SA 4.0", **kw):
        return {"file": file, "base": "mb", "subject": f"Материнская плата {file}", "commons_file": f"File:{commons}",
                "author": "Автор", "license": lic, "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                "page_url": f"https://commons.wikimedia.org/wiki/File:{commons.replace(' ', '_')}", "original_size": [2800, 2100],
                "zones": [{"id": "atx24", "kind": "atx24", "rect": [0.8, 0.2, 0.05, 0.2], "status": "checked"},
                          {"kind": "dimm", "rect": [0.6, 0.1, 0.03, 0.4]}, {"kind": "dimm", "rect": [0.65, 0.1, 0.03, 0.4]},
                          {"id": "eps", "kind": "eps", "polygon": [[0.3, 0.02], [0.36, 0.02], [0.36, 0.07], [0.3, 0.07]]}], **kw}

    def run_batch(self, photos, *flags):
        (self.tmp / "b.json").write_text(json.dumps({"batch": "test-1", "photos": photos}, ensure_ascii=False), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = add_photos.main([str(self.folder), str(self.tmp / "b.json"), "--content", str(self.c), *flags])
        return code, buf.getvalue()

    def reg(self):
        return json.loads((self.c / "media" / "photos.json").read_text(encoding="utf-8"))["photos"]

    def test_batch_with_errors_writes_nothing_then_skip_bad_adds_good(self):
        batch = [self.photo("good.png", "Good board.jpg", id="mb-good"),
                 self.photo("nc.png", "NC board.jpg", lic="CC BY-NC-SA 2.0"),
                 self.photo("dup-name.png", "Old board.jpg"),
                 self.photo("same-image.png", "Another name.jpg")]
        code, out = self.run_batch(batch)
        self.assertEqual(code, 1, out)
        self.assertIn("лицензия", out)
        self.assertIn("уже в реестре (mb-old)", out)
        self.assertIn("похоже на mb-old", out)
        self.assertEqual(set(self.reg()), {"mb-old"})
        self.assertFalse((self.c / "media" / "mb-good.jpg").exists())
        code, out = self.run_batch(batch, "--skip-bad")
        self.assertEqual(code, 0, out)
        reg = self.reg()
        self.assertEqual(set(reg), {"mb-old", "mb-good"})
        g = reg["mb-good"]
        self.assertEqual((g["base"], g["credit"]["license"], g["batch"]), ("mb", "CC BY-SA 4.0", "test-1"))
        self.assertEqual(g["credit"]["title"], "Good board.jpg")
        z = {x["id"]: x for x in g["zones"]}
        self.assertEqual(set(z), {"atx24", "dimm", "dimm_2", "eps", "background"})
        self.assertEqual(z["dimm"]["status"], "draft")                 # по умолчанию draft
        self.assertEqual(z["atx24"]["status"], "checked")
        self.assertEqual(z["atx24"]["poly"], [[0.8, 0.2], [0.85, 0.2], [0.85, 0.4], [0.8, 0.4]])
        self.assertEqual(g["zonesStatus"], "draft")
        self.assertRegex(g["phash"], r"^[0-9a-f]{16}$")
        with Image.open(self.c / "media" / "mb-good.jpg") as im:
            self.assertEqual(im.format, "JPEG")
            self.assertLessEqual(max(im.size), add_photos.MAX_SIDE)
            self.assertEqual(im.size, (g["width"], g["height"]))
        cr = json.loads((self.c / "photos" / "credits.json").read_text(encoding="utf-8"))
        self.assertEqual(cr["mb-good"]["attribution"], "Автор · CC BY-SA 4.0 · Wikimedia Commons")
        # повторно ту же партию — дубль по commons_file
        code, out = self.run_batch([self.photo("good.png", "Good_board.jpg", id="mb-good-2")])
        self.assertEqual(code, 1)
        self.assertIn("уже в реестре (mb-good)", out)

    def test_validation_messages(self):
        bad = self.photo("good.png", "X.jpg", zones=[{"kind": "no_kind", "rect": [0, 0, 0.1, 0.1]},
                                                     {"kind": "dimm", "rect": [0.95, 0.1, 0.1, 0.1]}])
        del bad["author"]
        noise(self.folder / "tiny.png", 9, size=(800, 600))
        tiny = self.photo("tiny.png", "Tiny.jpg")
        code, out = self.run_batch([bad, tiny, self.photo("good.png", "Ratio.jpg", original_size=[1000, 1000])])
        self.assertEqual(code, 1)
        for msg in ("нет автора", "kind 'no_kind'", "внутри кадра", "мелко: 800×600", "пропорции файла"):
            self.assertIn(msg, out)

    def test_teacher_source(self):
        """Фото из архива преподавателя: --teacher → лицензия и автор по умолчанию, без ссылок на Commons."""
        zones = [{"kind": "dimm", "rect": [0.6, 0.1, 0.03, 0.4], "status": "checked"}]
        t = {"file": "good.png", "id": "mb-teach", "base": "mb", "subject": "Материнская плата (архив)", "zones": zones,
             "source_title": "архив преподавателя фотобаза.zip", "source_file": "мат плата/x.jpg"}
        code, out = self.run_batch([dict(t)])           # без источника teacher — нет лицензии и ссылок
        self.assertEqual(code, 1, out)
        self.assertIn("лицензия «None» не годится", out)
        code, out = self.run_batch([dict(t, license=add_photos.TEACHER_LICENSE, author="A")])
        self.assertEqual(code, 1, out)
        self.assertIn("только с источником teacher", out)
        code, out = self.run_batch([dict(t, commons_file="File:X.jpg")], "--teacher")
        self.assertEqual(code, 1, out)
        self.assertIn("поле commons_file не нужно", out)
        code, out = self.run_batch([dict(t)], "--teacher")
        self.assertEqual(code, 0, out)
        g = self.reg()["mb-teach"]
        self.assertEqual(g["credit"], {"title": "архив преподавателя фотобаза.zip", "author": "прислал преподаватель",
                                       "license": add_photos.TEACHER_LICENSE, "licenseUrl": "", "sourceUrl": ""})
        self.assertEqual(g["source"], "teacher")
        self.assertNotIn("commonsFile", g)
        cr = json.loads((self.c / "photos" / "credits.json").read_text(encoding="utf-8"))["mb-teach"]
        self.assertEqual(cr["attribution"], f"прислал преподаватель · {add_photos.TEACHER_LICENSE} · архив преподавателя фотобаза.zip")
        self.assertEqual((cr["source"], cr["sourceFile"]), ("teacher", "мат плата/x.jpg"))

    def test_source_site(self):
        """Снимок с сайта не Commons (zeptobars.com): без commons_file, ссылка на статью, дубль по адресу картинки."""
        z = [{"kind": "pads", "rect": [0.0, 0.0, 1.0, 0.1], "status": "checked"}]
        t = {"file": "good.png", "id": "die-zepto", "base": "die", "subject": "Кристалл X", "zones": z,
             "source_site": "zeptobars.com", "author": "Zeptobars (Михаил Сваричевский)", "license": "CC BY 3.0",
             "license_url": "https://creativecommons.org/licenses/by/3.0/", "source_title": "X : weekend die-shot",
             "page_url": "https://zeptobars.com/en/read/X", "source_image": "https://s.zeptobars.com/X-HD.jpg"}
        code, out = self.run_batch([dict(t, source_site="example.com")])
        self.assertEqual(code, 1, out)
        self.assertIn("source_site «example.com»", out)
        code, out = self.run_batch([dict(t, page_url="https://evil.example/en/read/X")])
        self.assertEqual(code, 1, out)
        self.assertIn("page_url должен быть на сайте zeptobars.com", out)
        code, out = self.run_batch([dict(t, commons_file="File:X.jpg")])
        self.assertEqual(code, 1, out)
        self.assertIn("поле commons_file не нужно", out)
        code, out = self.run_batch([dict(t)])
        self.assertEqual(code, 0, out)
        g = self.reg()["die-zepto"]
        self.assertEqual(g["credit"]["sourceUrl"], "https://zeptobars.com/en/read/X")
        self.assertEqual(g["credit"]["title"], "X : weekend die-shot")
        self.assertEqual((g["sourceSite"], g["sourceImage"]), ("zeptobars.com", "https://s.zeptobars.com/X-HD.jpg"))
        self.assertNotIn("commonsFile", g)
        cr = json.loads((self.c / "photos" / "credits.json").read_text(encoding="utf-8"))["die-zepto"]
        self.assertEqual(cr["attribution"], "Zeptobars (Михаил Сваричевский) · CC BY 3.0 · Zeptobars (zeptobars.com)")
        noise(self.folder / "other.png", 11)
        code, out = self.run_batch([dict(t, file="other.png", id="die-zepto-2", source_image="https://s.zeptobars.com/X.jpg")])
        self.assertEqual(code, 1, out)
        self.assertIn("уже в реестре (die-zepto)", out)

    def test_licenses(self):
        n = add_photos.norm_license
        self.assertEqual(n("CC-BY-SA-3.0"), "CC BY-SA 3.0")
        self.assertEqual(n("cc by 2.5"), "CC BY 2.5")
        self.assertEqual(n("Public domain"), "PD")
        self.assertEqual(n("CC0 1.0"), "CC0")
        for bad in ("CC BY-NC 4.0", "CC BY-ND 2.0", "GFDL", "", "All rights reserved"):
            self.assertIsNone(n(bad), bad)

    def test_added_photo_feeds_pool_and_coverage(self):
        code, out = self.run_batch([self.photo("good.png", "Good board.jpg", id="mb-good")])
        self.assertEqual(code, 0, out)
        reg = json.loads((self.c / "media" / "photos.json").read_text(encoding="utf-8"))
        for z in reg["photos"]["mb-good"]["zones"]:
            z["status"] = "checked"
        from tools import pool as poolmod
        task = {"engine": "find", "pool": {"base": "mb", "mode": "all", "asks": [
            {"id": "dimm", "needZones": ["dimm"], "minCount": 2, "title": "Отметь все слоты DIMM.", "okText": "Верно."}]}}
        gen = poolmod.expand("t", task, reg["photos"], [])
        self.assertEqual([(i["photo"], sorted(a["targets"])) for i, a in gen], [("mb-good", ["dimm", "dimm_2"])])


if __name__ == "__main__":
    unittest.main()
