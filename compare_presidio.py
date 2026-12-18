"""Compare pii-guard with Microsoft Presidio, and test a hybrid of the two.

pii-guard is rule-based (checksummed SA IDs and cards, SA phone formats, a name list).
Microsoft Presidio adds a named-entity recognition model (spaCy) that can find names
that aren't on any list. 
The third system extends Presidio with two custom recognisers built from pii-guard:
a South African ID recogniser (birth date + Luhn check) and the SA name list.

Usage:
    pip install presidio-analyzer && python -m spacy download en_core_web_lg
    python compare_presidio.py      -> reports/presidio_comparison.md
"""

import json
import pathlib
import re
from collections.abc import Callable
from typing import Any

from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
from presidio_analyzer.predefined_recognizers import PhoneRecognizer

from pii_guard import DEFAULT_NAMES, detect, valid_sa_id

ROOT = pathlib.Path(__file__).resolve().parent
TYPES = ["SA_ID", "CARD", "PHONE", "EMAIL", "NAME"]
# Presidio entity -> pii-guard type. Presidio has no South African ID recogniser.
PRESIDIO_MAP = {"PERSON": "NAME", "EMAIL_ADDRESS": "EMAIL", "PHONE_NUMBER": "PHONE", "CREDIT_CARD": "CARD"}

analyzer = AnalyzerEngine()
# Give Presidio a fair chance on SA numbers: parse phone numbers as South African.
analyzer.registry.remove_recognizer("PhoneRecognizer")
analyzer.registry.add_recognizer(PhoneRecognizer(supported_regions=("ZA",)))


class SouthAfricanIdRecognizer(PatternRecognizer):
    """Presidio recogniser for SA ID numbers: 13 digits, a real birth date and a valid Luhn check digit."""

    def __init__(self) -> None:
        super().__init__(supported_entity="ZA_ID_NUMBER", name="SouthAfricanIdRecognizer",
                         patterns=[Pattern("za_id", r"(?<!\d)\d{6} ?\d{4} ?\d{3}(?!\d)", 0.5)],
                         context=["id", "identity", "id number"])

    def validate_result(self, pattern_text: str) -> bool:
        return valid_sa_id(re.sub(r"\D", "", pattern_text))


# A second analyzer: Presidio extended with South African recognisers.
extended = AnalyzerEngine()
extended.registry.remove_recognizer("PhoneRecognizer")
extended.registry.add_recognizer(PhoneRecognizer(supported_regions=("ZA",)))
extended.registry.add_recognizer(SouthAfricanIdRecognizer())
# SA name list: case-sensitive whole words, never inside an email address.
NAME_RX = r"(?<![\w.@])(?:" + "|".join(map(re.escape, DEFAULT_NAMES)) + r")(?![\w@])"
extended.registry.add_recognizer(PatternRecognizer(supported_entity="PERSON", name="SaNameList",
                                                   patterns=[Pattern("sa_names", NAME_RX, 0.6)],
                                                   global_regex_flags=re.DOTALL | re.MULTILINE))
EXT_MAP = dict(PRESIDIO_MAP, ZA_ID_NUMBER="SA_ID")


def key(kind: str, value: str) -> tuple[str, str]:
    return (kind, re.sub(r"\D", "", value) if kind in ("SA_ID", "CARD", "PHONE") else value)


def presidio(text: str) -> set:
    found = set()
    for r in analyzer.analyze(text=text, language="en", entities=list(PRESIDIO_MAP), score_threshold=0.4):
        found.add(key(PRESIDIO_MAP[r.entity_type], text[r.start:r.end]))
    return found


def guard(text: str) -> set:
    return {key(k, v) for k, _, _, v in detect(text)}


def presidio_extended(text: str) -> set:
    results = extended.analyze(text=text, language="en", entities=list(EXT_MAP), score_threshold=0.4)
    ids = [r for r in results if r.entity_type == "ZA_ID_NUMBER"]
    found = set()
    for r in results:
        # A valid SA ID also passes the card checksum: an ID span wins over a card match on the same digits.
        if r.entity_type == "CREDIT_CARD" and any(i.start <= r.start and r.end <= i.end for i in ids):
            continue
        found.add(key(EXT_MAP[r.entity_type], text[r.start:r.end]))
    return found


def score(
    fn: Callable[[str], set[tuple[str, str]]],
    cases: list[dict[str, Any]],
) -> tuple[int, int, int, dict[str, list[int]], list[tuple[str, str, tuple[str, str]]]]:
    tp = fp = miss = 0
    per = {t: [0, 0, 0] for t in TYPES}
    errors: list[tuple[str, str, tuple[str, str]]] = []
    for c in cases:
        exp = {key(k, v) for k, v in c["expected"]}
        got = fn(c["text"])
        for item in exp & got:
            tp += 1
            per[item[0]][0] += 1
        for item in got - exp:
            fp += 1
            per[item[0]][1] += 1
            errors.append((c["id"], "false alarm", item))
        for item in exp - got:
            miss += 1
            per[item[0]][2] += 1
            errors.append((c["id"], "missed", item))
    return tp, fp, miss, per, errors


def pct(a: int, b: int) -> str:
    return f"{a / b:.0%}" if b else "n/a"


cases = [json.loads(line) for line in open(ROOT / "data" / "test_cases.jsonl", encoding="utf-8")]
systems = [("pii-guard (rules)", guard), ("Microsoft Presidio", presidio), ("Presidio + my SA recognisers", presidio_extended)]
results = {name: score(fn, cases) for name, fn in systems}

lines = ["# pii-guard vs Microsoft Presidio", "",
         f"Same {len(cases)} labelled test sentences as `evaluate.py`, including the traps (reference numbers that fail "
         "the checksum, money amounts, \"grace period\"). Presidio 2.x with spaCy `en_core_web_lg`, phone numbers "
         "parsed as South African, score threshold 0.4. Small test set: treat the differences as indicative.", "",
         "| System | Found | False alarms | Missed | Precision | Recall |", "| --- | --- | --- | --- | --- | --- |"]
for name, (tp, fp, miss, _per, _errs) in results.items():
    lines.append(f"| {name} | {tp} | {fp} | {miss} | {pct(tp, tp + fp)} | {pct(tp, tp + miss)} |")
lines += ["", "## Recall by type", "", "| Type | " + " | ".join(n for n, _fn in systems) + " |", "| --- |" + " --- |" * len(systems)]
for t in TYPES:
    row = []
    for name, _fn in systems:
        tp_, fp_, miss_ = results[name][3][t]
        row.append(f"{pct(tp_, tp_ + miss_)} ({fp_} false)")
    lines.append(f"| {t} | " + " | ".join(row) + " |")
lines += ["", "## Every error", ""]
for name, (_tp, _fp, _miss, _per2, errors) in results.items():
    lines.append(f"**{name}:** " + ("none." if not errors else "; ".join(f"{cid} {kind} `{t}: {v}`" for cid, kind, (t, v) in errors)))
    lines.append("")
open(ROOT / "reports" / "presidio_comparison.md", "w", encoding="utf-8").write("\n".join(lines))
print("\n".join(lines))
