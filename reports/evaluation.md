# PII detection evaluation

29 labelled test sentences, including deliberate traps. Generated 2026-12-25 11:03.

**Overall:** precision 93%, recall 100% (26 found, 2 false alarms, 0 missed).

| Type | Found | False alarms | Missed | Precision | Recall |
| --- | --- | --- | --- | --- | --- |
| SA_ID | 6 | 0 | 0 | 100% | 100% |
| CARD | 2 | 0 | 0 | 100% | 100% |
| PHONE | 6 | 0 | 0 | 100% | 100% |
| EMAIL | 5 | 0 | 0 | 100% | 100% |
| NAME | 7 | 2 | 0 | 78% | 100% |

Precision: of the things flagged, how many were really PII. Recall: of the real PII, how much was caught. For redaction, **recall matters more**: a missed ID number is a privacy breach, a false alarm is just an over-redacted word.

## Every error

- **t15, false positive `NAME`:** "Hi, this is Lerato from the Durban branch."
- **t20, false positive `NAME`:** "Grace Period Notice: your payment is now late."

## Why these errors happen

- **Names are found by their letters and the words around them**, so a place or a heading that looks like a name can be masked. See real/RESULT.md for the figures on real text.
- **Common words that are also names cause false alarms** ("grace period"), and the matcher is case-sensitive, so a lowercase name would be missed.
- **Bank account numbers need a label** such as "account no": they have no check digit to test.