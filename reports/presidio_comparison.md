# pii-guard vs Microsoft Presidio

Same 29 labelled test sentences as `evaluate.py`, including the traps (reference numbers that fail the checksum, money amounts, "grace period"). Presidio 2.x with spaCy `en_core_web_lg`, phone numbers parsed as South African, score threshold 0.4. Small test set: treat the differences as indicative.

| System | Found | False alarms | Missed | Precision | Recall |
| --- | --- | --- | --- | --- | --- |
| pii-guard (rules) | 24 | 1 | 2 | 96% | 92% |
| Microsoft Presidio | 15 | 4 | 11 | 79% | 58% |
| Presidio + my SA recognisers | 24 | 2 | 2 | 92% | 92% |

## Recall by type

| Type | pii-guard (rules) | Microsoft Presidio | Presidio + my SA recognisers |
| --- | --- | --- | --- |
| SA_ID | 100% (0 false) | 0% (0 false) | 100% (0 false) |
| CARD | 100% (0 false) | 100% (3 false) | 100% (0 false) |
| PHONE | 83% (0 false) | 100% (0 false) | 100% (0 false) |
| EMAIL | 100% (0 false) | 100% (0 false) | 100% (0 false) |
| NAME | 86% (1 false) | 29% (1 false) | 71% (2 false) |

## Every error

**pii-guard (rules):** t20 false alarm `NAME: Grace`; t24 missed `NAME: Mandla`; t25 missed `PHONE: 0721234567`

**Microsoft Presidio:** t01 missed `SA_ID: 8003130791086`; t02 false alarm `CARD: 6409045991087`; t02 missed `SA_ID: 6409045991087`; t03 missed `SA_ID: 9701173517081`; t04 false alarm `CARD: 6202146851080`; t04 missed `SA_ID: 6202146851080`; t05 missed `SA_ID: 6404039028087`; t15 missed `NAME: Lerato`; t16 missed `NAME: Naledi`; t24 missed `NAME: Mandla`; t26 missed `NAME: Grace`; t27 false alarm `NAME: Contact Bongani`; t27 missed `NAME: Bongani`; t28 false alarm `CARD: 6505161064086`; t28 missed `SA_ID: 6505161064086`

**Presidio + my SA recognisers:** t20 false alarm `NAME: Grace`; t24 missed `NAME: Mandla`; t27 false alarm `NAME: Contact Bongani`; t27 missed `NAME: Bongani`
