#!/usr/bin/env python3
"""Обновление codes.json: скачать/взять источники -> распарсить -> проверить -> собрать.

  python3 tools/update_codes.py            # запуск из корня репозитория

Источники и их URL — в tools/sources.json. Если url пуст, берётся файл из sources/ (cn.*, ukt_1_49.*, ukt_50_97.*).
Новый codes.json записывается ТОЛЬКО если прошёл проверки (иначе код выхода 1 и старый файл остаётся).
"""
import glob, json, os, shutil, subprocess, sys, tempfile, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
OUT = ROOT / "codes.json"
cfg = json.load(open(TOOLS / "sources.json", encoding="utf-8"))
work = Path(tempfile.mkdtemp(prefix="hs_"))


def fail(msg):
    print("ОШИБКА:", msg, file=sys.stderr)
    shutil.rmtree(work, ignore_errors=True)
    sys.exit(1)


def fetch(name):
    """Возвращает путь к локальному файлу источника."""
    c = cfg[name]
    if c.get("url") and "{year}" in c["url"]:
        # версия с годом в URL (CN выходит заранее на следующий год): пробуем следующий, текущий, прошлый
        import datetime
        y = datetime.date.today().year
        for yy in (y + 1, y, y - 1):
            u = c["url"].replace("{year}", str(yy))
            try:
                urllib.request.urlopen(urllib.request.Request(u, method="HEAD", headers={"User-Agent": "Mozilla/5.0"}), timeout=60).close()
                c = dict(c, url=u)
                print(f"{name}: найден файл за {yy} год", file=sys.stderr)
                break
            except Exception:
                continue
        else:
            fail(f"{name}: ни за один из годов {y+1}/{y}/{y-1} URL не открылся")
    if c.get("url"):
        ext = Path(c["url"].split("?")[0]).suffix.lower()
        if ext not in (".rdf", ".zip", ".rar", ".htm", ".html", ".txt"):
            ext = ".htm" if name.startswith("ukt") else ""
        dst = work / (name + ext)
        print(f"Скачиваю {name}: {c['url']}", file=sys.stderr)
        req = urllib.request.Request(c["url"], headers={"User-Agent": "Mozilla/5.0 (hs-converter updater)"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r, open(dst, "wb") as f:
                shutil.copyfileobj(r, f)
        except Exception as e:
            fail(f"не удалось скачать {name}: {e}")
        return dst
    cands = sorted(glob.glob(str(ROOT / (c["file"] + "*"))))
    if not cands:
        fail(f"нет источника {name}: задайте url в tools/sources.json или положите файл {c['file']}.* в sources/")
    return Path(cands[0])


def extract_rdf(p):
    if p.suffix.lower() in (".rdf", ".txt", ".xml"):
        return p
    dst = work / "cn.rdf"
    if p.suffix.lower() == ".zip":
        with zipfile.ZipFile(p) as z:
            n = max(z.infolist(), key=lambda i: i.file_size)
            with z.open(n) as s, open(dst, "wb") as f:
                shutil.copyfileobj(s, f, 1 << 20)
    elif p.suffix.lower() == ".rar":
        from unrar.cffi import rarfile  # pip install unrar-cffi
        r = rarfile.RarFile(str(p))
        n = max(r.infolist(), key=lambda i: i.file_size).filename
        with r.open(n) as s, open(dst, "wb") as f:
            while True:
                b = s.read(1 << 20)
                if not b:
                    break
                f.write(b)
    else:
        return p
    return dst


def run(*args):
    r = subprocess.run([sys.executable, "-I", *map(str, args)], capture_output=True, text=True)
    sys.stderr.write(r.stderr)
    if r.returncode:
        fail(f"{args[0]} завершился с ошибкой")


# 1) CN (ЕС)
cn_json = work / "cn.json"
run(TOOLS / "parse_cn_rdf.py", extract_rdf(fetch("cn")), cn_json, "en,pl,de")

# 2) УКТ ЗЕД (две части)
ukt = []
for name in ("ukt_1_49", "ukt_50_97"):
    p = fetch(name)
    o = work / (name + ".json")
    parser = "parse_ukt_html.py" if p.suffix.lower() in (".htm", ".html") else "parse_ukt_txt.py"
    run(TOOLS / parser, o, p)
    ukt.append(o)

# 3) сборка
new = work / "codes.json"
cmd = [TOOLS / "build_all.py", "--cn", cn_json, "--ukt", *ukt, "--hs", TOOLS / "hs6_base.json", "--out", new]
syn_files = [ROOT / n for n in ("synonyms.json", "synonyms_manual.json") if (ROOT / n).exists()]
if syn_files:
    cmd += ["--synonyms", *syn_files]
if (ROOT / "tr_fill.json").exists():
    cmd += ["--tr-fill", ROOT / "tr_fill.json"]
if (ROOT / "ua_fill.json").exists():
    cmd += ["--ua-fill", ROOT / "ua_fill.json"]
run(*cmd)

# 4) проверки: нельзя катить сильно «похудевшую» или сломанную базу
d = json.load(open(new, encoding="utf-8"))
by = {}
for r in d:
    by[r["level"]] = by.get(r["level"], 0) + 1
for lvl, minimum in ((2, 90), (4, 1100), (6, 5000), (8, 9000), (10, 9000)):
    if by.get(lvl, 0) < minimum:
        fail(f"уровень {lvl}: {by.get(lvl, 0)} кодов, ожидалось не меньше {minimum} (изменился формат источника?)")
ua = sum(1 for r in d if "ua" in r)
if ua < 12000:
    fail(f"украинских описаний только {ua} (ожидалось >12000)")
if OUT.exists():
    old = json.load(open(OUT, encoding="utf-8"))
    if len(d) < 0.95 * len(old):
        fail(f"кодов стало {len(d)} против {len(old)} — падение больше 5%, проверьте источники вручную")
    oc, nc = {r["code"] for r in old}, {r["code"] for r in d}
    print(f"Изменения: +{len(nc - oc)} новых кодов, −{len(oc - nc)} исчезло", file=sys.stderr)

shutil.copyfile(new, OUT)
shutil.rmtree(work, ignore_errors=True)
print(f"OK: {len(d)} кодов -> {OUT}", file=sys.stderr)
