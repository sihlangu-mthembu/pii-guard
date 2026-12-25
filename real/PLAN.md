# Plan: test on real text with real names and contact details

Written and committed before the tool was run on any of this. An AI wrote this plan. No person has reviewed it yet.

So far the tool has only been measured on 29 invented sentences.

## The real text

| What | Where from | Answers |
|---|---|---|
| **South African government contact directory** | [gov.za](https://www.gov.za/about-government/contact-directory), about 760 pages of officials' names, phone numbers, emails and addresses | the page's own fields say which text is which |
| **Court judgments** from the European Court of Human Rights | [Text Anonymization Benchmark](https://github.com/NorskRegnesentral/text-anonymization-benchmark), 1,268 cases, MIT licence | law students marked everything that identifies a person, for exactly this purpose |
| **News in isiZulu, isiXhosa and Setswana** | [MasakhaNER 2.0](https://github.com/masakhane-io/masakhane-ner), for non-commercial use | native speakers marked the names of people |

The directory lists people in public posts, on a public site. Even so, no name, number or address from any of these goes in this repo.

## Building and held back

- **Directory:** by section (for example "KwaZulu-Natal municipalities"): SHA-256 of the section's name, even or odd. Building: even.
- **Judgments:** the benchmark's own split. Build on train and dev. Hold back test (127 cases).
- **News:** build on dev, hold back test. Its training part isn't used, because of its licence.

The held-back side is looked at once, after the code is committed.

## What counts

- **Caught** means every letter and digit of it is covered, whatever label it's given. Half a name is a miss.
- **A false alarm** is something masked as a name that doesn't touch anything the markers called a person.

## Marks

| | Needed |
|---|---|
| 1. South African phone and fax numbers caught | 99% |
| 2. Email addresses caught | 99% |
| 3. Officials' names caught | 95% |
| 4. PO Box and Private Bag addresses caught | 95% |
| 5. Judgments: the names of the people the case is about | 95% |
| 6. Judgments: every person's name | 90% |
| 7. Judgments: case numbers that point straight to the person | 90% |
| 8. News: names in isiZulu, isiXhosa and Setswana | 80% |
| 9. Judgments: things masked as names that are people | 85% |
| 10. Ordinary words masked for no reason, in judgments and news | at most 2% |
| 11. Planted in real judgments: valid ID and card numbers; bank accounts with a label | all; 99% |
| 12. A million characters | under 20 seconds |
| 13. It installs with pip, and the gateway finds it | yes |

The version as it was is scored on the same marks. So is Microsoft Presidio with its large English model, on the held-back side, once.

## Limits known before starting

- The judgments are formal English, mostly with European names.
- The directory is a list, not sentences.
- No real private messages are used, and there are no real ID or account numbers in any of this.

## Added after building, before the held-back run

1. **The tool couldn't be installed at all** (mark 13). pip stopped at the folder layout, so the gateway that was meant to use it never had it.
2. **Names are now found by a small scorer in plain Python**, not from a list of 12. Its weights were learned from the judgments' own training part, the building half of the directory, copies of those judgments with South African names swapped in, and about 50 invented business messages. The news isn't used for this, because of its licence.
3. **Phone numbers:** the tail of another country's number is no longer counted as a South African one.
4. The held-back half of the directory is 316 pages. The building half is 478.
5. Setting how sensitive it is: chosen on the building side, to pass mark 9 with a little room.

Scores on the building side:

```
1. phone and fax numbers:  3,194 of 3,195 (100.0%)
2. email addresses:        1,470 of 1,470 (100.0%)
3. officials' names:       1,849 of 1,863 (99.2%)
4. PO Box, Private Bag:    1,710 of 1,710 (100.0%)
5. judgments, the person:  245 of 247 (99.2%)
6. judgments, every name:  1,279 of 1,399 (91.4%)
7. judgments, case no.:    139 of 146 (95.2%)
8. news names:             1,610 of 1,731 (93.0%)
9. masked names that are people, judgments: 1,224 of 1,394 (87.8%) | news 1,735 of 2,846 (61.0%)
10. plain words masked: judgments 87 of 87,135 (0.1%) | news 1,566 of 32,966 (4.8%) | both 1,653 of 120,101 (1.4%)
11. planted: ID 127 of 127 (100.0%) | card 127 of 127 (100.0%) | bank account 127 of 127 (100.0%)
12. 1.7 seconds a million characters (1,485,995 read)
```
