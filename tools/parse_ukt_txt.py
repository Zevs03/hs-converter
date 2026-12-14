#!/usr/bin/env python3
"""Парсер текста "Митний тариф України (Групи 01-49)" (zakon.rada.gov.ua, версия для печати,
сохранённая в .txt) -> ukt_codes.json. Можно передать несколько файлов (Групи 01-49 и 50-97).

Запуск:
  python3 parse_ukt_txt.py out.json part1.txt [part2.txt ...]
"""
import json, re, sys

out = sys.argv[1]
files = sys.argv[2:]

RE_ENTRY = re.compile(r"^(\d{4})((?: \d{2}){0,3})\s+(?=[-\u0400-\u04FFA-Za-z\"«(])(.*)$")
RE_DASHONLY = re.compile(r"^((?:-\s?)+)(.+)$")
RE_FOOTNOTE = re.compile(r"^_{5,}")
RE_CAPTION = re.compile(r"^(РОЗДІЛ\s|[IVX]+\.\s+[А-ЯІЇЄҐA-Z])")
RE_HEADER = re.compile(r"^(Код\s+Назва\s+Ставки мита|преференційна\s+пільгова|ОВО$|Додаткові$)")
RE_NOISE = re.compile(r"^(\d\d\.\d\d\.\d{4}, \d\d:\d\d\s+Митний тариф|https://zakon\.rada\.gov\.ua)")
# хвост со ставками: 2-3 числа подряд + единица измерения / "-"
RE_TAIL = re.compile(r"(?:\s+|(?<=[^\d\s,.]))\d+(?:[,.]\d+)?\s+\d+(?:[,.]\d+)?(?:\s+\d+(?:[,.]\d+)?)?(?:\s+[^\d\s].{0,25})?\s*$")


def strip_tail(s):
    prev = None
    while prev != s:
        prev = s
        s = RE_TAIL.sub("", s).strip()
    return s


recs = {}
for path in files:
    in_table = False
    stack = {}          # depth -> text
    cur = None          # [code, depth, text]
    skip = False        # внутри сносок страницы

    def flush():
        global cur
        if not cur:
            return
        code, depth, text = cur
        text = strip_tail(re.sub(r"\s+", " ", text)).rstrip(":").strip()
        if not text:
            cur = None
            return
        stack[depth] = text
        for d in [d for d in stack if d > depth]:
            del stack[d]
        ctx = [stack[d] for d in sorted(stack) if d < depth]
        if code not in recs:
            r = {"code": code, "level": len(code), "ua": text}
            if ctx:
                r["ua_ctx"] = " › ".join(ctx)
            recs[code] = r
        cur = None

    for raw in open(path, encoding="utf-8"):
        line = raw.strip()
        if not line or RE_NOISE.match(line):
            continue
        if RE_HEADER.match(line):
            flush(); in_table = True; continue
        if re.match(r"^(Група \d{2}\s*$|Розділ [IVX]+)", line):
            flush(); in_table = False; stack.clear(); continue
        if not in_table:
            continue
        if RE_FOOTNOTE.match(line) or RE_CAPTION.match(line):
            flush(); skip = True; continue
        m = RE_ENTRY.match(line)
        if m:
            flush(); skip = False
            code = m.group(1) + m.group(2).replace(" ", "")
            rest = m.group(3)
            dm = re.match(r"^((?:-\s?)*)(.*)$", rest)
            depth = dm.group(1).count("-")
            if len(code) == 4:
                stack.clear()
            cur = [code, depth, dm.group(2)]
            continue
        if skip:
            continue
        m = RE_DASHONLY.match(line)
        if m:
            flush()
            depth = m.group(1).count("-")
            cur = [None, depth, m.group(2)]
            # безкодовая строка-родитель: пишем только в стек
            code_less = cur
            cur = None
            text = strip_tail(re.sub(r"\s+", " ", code_less[2])).rstrip(":").strip()
            # продолжение строки без кода может быть многострочным — склеим позже
            cur = ["", depth, code_less[2]]
            continue
        if cur is not None:
            cur[2] += " " + line
    flush()

# безкодовые записи (code == "") — были нужны только для стека
res = sorted((r for r in recs.values() if r["code"]), key=lambda x: x["code"])
with open(out, "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, separators=(",", ":"))
by = {}
for r in res:
    by[r["level"]] = by.get(r["level"], 0) + 1
print(f"{len(res)} кодов -> {out}; {dict(sorted(by.items()))}", file=sys.stderr)
