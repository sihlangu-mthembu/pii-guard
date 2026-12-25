"""Score a detector on real text: python scripts/real_text.py DATA build|held [rules|presidio] [SHOW]

DATA holds dir/ (gov.za contact directory pages), tab/ (Text Anonymization Benchmark) and mner/ (MasakhaNER).
See real/PLAN.md. Set PII_PATH to score another version of pii_guard.
"""
import hashlib
import html
import json
import os
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.environ.get("PII_PATH") or str(Path(__file__).resolve().parents[1]))

FIELD = {"phone": "PHONE", "fax": "PHONE", "cell": "PHONE", "mobile": "PHONE", "email": "EMAIL", "postal-address": "POSTAL", "street-address": "STREET"}


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\xa0", " ").split())


def directory(data, side):
    """Each page as the text a person sees, with where each name, number and address is. The answers are the page's own fields."""
    for p in sorted(Path(data, "dir").glob("*.htm")):
        section = p.name.split("__")[0]
        if (int(hashlib.sha256(section.encode()).hexdigest(), 16) % 2 == 1) != (side == "held"):
            continue
        x = p.read_text(encoding="utf-8", errors="replace")
        i = x.find('id="block-eco-omega-system-main"')
        x = x[i:] if i > 0 else x
        text, spans = "", []
        token = re.compile(r'<div class="field field-(?:-name-field|name-field)-([\w-]+?)(?: [^"]*)?">|<div class="field__item">(.*?)</div>|<h2>(.*?)</h2>', re.S)
        field = ""
        for m in token.finditer(x):
            if m[1]:
                field = m[1]
                text += {"postal-address": "Postal address", "street-address": "Street address"}.get(field, field.capitalize()) + ": "
            elif m[3]:
                post, _, name = m[3].partition("</span>")
                name = clean(name).lstrip(": ").strip()
                text += clean(post) + ": "
                if name:
                    # "Tsakani Maluleke, Ms" and "Given Moimana (Acting), Cllr": the name is what stands before the title
                    who = re.sub(r"\s*\([^)]*\)", "", name.rsplit(",", 1)[0]).strip()
                    a = text.__len__()
                    text += name + "\n"
                    if who and len(who.split()) > 1 and not re.search(r"\b(?:vacant|office|helpline|centre|general|enquiries|unit|desk|line|department|media|contact|customer|admin\w*|call|switchboard|reception)\b", who, re.I):
                        spans.append((a, a + len(who), "PERSON", who))
            elif m[2] is not None:
                v = clean(m[2])
                kind = FIELD.get(field)
                if v:
                    a = len(text)
                    text += v + "\n"
                    if kind == "PHONE":
                        for n in re.finditer(r"(?:\+?27[\s()-]*\(?0?\)?|\(?0)[\s()-]*\d(?:[\s()/-]*\d){8}(?!\d)", v):
                            if re.search(r"\+\s*[\d ]*$|\b00\s*[1-9][\d ]*$|\d$", v[:n.start()]):
                                continue                             # the tail of another country's number
                            spans.append((a + n.start(), a + n.end(), "PHONE", n.group(0)))
                    elif kind == "EMAIL":
                        for n in re.finditer(r"[^\s;,/<>()]+@[^\s;,/<>()]+", v):
                            spans.append((a + n.start(), a + n.end(), "EMAIL", n.group(0)))
                    elif kind == "POSTAL":
                        for n in re.finditer(r"(?:P\.?\s?O\.?\s*Box|Private\s+Bag|Privaatsak|Posbus)\s*[A-Z]{0,3}\s?\d+", v, re.I):
                            spans.append((a + n.start(), a + n.end(), "POSTAL", n.group(0)))
        yield p.name, text, spans


def judgments(data, side):
    files = ["echr_test.json"] if side == "held" else ["echr_dev.json"]
    for f in files:
        for d in json.load(open(Path(data, "tab", f), encoding="utf-8")):
            spans, seen = [], set()
            for ann in d["annotations"].values():                 # several people marked some cases: anything one of them marked counts
                for m in ann["entity_mentions"]:
                    k = (m["start_offset"], m["end_offset"])
                    if k not in seen:
                        seen.add(k)
                        spans.append((*k, m["entity_type"] + ("!" if m["identifier_type"] == "DIRECT" else ""), m["span_text"]))
            yield d["doc_id"], d["text"], spans


def news(data, side):
    for lang in ("zul", "xho", "tsn"):
        text, spans, open_, n = "", [], None, 0
        for ln in [*open(Path(data, "mner/MasakhaNER2.0/data", lang, ("test" if side == "held" else "dev") + ".txt"), encoding="utf-8"), "\n"]:
            ln = ln.rstrip("\n")
            w, tag = ln.rsplit(" ", 1) if ln else ("", "O")
            if tag[2:] != "PER" or tag[0] == "B":
                if open_ is not None:
                    spans.append((open_, len(text.rstrip()), "PERSON", text[open_:].rstrip()))
                    open_ = None
            if not ln:
                text += "\n"
                n += 1
                if n % 40 == 0:                                    # forty sentences to a page
                    yield f"{lang}{n}", text, spans
                    text, spans = "", []
                continue
            if tag == "B-PER":
                open_ = len(text)
            text += w + " "
        if text.strip():
            yield f"{lang}{n}", text, spans


# only what carries information: a missed comma or a title such as Mr is not a leak
TITLES = re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Dr|Prof|Professor|Judge|Sir|Adv|Rev|Cllr|MEC|Hon)\b\.?|\([^)]*\)|['\u2019]s\b")


def need(text, a, b):
    skip = {i for m in TITLES.finditer(text, a, b) for i in range(m.start(), m.end())}
    return [i for i in range(a, b) if text[i].isalnum() and i not in skip]


def covered(text, found):
    c = bytearray(len(text))
    for _, a, b, *_ in found:
        c[a:b] = b"\x01" * (b - a)
    return c


def share(a, b):
    return f"{a:,} of {b:,} ({a / b:.1%})" if b else "0 of 0"


def main(data, side, which="rules", show=0):
    from pii_guard import detect
    find = lambda t: detect(t) if which == "rules" else detect(t, detector=which)     # noqa: E731
    c, bad, chars, took = Counter(), [], 0, 0.0

    def run(source, items, only=None):
        nonlocal chars, took
        for _name, text, spans in items:
            t0 = time.time()
            found = find(text)
            took += time.time() - t0
            chars += len(text)
            cov = covered(text, found)
            for a, b, kind, value in spans:
                k = kind.rstrip("!")
                want = need(text, a, b)
                if not want or (only and k not in only):
                    continue
                hit = all(cov[i] for i in want)
                for key in {k, kind}:
                    c[f"{source} {key}"] += 1
                    c[f"{source} {key} caught"] += hit
                if not hit:
                    bad.append((source, kind, value, text[max(0, a - 30):b + 20].replace("\n", "/")))
            # false alarms: masked as a name, and nobody marked a person there
            people = [(a, b) for a, b, k, _ in spans if k.rstrip("!") == "PERSON"]
            anything = bytearray(len(text))
            for a, b, *_ in spans:
                anything[a:b] = b"\x01" * (b - a)
            for kind, a, b, *_ in found:
                if kind in ("NAME", "PERSON"):
                    c[f"{source} masked as name"] += 1
                    ok = any(a < y and x < b for x, y in people)
                    c[f"{source} masked as name, right"] += ok
                    if not ok:
                        bad.append((source, "FALSE", text[a:b], text[max(0, a - 30):b + 20].replace("\n", "/")))
            for m in re.finditer(r"[^\W\d_]+", text):
                if not any(anything[m.start():m.end()]):
                    c[f"{source} plain words"] += 1
                    c[f"{source} plain words masked"] += any(cov[m.start():m.end()])

    run("directory", directory(data, side))
    run("judgments", judgments(data, side))
    run("news", news(data, side))
    # planted: real judgments, invented numbers that pass their own checks
    rnd = random.Random(11)
    for _name, text, _ in list(judgments(data, side)):
        for kind, s, v in plants(rnd):
            i = text.find(". ", rnd.randrange(0, max(1, len(text) - 500))) + 2
            t = text[i:i + 300]
            t = t + " " + s + " " + text[i + 300:i + 500]
            a = t.index(s) + s.index(v)
            c[f"planted {kind}"] += 1
            cov = covered(t, find(t))
            hit = all(cov[j] for j in range(a, a + len(v)) if v[j - a].isalnum())
            c[f"planted {kind} caught"] += hit
            if not hit:
                bad.append(("planted", kind, v, s))
    s = lambda k: share(c[k + " caught"], c[k])                   # noqa: E731
    print(f"{side}, {which}")
    print("1. phone and fax numbers: ", s("directory PHONE"))
    print("2. email addresses:       ", s("directory EMAIL"))
    print("3. officials' names:      ", s("directory PERSON"))
    print("4. PO Box, Private Bag:   ", s("directory POSTAL"))
    print("5. judgments, the person: ", s("judgments PERSON!"))
    print("6. judgments, every name: ", s("judgments PERSON"))
    print("7. judgments, case no.:   ", s("judgments CODE!"))
    print("8. news names:            ", s("news PERSON"))
    print("9. masked names that are people, judgments:", share(c["judgments masked as name, right"], c["judgments masked as name"]), "| news", share(c["news masked as name, right"], c["news masked as name"]))
    print("10. plain words masked: judgments", share(c["judgments plain words masked"], c["judgments plain words"]), "| news", share(c["news plain words masked"], c["news plain words"]),
          "| both", share(c["judgments plain words masked"] + c["news plain words masked"], c["judgments plain words"] + c["news plain words"]))
    print("11. planted: ID", s("planted ID"), "| card", s("planted CARD"), "| bank account", s("planted BANK"))
    print(f"12. {took / chars * 1e6:.1f} seconds a million characters ({chars:,} read)")
    if show:
        rnd.shuffle(bad)
        for k in sorted({b[:2] for b in bad}):
            print("--", *k, sum(b[:2] == k for b in bad))
            for b in [b for b in bad if b[:2] == k][:show]:
                print("    ", repr(b[2]), "|", b[3])
    return c


def luhn(d):
    t = sum(sum(divmod(int(ch) * (2 if i % 2 == 0 else 1), 10)) for i, ch in enumerate(reversed(d)))
    return d + str(-t % 10)


def plants(rnd):
    d = f"{rnd.randrange(40, 100):02d}{rnd.randrange(1, 13):02d}{rnd.randrange(1, 29):02d}{rnd.randrange(10000):04d}0{rnd.choice('89')}"
    sid = luhn(d)
    sid = rnd.choice([sid, f"{sid[:6]} {sid[6:10]} {sid[10:]}", f"{sid[:6]} {sid[6:10]} {sid[10:12]} {sid[12]}"])
    card = luhn(rnd.choice("45") + "".join(rnd.choice("0123456789") for _ in range(14)))
    card = rnd.choice([card, " ".join(card[i:i + 4] for i in range(0, 16, 4)), "-".join(card[i:i + 4] for i in range(0, 16, 4))])
    acc = "".join([rnd.choice("123456789")] + [rnd.choice("0123456789") for _ in range(rnd.choice([8, 9, 10]))])
    return [("ID", rnd.choice(["Identity number {}.", "ID: {}", "(ID no. {})", "born, {}, and"]).format(sid), sid), ("CARD", rnd.choice(["paid with card {}.", "Card no: {}", "{} was charged"]).format(card), card),
            ("BANK", rnd.choice(["Account number: {}", "into account no. {} at the bank", "FNB acc {}", "bank account {}"]).format(acc), acc)]


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "rules", int(sys.argv[4]) if len(sys.argv) > 4 else 0)
