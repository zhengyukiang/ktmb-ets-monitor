import re
import string
import sys

import i18n

LANGS = ("zh", "en", "ms", "ja")
problems = []


def fields(s: str):
    return {f[1] for f in string.Formatter().parse(s) if f[1]}


for key, entry in i18n.STRINGS.items():
    for lang in LANGS:
        if lang not in entry:
            problems.append(f"MISSING {key}[{lang}]")
    if not all(l in entry for l in LANGS):
        continue
    base = fields(entry["zh"])
    for lang in LANGS[1:]:
        f = fields(entry[lang])
        if f != base:
            problems.append(f"PLACEHOLDER MISMATCH {key}: zh={sorted(base)} {lang}={sorted(f)}")
    # HTML tag balance
    for lang in LANGS:
        for tag in ("b", "code", "a"):
            o = len(re.findall(rf"<{tag}[ >]", entry[lang]))
            c = len(re.findall(rf"</{tag}>", entry[lang]))
            if o != c:
                problems.append(f"UNBALANCED <{tag}> {key}[{lang}] open={o} close={c}")

# actually format every string with dummy args
class Dummy(dict):
    def __missing__(self, k):
        return "X"

for key, entry in i18n.STRINGS.items():
    for lang in LANGS:
        try:
            entry[lang].format_map(Dummy())
        except Exception as e:
            problems.append(f"FORMAT ERROR {key}[{lang}]: {e}")

extra = set(i18n.STRINGS) - set(i18n.STRINGS)
print(f"keys={len(i18n.STRINGS)} langs={LANGS}")
print("tr_text fallback ok:", i18n.tr_text("xx", "btn_add"), "|", i18n.tr_text("ja", "btn_add"), "|", i18n.tr_text("ms", "btn_add"))
if problems:
    print("PROBLEMS:")
    for p in problems:
        print(" -", p)
    sys.exit(1)
print("ALL OK")
