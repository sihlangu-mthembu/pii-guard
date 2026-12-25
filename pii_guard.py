"""Detect and redact personal information (PII) in text. Pure Python, no dependencies.

Detectors, run in this order so longer numbers are claimed first:
    SA_ID   13-digit South African ID number: valid YYMMDD birth date and Luhn check digit
    CARD    15-16 digit payment card number with a valid Luhn check digit
    PHONE   South African phone number: +27 or 0, then 9 digits (spaces or dashes allowed)
    EMAIL   email address
    NAME    first names from a supplied list (whole words, case-sensitive)
"""

import datetime
import re
from typing import Any

DEFAULT_NAMES = ["Thabo", "Lerato", "Sipho", "Naledi", "Johan", "Priya", "Ayesha", "Pieter",
                 "Zanele", "Grace", "Bongani", "Fatima"]


def luhn_valid(digits: str) -> bool:
    """Standard Luhn checksum, used by SA ID numbers and payment cards."""
    if not digits or not digits.isdigit():
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def valid_sa_id(digits: str) -> bool:
    if len(digits) != 13 or not luhn_valid(digits):
        return False
    yy, mm, dd = int(digits[0:2]), int(digits[2:4]), int(digits[4:6])
    for century in (1900, 2000):
        try:
            datetime.date(century + yy, mm, dd)
            return True
        except ValueError:
            continue
    return False


PATTERNS = [
    ("SA_ID", re.compile(r"(?<!\d)\d{6}[ \-\u00a0]?\d{4}[ \-\u00a0]?\d{2}[ \-\u00a0]?\d(?!\d)"),
     lambda m: valid_sa_id(re.sub(r"\D", "", m))),
    ("CARD", re.compile(r"(?<!\d)[2-6](?:[ \-\u00a0]?\d){14,15}(?!\d)"),
     lambda m: len(re.sub(r"\D", "", m)) in (15, 16) and luhn_valid(re.sub(r"\D", "", m))),
    # account numbers have no check digit to test, so the words before them have to say what they are
    ("ACCOUNT", re.compile(r"(?:\b(?:acc(?:ount)?|a/c|iban|rekening(?:nommer)?)\b\.?\s*(?:no|num(?:ber)?|nr)?\b[.:#\s]*(?:is\s+)?)(\d(?:[ \-]?\d){6,16}|[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}[A-Z0-9]{0,3})(?!\d)", re.I), None),
    ("PHONE", re.compile(r"(?<![\d+/])(?<!\+ )(?:\+\s?|00)?(?:27[ \-\u00a0./]*(?:\(0\)[ \-\u00a0./]*)?|\(?0)[1-8](?:[ \-\u00a0./()]{0,3}\d){8}(?!\d)"), None),
    # any other country's number, written the international way
    ("PHONE", re.compile(r"(?<![\d+])(?:\+\s?|\b00\s?)[1-9]\d{0,2}(?:[ \-\u00a0./()]{0,3}\d){6,12}(?!\d)"), None),
    ("EMAIL", re.compile(r"[\w.+'\u2019-]+\s?@\s?[\w-]+(?:\.[\w-]+)+\b"), None),
    ("ADDRESS", re.compile(r"\b(?:P\.?\s?O\.?\s*Box|Private\s+Bag|Privaatsak|Posbus|Postnet\s+Suite)\s*[A-Z]{0,3}[ -]?\d+(?:\s*,\s*[^\W\d_][^,\n\d]{1,30}(?=,|\n|$)(?:\s*,\s*\d{4}\b)?)?", re.I), None),
    # "no. 40593/04": a case or file number that leads straight to one person's papers
    ("REFERENCE", re.compile(r"(?<![\d/.])\d{1,6}/(?:19|20)?\d{2}(?![\d/])"), lambda m: not re.fullmatch(r"(?:1/2|1/4|3/4|24/7|20\d\d/\d\d|[0-3]?\d/(?:0?\d|1[0-2]))", m)),
]


DETECTORS = ("rules", "presidio", "hybrid")


def _detect_rules(text: str, names: list[str] = DEFAULT_NAMES, people: bool = True) -> list[tuple[str, int, int, str]]:
    """Pure-Python rule detector returning non-overlapping (type, start, end, value)."""
    found: list[tuple[str, int, int, str]] = []
    taken = [False] * len(text)

    def claim(kind: str, start: int, end: int) -> None:
        if any(taken[start:end]):
            return
        for i in range(start, end):
            taken[i] = True
        found.append((kind, start, end, text[start:end]))

    for kind, pattern, check in PATTERNS:
        for m in pattern.finditer(text):
            if check is None or check(m.group()):
                claim(kind, *(m.span(1) if m.re.groups else m.span()))
    clean_names = sorted({n.strip() for n in (names or []) if n and n.strip()}, key=len, reverse=True)
    if clean_names:
        name_re = re.compile(r"\b(?:" + "|".join(map(re.escape, clean_names)) + r")\b")
        for m in name_re.finditer(text):
            claim("NAME", m.start(), m.end())
    if people:
        from pii_names import find_names
        for a, b in find_names(text):
            while a < b and (taken[a] or not text[a].isalnum()):
                a += 1
            while b > a and (taken[b - 1] or not text[b - 1].isalnum()):
                b -= 1
            if a < b:
                for m in re.finditer(r"\S+(?:\s+\S+)*", "".join("\n" if taken[i] else text[i] for i in range(a, b))):
                    claim("NAME", a + m.start(), a + m.end())
    return sorted(found, key=lambda f: f[1])


def detect(
    text: str,
    names: list[str] = DEFAULT_NAMES,
    *,
    detector: str = "rules",
) -> list[tuple[str, int, int, str] | Any]:
    """Return a list of (type, start, end, value) found in the text, without overlaps.

    ``detector`` selects the backend:
    - ``"rules"`` (default): built-in zero-dependency South African rules.
    - ``"presidio"``: optional Microsoft Presidio + custom SA ID recogniser.
    - ``"hybrid"``: built-in rules plus any non-overlapping extra Presidio findings.
    """
    if detector not in DETECTORS:
        raise ValueError(f"Unknown detector {detector!r}: expected one of {', '.join(DETECTORS)}")
    if detector == "rules":
        return _detect_rules(text, names)

    from presidio_detector import detect_presidio

    if detector == "presidio":
        return detect_presidio(text, names)

    # hybrid: keep deterministic rule findings first, then add non-overlapping Presidio hits
    rule_hits = _detect_rules(text, names)
    taken = [False] * len(text)
    for _, start, end, _ in rule_hits:
        for i in range(start, end):
            taken[i] = True
    merged = list(rule_hits)
    for kind, start, end, val in detect_presidio(text, names):
        if any(taken[start:end]):
            continue
        for i in range(start, end):
            taken[i] = True
        merged.append((kind, start, end, val))
    return sorted(merged, key=lambda f: f[1])


def redact(
    text: str,
    names: list[str] = DEFAULT_NAMES,
    *,
    detector: str = "rules",
) -> tuple[str, list[tuple[str, int, int, str]]]:
    """Replace every detected item with a [TYPE] placeholder. Returns (redacted_text, findings)."""
    findings = detect(text, names, detector=detector)
    out, last = [], 0
    for kind, start, end, _ in findings:
        out.append(text[last:start])
        out.append(f"[{kind}]")
        last = end
    out.append(text[last:])
    return "".join(out), findings


def residual_risks(text: str) -> list[str | Any]:
    """Things a reviewer should look at after redaction: long digit runs and '@' signs."""
    risks = [m.group() for m in re.finditer(r"\d[\d \-\u00a0]{7,}\d", text)]
    if "@" in text:
        risks.append("@")
    return risks
