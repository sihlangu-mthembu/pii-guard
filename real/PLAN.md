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
