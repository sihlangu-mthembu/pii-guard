import importlib.util
import pathlib
import sys
import types
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from pii_guard import detect, redact  # noqa: E402
from presidio_detector import _cached_analyzer, resolve_presidio_results  # noqa: E402

HAS_PRESIDIO = importlib.util.find_spec("presidio_analyzer") is not None


def _has_spacy_en_model() -> bool:
    if not HAS_PRESIDIO:
        return False
    try:
        import spacy.util
    except ImportError:
        return False
    return any(spacy.util.is_package(m) for m in ("en_core_web_lg", "en_core_web_md", "en_core_web_sm"))


HAS_PRESIDIO_FULL = _has_spacy_en_model()


class PresidioUnitTests(unittest.TestCase):
    """Always-run tests (pass in CI even when [presidio] is not installed)."""

    def test_unknown_detector_raises(self):
        with self.assertRaises(ValueError):
            detect("hello", detector="unknown_backend")

    def test_missing_presidio_raises_clear_import_error(self):
        _cached_analyzer.cache_clear()
        orig = sys.modules.get("presidio_analyzer")
        sys.modules["presidio_analyzer"] = None  # type: ignore[assignment]
        try:
            with self.assertRaises(ImportError) as ctx:
                detect("hello", detector="presidio")
            self.assertIn("presidio", str(ctx.exception).lower())
        finally:
            if orig is None:
                sys.modules.pop("presidio_analyzer", None)
            else:
                sys.modules["presidio_analyzer"] = orig
            _cached_analyzer.cache_clear()

    def test_sa_id_wins_over_overlapping_credit_card(self):
        text = "ID 8003130791086 and ref"
        fake_results = [
            types.SimpleNamespace(entity_type="CREDIT_CARD", start=3, end=16, score=0.85),
            types.SimpleNamespace(entity_type="ZA_ID_NUMBER", start=3, end=16, score=0.5),
        ]
        resolved = resolve_presidio_results(text, fake_results)
        self.assertEqual(resolved, [("SA_ID", 3, 16, "8003130791086")])


@unittest.skipUnless(HAS_PRESIDIO_FULL, "optional [presidio] extra + spaCy en model not installed")
class PresidioIntegrationTests(unittest.TestCase):
    """Real Microsoft Presidio + SouthAfricanIdRecognizer tests."""

    def test_sa_id_recognizer_validates_date_and_luhn(self):
        # Valid SA ID (valid YYMMDD + valid Luhn) -> SA_ID, never CARD
        hits = detect("My SA ID number is 8003130791086 and spouse ID 640403 9028 087.", detector="presidio")
        kinds = [(k, v) for k, _, _, v in hits]
        self.assertIn(("SA_ID", "8003130791086"), kinds)
        self.assertIn(("SA_ID", "640403 9028 087"), kinds)
        self.assertFalse(any(k == "CARD" for k, _ in kinds))

        # Invalid month (13), bad Luhn (8501015800084), or random 13-digit invoice -> NOT flagged as SA_ID
        self.assertEqual(
            detect("Invoice 1234567890123, bad date 8513015800084, bad luhn 8501015800084", detector="presidio"),
            [],
        )

    def test_presidio_catches_rule_hits_plus_unlisted_names_and_oddly_spaced_phones(self):
        # Text combining everything rules catch + two things rules miss:
        # 1) Unlisted person name ("Sarah Jenkins")
        # 2) Oddly spaced SA phone ("072 1234 567")
        text = (
            "Thabo emailed sarah.jenkins@example.org about client Sarah Jenkins "
            "(ID 8003130791086, mobile 072 1234 567, backup 082 555 1234)."
        )
        rule_hits = detect(text, detector="rules")
        presidio_hits = detect(text, detector="presidio")
        hybrid_hits = detect(text, detector="hybrid")

        rule_set = {(k, v) for k, _, _, v in rule_hits}
        presidio_set = {(k, v) for k, _, _, v in presidio_hits}
        hybrid_set = {(k, v) for k, _, _, v in hybrid_hits}

        # Rules catch SA_ID, EMAIL, listed NAME, standard PHONE — but miss "Sarah Jenkins" and "072 1234 567"
        self.assertIn(("SA_ID", "8003130791086"), rule_set)
        self.assertNotIn(("NAME", "Sarah Jenkins"), rule_set)
        self.assertNotIn(("PHONE", "072 1234 567"), rule_set)

        # Presidio catches every single item rules caught AND catches both misses!
        self.assertTrue(rule_set.issubset(presidio_set), f"Missing rule hits in Presidio: {rule_set - presidio_set}")
        self.assertIn(("NAME", "Sarah Jenkins"), presidio_set)
        self.assertIn(("PHONE", "072 1234 567"), presidio_set)

        # Hybrid also catches everything rules caught + both extra misses
        self.assertTrue(rule_set.issubset(hybrid_set))
        self.assertIn(("NAME", "Sarah Jenkins"), hybrid_set)
        self.assertIn(("PHONE", "072 1234 567"), hybrid_set)

        clean, _ = redact(text, detector="presidio")
        self.assertNotIn("8003130791086", clean)
        self.assertNotIn("Sarah Jenkins", clean)
        self.assertNotIn("072 1234 567", clean)
        self.assertIn("[SA_ID]", clean)


if __name__ == "__main__":
    unittest.main()
