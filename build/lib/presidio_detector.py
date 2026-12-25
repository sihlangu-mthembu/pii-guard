"""Optional Microsoft Presidio detector with a South African ID recogniser.

Install the optional extra before using ``detector="presidio"`` or ``detector="hybrid"``:

    pip install -e ".[presidio]"
    python -m spacy download en_core_web_lg

This module imports Presidio lazily so the core ``pii_guard`` module stays
zero-dependency when Presidio is not installed.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from pii_guard import DEFAULT_NAMES, valid_sa_id

# Presidio entity -> pii-guard label
ENTITY_MAP: dict[str, str] = {
    "ZA_ID_NUMBER": "SA_ID",
    "CREDIT_CARD": "CARD",
    "PHONE_NUMBER": "PHONE",
    "EMAIL_ADDRESS": "EMAIL",
    "PERSON": "NAME",
}

# Lower number wins when two recognisers overlap on the same span
# (e.g. a 13-digit SA ID also passes Luhn, so SA_ID must beat CARD).
_PRIORITY: dict[str, int] = {
    "SA_ID": 0,
    "CARD": 1,
    "EMAIL": 2,
    "PHONE": 3,
    "NAME": 4,
}

_SA_ID_PATTERN = r"(?<!\d)\d{6}[ -]?\d{4}[ -]?\d{2}[ -]?\d(?!\d)"


def _require_presidio() -> tuple[Any, Any, Any, Any]:
    try:
        from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
        from presidio_analyzer.predefined_recognizers import PhoneRecognizer
    except ImportError as exc:
        raise ImportError(
            "Microsoft Presidio detector is optional and not installed. "
            "Install it with: pip install 'pii-guard[presidio]' && python -m spacy download en_core_web_lg"
        ) from exc
    return AnalyzerEngine, Pattern, PatternRecognizer, PhoneRecognizer


def _pick_spacy_model(preferred: str | None = None) -> str | None:
    """Return the preferred spaCy English model, or the largest one installed locally."""
    if preferred:
        return preferred
    try:
        import spacy.util
    except ImportError:
        return None
    for candidate in ("en_core_web_lg", "en_core_web_md", "en_core_web_sm"):
        if spacy.util.is_package(candidate):
            return candidate
    return None


def build_sa_id_recognizer() -> Any:
    """Build a Presidio PatternRecognizer for 13-digit South African ID numbers.

    Checks format (13 digits, optional spaces/dashes), a real YYMMDD birth date,
    and a valid Luhn check digit so random 13-digit invoice/reference numbers
    are rejected.
    """
    _, Pattern, PatternRecognizer, _ = _require_presidio()

    class SouthAfricanIdRecognizer(PatternRecognizer):  # type: ignore[valid-type, misc]
        def __init__(self) -> None:
            super().__init__(
                supported_entity="ZA_ID_NUMBER",
                name="SouthAfricanIdRecognizer",
                patterns=[Pattern("za_id", _SA_ID_PATTERN, 0.5)],
                context=["id", "identity", "id number", "sa id", "south african"],
            )

        def validate_result(self, pattern_text: str) -> bool:
            return valid_sa_id(re.sub(r"\D", "", pattern_text))

    return SouthAfricanIdRecognizer()


def build_presidio_analyzer(
    names: tuple[str, ...] | list[str] = DEFAULT_NAMES,
    spacy_model: str | None = None,
) -> Any:
    """Create a Presidio AnalyzerEngine configured for South African PII."""
    AnalyzerEngine, Pattern, PatternRecognizer, PhoneRecognizer = _require_presidio()

    chosen_model = _pick_spacy_model(spacy_model)
    if chosen_model:
        from presidio_analyzer.nlp_engine import NlpEngineProvider

        provider = NlpEngineProvider(
            nlp_configuration={
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "en", "model_name": chosen_model}],
            }
        )
        analyzer = AnalyzerEngine(nlp_engine=provider.create_engine(), supported_languages=["en"])
    else:
        analyzer = AnalyzerEngine()

    analyzer.registry.remove_recognizer("PhoneRecognizer")
    analyzer.registry.add_recognizer(PhoneRecognizer(supported_regions=("ZA",)))
    analyzer.registry.add_recognizer(build_sa_id_recognizer())

    clean_names = [n for n in names if n]
    if clean_names:
        name_rx = r"(?<![\w.@])(?:" + "|".join(map(re.escape, clean_names)) + r")(?![\w@])"
        analyzer.registry.add_recognizer(
            PatternRecognizer(
                supported_entity="PERSON",
                name="SaNameList",
                patterns=[Pattern("sa_names", name_rx, 0.6)],
                global_regex_flags=re.DOTALL | re.MULTILINE,
            )
        )
    return analyzer


@lru_cache(maxsize=8)
def _cached_analyzer(names_key: tuple[str, ...], spacy_model: str | None) -> Any:
    return build_presidio_analyzer(names=names_key, spacy_model=spacy_model)


def resolve_presidio_results(text: str, results: list[Any]) -> list[tuple[str, int, int, str]]:
    """Map Presidio RecognizerResults to non-overlapping (kind, start, end, value) tuples."""
    mapped: list[tuple[int, int, float, str, int, int]] = []
    for r in results:
        kind = ENTITY_MAP.get(getattr(r, "entity_type", ""))
        if not kind:
            continue
        start = int(r.start)
        end = int(r.end)
        if start < 0 or end <= start or end > len(text):
            continue
        # Guard against spurious card matches shorter than 15 digits
        if kind == "CARD" and len(re.sub(r"\D", "", text[start:end])) < 15:
            continue
        score = float(getattr(r, "score", 0.0))
        mapped.append((_PRIORITY.get(kind, 99), -(end - start), -score, kind, start, end))

    mapped.sort()
    taken = [False] * len(text)
    found: list[tuple[str, int, int, str]] = []
    for _, _, _, kind, start, end in mapped:
        if any(taken[start:end]):
            continue
        for i in range(start, end):
            taken[i] = True
        found.append((kind, start, end, text[start:end]))
    return sorted(found, key=lambda f: f[1])


def detect_presidio(
    text: str,
    names: list[str] = DEFAULT_NAMES,
    *,
    score_threshold: float = 0.4,
    spacy_model: str | None = None,
    analyzer: Any | None = None,
) -> list[tuple[str, int, int, str]]:
    """Detect PII using Microsoft Presidio + the custom South African ID recogniser."""
    eng = analyzer if analyzer is not None else _cached_analyzer(tuple(names), spacy_model)
    results = eng.analyze(
        text=text,
        language="en",
        entities=list(ENTITY_MAP),
        score_threshold=score_threshold,
    )
    return resolve_presidio_results(text, list(results))
