"""Learn the weights in pii_names_weights.py: python scripts/train_names.py DATA

Uses the judgments' own training part (MIT licence) and the building half of the directory. Needs scikit-learn; the
finished tool doesn't.
"""
import base64
import json
import random
import re
import sys
import zlib
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import real_text as R  # noqa: E402

import pii_names  # noqa: E402
from pii_names import SIZE, Words, _core, _hash, candidate  # noqa: E402


def cases(data):
    for d in json.load(open(Path(data, "tab/echr_train.json"), encoding="utf-8")):
        spans = {(m["start_offset"], m["end_offset"]) for a in d["annotations"].values() for m in a["entity_mentions"] if m["entity_type"] == "PERSON"}
        yield d["text"], sorted(spans), 1.0
    for _, text, spans in R.directory(data, "build"):
        yield text, [(a, b) for a, b, k, _ in spans if k == "PERSON"], 1.0


# invented messages, so that it has seen business writing and not only court writing. {F} a first name, {L} a surname.
MESSAGES = """Hi {F}, please see the attached invoice.|Dear {F}, thank you for your email of last week.|Dear Mr {L}, we refer to your letter dated 4 May 2024.|Regards, {F}|Kind regards,\n{F} {L}\nPortfolio Manager|
Please ask {F} to approve the payment by Friday.|I spoke to {F} {L} about the claim yesterday.|{F} will join the call on Monday at 10:00.|The report was prepared by {F} {L} and checked by {F}.|Can you send this to {F} before the end of March?|
Thanks {F}, that works for me.|{F} {L} has been a member of the fund since 2009.|{F} and {F} will present to the Trustees in April.|As discussed with {F}, the fee is 1.2% a year.|My name is {F} and I would like to update my details.|This is {F} {L} from the Johannesburg office.|
Spoke with {F} from the Cape Town branch today.|Beneficiary: {F} {L}|Contact person: {F} {L}, Compliance Officer|Prepared for {F} {L}|Attendees: {F} {L}, {F} {L} and {F} {L}|Apologies: {F} {L}|Minutes taken by {F}.|{L} confirmed the numbers on Tuesday.|
The Investment Committee met on Thursday 12 June 2025.|Our Pretoria and Durban branches are closed on Monday.|The Fund returned 8.1% in January and 2.3% in February 2026.|Please note that the Annual General Meeting is in September.|Account statement for the period ending 31 December 2025.|
The Benchmark is the FTSE/JSE All Share Index.|Payment is due by 31 March 2026.|The amount is R1 250 000 and VAT is R187 500.|Dear Sir or Madam, please find our proposal attached.|Dear Client, your statement is ready.|Good morning, the Board Pack is on SharePoint.|
Bidders must submit the Tax Clearance Certificate by 15 August.|National Treasury published Instruction Note 3 in May.|Allan Gray, Coronation and Ninety One manage the equity portion.|The Reserve Bank kept the repo rate at 7%.|South Africa, Botswana and Namibia are included.|
Old Mutual and Sanlam raised their dividends in March.|We bought Naspers, Prosus and MTN on Wednesday.|Head of Risk: {F} {L}|Reply to {F} by email.|{F} has left the company.|Call {F} on Friday.|I am writing on behalf of my mother, {F} {L}.|Did {F} sign the mandate?|{L}, {F}|To: {F} {L}; {F} {L}"""


def spoken(people, rnd, copies=60):
    """The invented messages, with made-up people: a first name from one official and a surname from another."""
    lines = [m.strip("\n") for m in MESSAGES.split("|")]
    for _ in range(copies):
        for m in lines:
            text, spans = "", []
            for part in re.split(r"(\{F\} \{L\}|\{L\}, \{F\}|\{F\}|\{L\})", m):
                if part.startswith("{"):
                    new = part.replace("{F}", rnd.choice(people)[0]).replace("{L}", rnd.choice(people)[1])
                    spans.append((len(text), len(text) + len(new)))
                    part = new
                text += part
            yield text, spans, 1.0


def swapped(text, spans, people, rnd):
    """The same judgment with South African names in it: each name word becomes another one, the same one all through."""
    to, out, new, last = {}, "", [], 0
    for a, b in spans:
        if a < last:
            continue
        out += text[last:a]
        start = len(out)
        said = text[a:b]
        n = len(re.findall(r"[^\W\d_]{2,}", said))

        def put(m, k=[0], n=n):                                     # noqa: B006, B008
            w = m.group(0)
            if not w[0].isupper() or R.TITLES.fullmatch(w) or w.isupper():
                return w
            k[0] += 1
            return to.setdefault(w.lower(), rnd.choice(people)[0 if n > 1 and k[0] == 1 else 1])
        out += re.sub(r"[^\W\d_]{2,}(?:-[^\W\d_]+)*", put, said)
        new.append((start, len(out)))
        last = b
    return out + text[last:], new


def ordinary_words(data):
    """Words that at least four judgments or US company reports write in small letters. DATA/reports holds the reports, if there are any."""
    seen = Counter()
    for text, _, _ in cases(data):
        seen.update(set(re.findall(r"(?<![\w.@/-])[a-z]{2,}(?![\w@/])", text)))
    for p in sorted(Path(data, "reports").glob("*.txt"))[:120]:
        seen.update(set(re.findall(r"(?<![\w.@/-])[a-z]{2,}(?![\w@/])", p.read_text(encoding="utf-8", errors="replace"))))
    bits = bytearray(SIZE // 8)
    for x, k in seen.items():
        if k >= 4:
            bits[_hash(x) >> 3] |= 1 << (_hash(x) & 7)
    print(sum(k >= 4 for k in seen.values()), "ordinary words")
    return bytes(bits)


def main(data):
    bits = ordinary_words(data)
    pii_names._ordinary = bits
    rows, cols, y, wt, n = [], [], [], [], 0
    ordinary, whole = set(), set()                               # a word never seen in small letters may be somebody's name: its own weight is dropped
    rnd = random.Random(7)
    real = list(cases(data))
    officials = sorted({m for _, text, spans in R.directory(data, "build") for a, b, k, _ in spans if k == "PERSON" for m in [tuple(re.findall(r"[^\W\d_]{3,}(?:-[^\W\d_]+)*", text[a:b]))] if len(m) > 1})
    people = [(m[0], m[-1]) for m in officials]
    print(len(people), "officials' names to mix")
    made = [(*swapped(t, s, people, rnd), 1.0) for t, s, _ in real[:1014] if rnd.random() < 0.6] + list(spoken(people, rnd))
    for text, spans, weight in real + made:
        w = Words(text)
        ordinary |= w.plain
        inside = bytearray(len(text) + 1)
        for a, b in spans:
            inside[a:b] = b"\x01" * (b - a)
        for i, (a, _) in enumerate(w.spans):
            if not candidate(w, i) or R.TITLES.fullmatch(w.words[i]):
                continue
            f = set(w.features(i))
            whole.add(_core(w, i))
            cols += f
            rows += [n] * len(f)
            y.append(inside[a])
            wt.append(weight)
            n += 1
    X = csr_matrix((np.ones(len(cols), np.float32), (rows, cols)), shape=(n, SIZE))
    y = np.array(y)
    print(n, "capitalised words,", int(y.sum()), "of them in names")
    m = LogisticRegression(C=0.4, max_iter=300, solver="liblinear", class_weight={0: 1, 1: 1.5})
    m.fit(X, y, sample_weight=np.array(wt))
    c = m.coef_[0].copy()
    seen = np.asarray(X.sum(axis=0)).ravel()
    c[seen < 3] = 0                                            # a feature seen once or twice could be one person: leave it out
    keep = {_hash("w" + x) for x in ordinary}
    for x in whole - ordinary:
        if _hash("w" + x) not in keep:
            c[_hash("w" + x)] = 0
    q = np.clip(np.round(c * 32), -127, 127).astype(np.int8)
    bias = round(float(m.intercept_[0]) * 32)
    data_ = base64.b85encode(zlib.compress(q.tobytes(), 9)).decode()
    wrap = lambda x: "\n".join(f'    "{x[i:i + 150]}"' for i in range(0, len(x), 150))     # noqa: E731
    lines, words = wrap(data_), wrap(base64.b85encode(zlib.compress(bits, 9)).decode())
    (ROOT / "pii_names_weights.py").write_text(f'"""Made by scripts/train_names.py. Weights against hashed features: no names are in here."""\nBIAS = {bias}\nDATA = (\n{lines}\n)\nORDINARY = (\n{words}\n)\n')
    print(int((q != 0).sum()), "weights,", len(data_), "characters; right on training words:", round(float(((X @ q + bias > 0) == y).mean()), 4))


if __name__ == "__main__":
    main(sys.argv[1])
