#!/usr/bin/env python3
"""Склейка всех источников в один codes.json.

  python3 build_all.py --cn cn_codes.json --ukt ukt.json [--hs codes_hs6_base.json] --out codes.json

Источники:
  cn_codes.json   — parse_cn_rdf.py  (EN/PL/DE, коды 2/4/6/8, контекст родителей)
  ukt.json        — parse_ukt_txt.py (UA, коды 4/6/8/10)
  codes_hs6_base  — (необязательно) база HS на английском, заполняет дыры в 2/4/6 знаках

Формат записи:
  code, level, parent, cn8 (для 10-значных), en/pl/de/ua  — собственное описание
  en_ctx/pl_ctx/de_ctx/ua_ctx — описания родителей (для поиска: "Other" без родителя бесполезно)
"""
import argparse, json, sys

ap = argparse.ArgumentParser()
ap.add_argument("--cn", required=True)
ap.add_argument("--ukt", nargs="+", required=True)
ap.add_argument("--hs")
ap.add_argument("--synonyms", nargs="*", default=[], help="один или несколько synonyms*.json: {\"8542\": [\"озу\"]}; списки по одному ключу склеиваются")
ap.add_argument("--ua-fill", help="ua_fill.json {code: ukrainian}: переводы для 2/4/6-знаков без украинского текста")
ap.add_argument("--tr-fill", help="tr_fill.json {code: {pl: .., de: ..}}: переводы EN->PL/DE для 4/6-знаков без текста в EU CN")
ap.add_argument("--out", default="codes.json")
a = ap.parse_args()

db = {}


def put(r, overwrite=False):
    d = db.setdefault(r["code"], {"code": r["code"], "level": r["level"]})
    for k, v in r.items():
        if k in ("code", "level"):
            continue
        if overwrite or k not in d:
            d[k] = v


if a.hs:
    for r in json.load(open(a.hs, encoding="utf-8")):
        put({"code": r["code"], "level": r["level"], "en": r["en"]})
for r in json.load(open(a.cn, encoding="utf-8")):
    put(r, overwrite=True)
for p in a.ukt:
    for r in json.load(open(p, encoding="utf-8")):
        put(r, overwrite=True)

# 10-значные коды УКТ ЗЕД: EN/PL/DE читаются на сайте из узла cn8, здесь только ссылка
for c, r in db.items():
    if r["level"] == 10:
        r["cn8"] = c[:8]

# 8-значные CN: украинский текст берём у дочерней записи code+"00"
for c, r in db.items():
    if r["level"] == 8 and "ua" not in r:
        ch = db.get(c + "00")
        if ch and "ua" in ch:
            r["ua"] = ch["ua"]
            if "ua_ctx" in ch:
                r["ua_ctx"] = ch["ua_ctx"]

# переводы заголовков, которых нет в УКТ ЗЕД (только там, где ua отсутствует)
if a.ua_fill:
    for k, v in json.load(open(a.ua_fill, encoding="utf-8")).items():
        if k in db and "ua" not in db[k]:
            db[k]["ua"] = v

# переводы PL/DE (только там, где текста нет)
if a.tr_fill:
    for k, v in json.load(open(a.tr_fill, encoding="utf-8")).items():
        if k in db:
            for l, t in v.items():
                if l not in db[k]:
                    db[k][l] = t

# parent = ближайший существующий префикс
for c, r in db.items():
    if "parent" in r and r["parent"] in db:
        continue
    r.pop("parent", None)
    for l in (8, 6, 4, 2):
        if l < len(c) and c[:l] in db:
            r["parent"] = c[:l]
            break

# синонимы: kw хранится только на определяющем узле, потомки наследуют на сайте
syn = {}
for p in a.synonyms:
    for k, v in json.load(open(p, encoding="utf-8")).items():
        if k.startswith("_"):
            continue
        words = v if isinstance(v, list) else [v]
        syn.setdefault(k.replace(" ", ""), []).extend(words)
unknown = [k for k in syn if k not in db]
if unknown:
    print(f"ВНИМАНИЕ: синонимы для несуществующих кодов: {unknown[:10]}", file=sys.stderr)
for k, words in syn.items():
    if k in db:
        seen, out = set(), []
        for w in words:
            if w.lower() not in seen:
                seen.add(w.lower()); out.append(w)
        if out:
            db[k]["kw"] = ", ".join(out)

items = sorted(db.values(), key=lambda x: x["code"])
json.dump(items, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

by, cov = {}, {}
for r in items:
    by[r["level"]] = by.get(r["level"], 0) + 1
    for l in ("ua", "en", "pl", "de"):
        if l in r:
            cov[l] = cov.get(l, 0) + 1
print(f"Всего: {len(items)} -> {a.out}\nПо уровням: {dict(sorted(by.items()))}\nС описанием: {cov}", file=sys.stderr)
