"""Adversarial messy-PII, hyphen/NBSP, and empty-name canary tests for pii-guard."""

from __future__ import annotations

import pii_guard


def test_hyphenated_and_nbsp_sa_id_and_phone_redacted():
    text = "ID: 800101-5009-087 and cell +27\u00a082\u00a0555\u00a01234."
    redacted, found = pii_guard.redact(text)
    kinds = [f[0] for f in found]
    assert "SA_ID" in kinds
    assert "PHONE" in kinds
    assert "800101" not in redacted
    assert "555" not in redacted


def test_empty_names_and_non_digit_luhn_do_not_crash_or_spam():
    assert pii_guard.luhn_valid("abc123") is False
    assert pii_guard.luhn_valid("") is False

    # Empty string in names list must NOT match every word boundary
    redacted, found = pii_guard.redact("Johan van der Merwe called.", names=["", "   ", "Johan", "Johan van der Merwe"])
    assert len(found) == 1
    assert found[0][3] == "Johan van der Merwe"
    assert redacted == "[NAME] called."


def test_residual_risks_catches_nbsp_digit_runs():
    risks = pii_guard.residual_risks("Account: 62\u00a01234\u00a05678 left unredacted")
    assert len(risks) == 1
