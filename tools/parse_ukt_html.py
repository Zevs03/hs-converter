#!/usr/bin/env python3
"""Парсер HTML "Митний тариф України (Групи 50-97)" (zakon.rada.gov.ua) -> ukt_5097.json

Запуск: python3 parse_ukt_html.py out.json file.htm
Формат вывода тот же, что у parse_ukt_txt.py.
"""
import html, json, re, sys

out, path = sys.argv[1], sys.argv[2]
s = open(path, encoding="utf-8", errors="replace").read()

RE_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
RE_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
RE_CODE = re.compile(r"^(\d{4})((?: \d{2}){0,3})$")


def text(c):
    c = re.sub(r"<br\s*/?>", " ", c)
    c = re.sub(r"<[^>]+>", "", c)
    return re.sub(r"\s+", " ", html.unescape(c).replace("\xa0", " ")).strip()


recs, stack = {}, {}
for row in RE_ROW.findall(s):
    cells = [text(c) for c in RE_CELL.findall(row)]
    if len(cells) < 2:
        continue
    code_raw, name = cells[0], cells[1]
    if not name or name in ("Назва",) or code_raw == "Код":
        continue
    m = RE_CODE.match(code_raw)
    dm = re.match(r"^((?:-\s?)*)(.*)$", name)
    depth, body = dm.group(1).count("-"), dm.group(2).strip().rstrip(":").strip()
    if not body:
        continue
    if code_raw and not m:
        continue  # подписи/сноски
    if m and len(code_raw.replace(" ", "")) == 4:
        stack.clear()
    stack[depth] = body
    for d in [d for d in stack if d > depth]:
        del stack[d]
    if m:
        code = code_raw.replace(" ", "")
        ctx = [stack[d] for d in sorted(stack) if d < depth]
        r = {"code": code, "level": len(code), "ua": body}
        if ctx:
            r["ua_ctx"] = " › ".join(ctx)
        recs.setdefault(code, r)

res = sorted(recs.values(), key=lambda x: x["code"])
json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
by = {}
for r in res:
    by[r["level"]] = by.get(r["level"], 0) + 1
print(f"{len(res)} кодов -> {out}; {dict(sorted(by.items()))}; группы {res[0]['code'][:2]}..{res[-1]['code'][:2]}", file=sys.stderr)
