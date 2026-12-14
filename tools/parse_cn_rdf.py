#!/usr/bin/env python3
"""Парсер Eurostat CN SKOS-AP RDF (ESTAT-CN2026-skos-ap-eu.rdf) -> cn_codes.json

Для каждого кода (2/4/6/8 знаков) берёт описания на нужных языках и контекст
(описания родителей: "Other" без родителя бесполезно для поиска).

Запуск:
  python3 parse_cn_rdf.py ESTAT-CN2026-skos-ap-eu.rdf cn_codes.json [en,pl,de]
"""
import html, json, re, sys

src, out = sys.argv[1], sys.argv[2]
langs = (sys.argv[3] if len(sys.argv) > 3 else "en,pl,de").split(",")

SK = r'xmlns="http://www\.w3\.org/2004/02/skos/core#"'
RE_ID = re.compile(r'<identifier xmlns="http://purl\.org/dc/elements/1\.1/">(\d+)</identifier>')
RE_NOT = re.compile(r'<notation ' + SK + r'>([^<]*)</notation>')
RE_ALT = re.compile(r'<altLabel ' + SK + r' xml:lang="(\w+)">([^<]*)</altLabel>')
RE_PREF = re.compile(r'<prefLabel ' + SK + r' xml:lang="(\w+)">([^<]*)</prefLabel>')
RE_BROADER = re.compile(r'<broader [^>]*rdf:resource="[^"]*/(\d+)"')
RE_ABOUT = re.compile(r'<rdf:Description rdf:about="[^"]*/(\d+)"')

nodes = {}  # rdf id -> {code|None, labels, broader}


def clean(t):
    return re.sub(r"^(?:-\s*)+", "", html.unescape(t)).strip()


def handle(block):
    if "skos/core#Concept" not in block or not RE_ID.search(block):
        return
    rid = RE_ABOUT.search(block).group(1)
    m = RE_NOT.search(block)
    digits = re.sub(r"\s", "", m.group(1)) if m else None
    if digits is not None and not digits.isdigit():
        digits = None  # разделы (I, II...) — только как контекст не нужны
        is_section = True
    else:
        is_section = False
    alt = {l: t for l, t in RE_ALT.findall(block) if l in langs}
    pref = {l: t for l, t in RE_PREF.findall(block) if l in langs}
    labels = {}
    for l in langs:
        t = alt.get(l)
        if t is None and l in pref:
            t = pref[l].split(" - ", 1)[-1]
        if t:
            labels[l] = clean(t)
    b = RE_BROADER.search(block)
    nodes[rid] = {"code": digits, "sec": is_section, "labels": labels,
                  "broader": b.group(1) if b else None}


buf = []
with open(src, encoding="utf-8") as f:
    for line in f:
        if line.startswith("<rdf:Description "):
            buf = [line]
        elif buf:
            buf.append(line)
            if line.startswith("</rdf:Description>"):
                handle("".join(buf))
                buf = []


def ancestors(n):
    """Цепочка предков (от верхнего к ближайшему), без глав (2 знака) и разделов."""
    chain, seen = [], set()
    cur = nodes.get(n["broader"]) if n["broader"] else None
    while cur and id(cur) not in seen:
        seen.add(id(cur))
        if not cur["sec"] and not (cur["code"] and len(cur["code"]) == 2):
            chain.append(cur)
        cur = nodes.get(cur["broader"]) if cur["broader"] else None
    return list(reversed(chain))


merged = {}
for n in nodes.values():
    code = n["code"]
    if not code or not n["labels"]:
        continue
    rec = merged.get(code)
    if rec is None:
        rec = {"code": code, "level": len(code)}
        merged[code] = rec
    for l, t in n["labels"].items():
        rec.setdefault(l, t)
    anc = ancestors(n)
    for l in langs:
        ctx = [a["labels"][l] for a in anc if l in a["labels"]]
        if ctx and f"{l}_ctx" not in rec:
            rec[f"{l}_ctx"] = " › ".join(ctx)
    # родитель: ближайший предок с кодом
    for a in reversed(anc):
        if a["code"]:
            rec.setdefault("parent", a["code"])
            break

res = sorted(merged.values(), key=lambda x: x["code"])
with open(out, "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, separators=(",", ":"))

by = {}
for r in res:
    by[r["level"]] = by.get(r["level"], 0) + 1
print(f"{len(res)} кодов -> {out}; по длине кода: {dict(sorted(by.items()))}", file=sys.stderr)
