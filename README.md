# pii-guard

![tests](https://github.com/sihlangu-mthembu/pii-guard/actions/workflows/tests.yml/badge.svg)

A small Python tool that finds and redacts personal information (PII) in text and CSV files, **measures how well it does**, and produces the review material a data-privacy QA process needs: a residual-risk scan and a random spot-check sample.

It is tuned for South African data: it validates SA ID numbers (birth date plus Luhn check digit) and recognises local and +27 phone formats.

## What it detects

| Type | Rule |
| --- | --- |
| `SA_ID` | 13 digits with a real YYMMDD birth date **and** a valid Luhn check digit, so random 13-digit invoice numbers are not flagged |
| `CARD` | 15 or 16 digits (spaces or dashes allowed) with a valid Luhn check digit |
| `ACCOUNT` | A bank account number or IBAN with a label in front, such as "account no." |
| `PHONE` | South African numbers however they are spaced, e.g. `082 555 1234`, `(012) 555-1234`, `+27 (0)82 555 1234`, and other countries' numbers starting with `+` or `00` |
| `EMAIL` | Standard email addresses |
| `ADDRESS` | PO Box and Private Bag addresses |
| `REFERENCE` | Case and file numbers such as `40593/04` |
| `NAME` | People's names, found by their letters and the words around them, plus any list you supply |

Each item is replaced with a placeholder, e.g. `Lerato: lerato@example.org` becomes `[NAME]: [EMAIL]`.

## Quick start

Needs Python 3.10 or newer, and nothing else. To use it from other code: `pip install .`

```bash
python evaluate.py                 # precision and recall on 29 labelled test sentences
python run.py                      # redact data/tickets.csv, scan for leftovers, draw a spot-check sample
python -m unittest discover tests  # run the tests
```

## Tested on real text

On 316 pages of the South African government's contact directory, 127 court judgments, and news in isiZulu, isiXhosa and Setswana, all kept back until the code was committed, **11 of 13 marks passed and 2 failed**:

| | Before | Now | Microsoft Presidio |
| --- | --- | --- | --- |
| Officials' names caught | 0% | 98.6% | 82.8% |
| Every name in court judgments caught | 0% | 93.4% | 80.7% |
| Names in isiZulu, isiXhosa and Setswana news caught | 0% | 95.3% | 33.3% (its model knows English only) |
| South African phone and fax numbers caught | 97.8% | 100% | 91.5% |
| Things masked as names in judgments that are people | | **83.8%, needed 85%: fails** | 86.7% |
| Ordinary words masked for no reason | 0% | **2.4%, needed 2%: fails** | 9.7% |

It leans towards masking too much. No private messages were tested. An AI wrote the test plan and the code, and no person has reviewed them yet. See [real/RESULT.md](real/RESULT.md).

## Results on the bundled test set

**Precision 93%, recall 100%** on 29 invented sentences (26 found, 2 false alarms, none missed). Every error is listed in [`reports/evaluation.md`](reports/evaluation.md): "Durban" in *"the Durban branch"* and "Grace" in *"Grace Period Notice"* were redacted as names.

The test set deliberately includes traps that must **not** be flagged (13- and 16-digit reference numbers that fail the checksum, money amounts, dates, a lowercase "grace period") and cases the rules are expected to miss, so the recall figure is honest rather than flattering.

For redaction, **recall matters more than precision**: a missed ID number is a privacy breach, while a false alarm is just one over-redacted word.

## Compared with Microsoft Presidio, on the 29 sentences

This table is from before names were found without a list. The comparison on real text is above.

[`compare_presidio.py`](compare_presidio.py) runs Microsoft's open-source PII framework, [Presidio](https://github.com/microsoft/presidio), on the same 29 test sentences, then runs it again extended with two custom Presidio recognisers built from this project: a **South African ID recogniser** (birth date + Luhn check) and the SA name list. Full results: [`reports/presidio_comparison.md`](reports/presidio_comparison.md).

| System | Precision | Recall |
| --- | --- | --- |
| pii-guard (rules) | 96% | 92% |
| Microsoft Presidio, out of the box | 79% | 58% |
| Presidio + my SA recognisers | 92% | 92% |

What it shows:
- **Out of the box, Presidio found none of the SA ID numbers** and flagged three of them as credit cards, because a valid SA ID also passes the card checksum. The custom recogniser fixes this: 100% of IDs, no card false alarms.
- **Presidio's name model missed common South African names** (Lerato, Naledi, Mandla). Off-the-shelf NER is tuned on mostly non-African text.
- **Presidio's phone parser caught the oddly spaced number** (`072 1234 567`) that pii-guard's regex misses.
- Small test set: treat the differences as indicative, not final.

```bash
pip install -r requirements-presidio.txt && python -m spacy download en_core_web_lg
python compare_presidio.py
```

## Optional Microsoft Presidio detector (`[presidio]`)

You can use Microsoft Presidio directly inside `detect()`, `redact()`, and `run.py` — complete with a custom `SouthAfricanIdRecognizer` (13 digits, real YYMMDD birth date, Luhn check digit), ZA phone parsing, and the SA name list — while keeping the default `rules` detector zero-dependency:

```bash
pip install -e ".[presidio]"
python -m spacy download en_core_web_lg
```

```python
from pii_guard import detect, redact

# Pure Presidio + SA ID & phone recognisers
clean, findings = redact(text, detector="presidio")

# Hybrid: deterministic rules + any extra unlisted names or oddly spaced phones Presidio finds
clean, findings = redact(text, detector="hybrid")
```

```bash
python run.py --detector presidio
python run.py --detector hybrid
```

In `hybrid` mode, `pii-guard` keeps everything the rules detector catches (SA IDs, Luhn-checked cards, SA phones, emails, listed names) **plus** items regex rules miss such as unlisted person names (via spaCy NER) and non-standard South African phone spacing (`072 1234 567`).

## Redaction run

`run.py` redacts the 50 synthetic support tickets (136 items) and then:

- **Scans for residual risk:** any row that still contains a long run of digits or an `@` is listed in `reports/redaction_summary.md` for a human to check. In the sample, 19 rows are flagged, all of them order references that correctly failed the ID checksum. That is exactly the kind of thing a reviewer must confirm, not assume.
- **Draws a spot-check sample:** 10 random redacted rows go to `reports/spot_check.csv`, with columns for a reviewer to mark each row OK or not.

## Using your own data

```bash
python run.py --input my_file.csv --column message_text --sample 20
```

The name finder needs no list. To make sure certain names are always masked, pass your own list to `redact()`.

## About the sample data

All data is **synthetic**, generated by `generate_sample_data.py` with a fixed seed. Emails use the reserved `example.com` and `example.org` domains. ID, card and phone numbers are random numbers built to pass the format checks; any match with a real person's number is coincidental.

## Limitations

- Names written in small letters, nicknames, street addresses, dates of birth and passport numbers are not detected. A bank account number is only found when a word such as "account" stands in front.
- Firms and places named after people are often masked: "Goldman", "Adana".
- Placeholders remove the value but keep the context; free text can still identify someone indirectly ("the only doctor in Hermanus").
- This is a learning project, not a compliance tool. It is no substitute for a POPIA or GDPR review.

## Project structure

```
pii-guard/
├── pii_guard.py              # detectors, Luhn and ID checks, redaction, residual scan
├── pii_names.py              # finds people's names; its learned weights are in pii_names_weights.py
├── real/, scripts/           # the test on real text: plan, result, scorer, training
├── evaluate.py               # precision and recall on labelled test cases
├── compare_presidio.py       # benchmark vs Microsoft Presidio, plus SA recognisers for Presidio
├── run.py                    # redacts a CSV, writes summary and spot-check sample
├── generate_sample_data.py   # creates the synthetic tickets and test cases
├── data/                     # tickets.csv, test_cases.jsonl
├── output/                   # tickets_redacted.csv
├── reports/                  # evaluation.md, redaction_summary.md, spot_check.csv
└── tests/test_pii_guard.py
```

## Author

Sihlangu Mthembu, AI evaluation and data analysis. Economics & Politics, University of Cape Town.
