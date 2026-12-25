# Result: real names and contact details

The plan is in [PLAN.md](PLAN.md), committed before any run. An AI wrote the plan and the code. No person has reviewed them yet.

**11 of 13 marks passed and 2 failed**, scored once on text kept back until the code was committed (6a69a9b): 316 pages of the South African government's contact directory, 127 court judgments, and news in isiZulu, isiXhosa and Setswana.

| | Needed | As it was | **Scored** | Microsoft Presidio |
|---|---|---|---|---|
| 1. South African phone and fax numbers caught | 99% | 97.8% | **100%** (2,110) | 91.5% |
| 2. Email addresses caught | 99% | 100% | **100%** (665) | 100% |
| 3. Officials' names caught | 95% | **0** | **98.6%** (957 of 971) | 82.8% |
| 4. PO Box and Private Bag addresses caught | 95% | 0 | **100%** (933) | 17.1% |
| 5. Judgments: the people the case is about | 95% | **0** | **98.2%** (224 of 228) | 97.4% |
| 6. Judgments: every person's name | 90% | **0** | **93.4%** (1,110 of 1,188) | 80.7% |
| 7. Judgments: case numbers | 90% | 0 | **98.5%** (135 of 137) | 0 |
| 8. News: names in isiZulu, isiXhosa, Setswana | 80% | **0** | **95.3%** (2,548 of 2,675) | 33.3% |
| 9. Judgments: things masked as names that are people | 85% | 1 of 1 | **83.8%: fails** (1,068 of 1,274) | 86.7% |
| 10. Ordinary words masked for no reason | at most 2% | 0% | **2.4%: fails** | 9.7% |
| 11. Planted: ID; card; labelled bank account | all; all; 99% | 66%; 100%; 0 | **all 381** | 66%; 76%; 0 |
| 12. A million characters | under 20 seconds | 0.1 | **1.5** | 24.8 |
| 13. It installs, and the gateway finds it | yes | **no** | **yes** | |

**Caught** means every letter was covered. Half a name counts as a miss.

**Is it only remembering?** No. Of 407 officials in whose names every word was new to it, it caught 399 (98.0%). In the judgments, 229 of 243 names it had never met (94.2%).

## What was wrong, and is fixed

- **It could not be installed.** pip stopped at the folder layout. The gateway that sends text to AI models was meant to use it, and never had it unless someone copied the file in.
- **It knew 12 first names.** It missed every real name. It now scores each capitalised word by its letters and the words around it. That is 37 KB of numbers learned from court judgments, in plain Python with nothing to install. No names are stored in it.
- **ID numbers with the last digit apart** ("640403 9028 08 7") got through one time in three.
- **Bank account numbers, postal addresses and case numbers** weren't looked for. Bank accounts have no check digit, so they need a word such as "account no" in front.
- **Two phone numbers side by side** could be taken for one card number.

## Why two marks failed

Both are for masking too much, not too little.

- **Mark 9.** In judgments, 206 of the 1,274 things masked as names aren't people. Most are places and companies that look like names: Adana, Serco, Limerick.
- **Mark 10.** English text is fine: 0.1% of ordinary words. News in the three South African languages is not: 5.4%. There it takes any capital inside a sentence as a possible name, so it also masks "African National Congress" and "Mandela Bay". The held-back news is a larger share of the text than on the building side, which is why this passed there (1.4%).

I set it this way on purpose. A missed name is a leak, and a masked word is only a gap. Nothing was changed after scoring.

## What this doesn't show

- **No private messages.** Nobody's real emails or client letters were used. On 29 invented business sentences it finds everything, with 2 false alarms.
- **The comparison with Presidio** is on text and rules chosen by the author of this tool. Presidio's model knows English only, so the news isn't a fair test of it. It is a little more careful in English (mark 9).
- **Firms named after people** are often masked: Goldman, Golub, Allan Gray. That matters if a document must keep its meaning.
- **Street addresses, passport numbers, dates of birth, nicknames and descriptions** ("the only doctor in Hermanus") aren't found. Neither are names written in small letters.
- The directory is a list with a title behind each name, and that is easier than ordinary writing.
- In the directory it also masks a good deal that isn't personal, such as street names and job titles.
- The ID, card and account numbers were invented and planted.
- It is a help to a person, not proof that a document is safe to share.

## Slips

- The scorer first counted the last digits of foreign numbers as South African ones. That was corrected on the building side.
- My first name finder took short English messages for another language, and masked "Dear" and "Account". The planned marks didn't show it. Trying a few sentences did.

## Run it again

```bash
python scripts/real_text.py DATA held            # needs the three sources in PLAN.md
python scripts/train_names.py DATA               # makes the weights again; needs scikit-learn
```
