"""Ways of writing met in real text, with every name and number invented. See real/RESULT.md."""
import pathlib
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from pii_guard import detect, redact  # noqa: E402
from pii_names import find_names  # noqa: E402


def kinds(text):
    return [k for k, *_ in detect(text)]


def names(text):
    return [text[a:b] for a, b in find_names(text)]


class Numbers(unittest.TestCase):
    def test_phone_numbers_as_people_print_them(self):
        for t in ("(012) 555 1234", "012 555 - 1234", "012-555 1234", "+27 (0)12 555 1234", "27 82 555 1234", "0800 601 555", "086 5691 555", "012.555.1234", "+27(12)5551234", "072 1234 567"):
            clean, found = redact(f"Phone: {t} (work)")
            self.assertEqual(clean, "Phone: [PHONE] (work)", t)

    def test_two_phone_numbers_side_by_side_are_not_a_card(self):
        self.assertEqual(kinds("Phone: 012 358 5555 012 358 5556"), ["PHONE", "PHONE"])

    def test_a_phone_number_abroad(self):
        self.assertEqual(redact("Phone: + 420 555 311 114")[0], "Phone: [PHONE]")
        self.assertEqual(redact("Embassy: +260 211 555 123.")[0], "Embassy: [PHONE].")

    def test_id_number_with_its_last_digit_apart(self):
        self.assertEqual(redact("ID 640403 9028 08 7 given")[0], "ID [SA_ID] given")

    def test_account_numbers_need_a_label(self):
        for t in ("Account number: 62001234567", "acc no. 1234567890", "into bank account 123 456 7890", "a/c 4055551234"):
            self.assertIn("ACCOUNT", kinds(t), t)
        self.assertEqual(kinds("Order 62001234567 was sent"), [])

    def test_postal_addresses_and_case_numbers(self):
        self.assertEqual(redact("Private Bag X123, PRETORIA, 0001")[0], "[ADDRESS]")
        self.assertEqual(kinds("Write to PO Box 5555 today"), ["ADDRESS"])
        self.assertEqual(redact("application (no. 40555/04) was lodged")[0], "application (no. [REFERENCE]) was lodged")

    def test_figures_that_are_not_personal(self):
        for t in ("The amount due is R1 250 000 by 31 March 2026.", "Returns of 4.2% and 1/2 a point in 2024/25.", "Invoice 3194875749118 is overdue.", "Section 37C(1) and Regulation 28"):
            self.assertEqual(detect(t), [], t)


class Names(unittest.TestCase):
    def test_business_messages(self):
        for text, want in (("Dear Ms Nomfundo Tshabalala, your claim was paid.", ["Nomfundo Tshabalala"]), ("Kind regards,\nLindiwe Mokoena\nHead of Risk", ["Lindiwe Mokoena"]),
                           ("The case was argued by Mr J.P. van der Merwe.", ["J.P. van der Merwe"]), ("Liaison: Geoffrey van der Merwe, Mr", ["Geoffrey van der Merwe"]), ("Contact person: Sizwe Ndaba-Khoza, Compliance Officer", ["Sizwe Ndaba-Khoza"])):
            self.assertEqual(names(text), want, text)

    def test_a_surname_alone_is_the_person_named_earlier(self):
        text = "The applicant, Mr Themba Radebe, lives in Durban. On 4 May the court heard Radebe again. Radebe’s lawyer agreed."
        self.assertEqual([x.replace("’s", "") for x in names(text)], ["Themba Radebe", "Radebe", "Radebe"])

    def test_people_called_after_months(self):
        self.assertEqual(names("The manager is Mr April Ntuli."), ["April Ntuli"])
        self.assertEqual(names("The meeting is in April and the report is due in September."), [])

    def test_names_inside_isizulu_and_isixhosa_words(self):
        text = "Kusho uNomvula Dladla ngoLwesihlanu ukuthi umcimbi uzokwenzeka futhi uthe noThemba uzobe ekhona kodwa hhayi eThekwini."
        got = names(text)
        self.assertEqual(got[:2], ["uNomvula Dladla", "noThemba"])
        self.assertNotIn("eThekwini", got)

    def test_ordinary_writing_is_left_alone(self):
        for t in ("The Fund returned 4.2% in the year to December.", "U.S. federal income tax may apply.", "Please find the Annual Report attached.", "Payment is due by Friday."):
            self.assertEqual(names(t), [], t)

    def test_empty_and_odd_text(self):
        for t in ("", " ", "\n", "...", "X", "é", "a" * 5000, "A " * 3000):
            detect(t)

    def test_the_weights_hold_no_names(self):
        """Anything readable in the weights file is its own comment and its three labels."""
        import re
        src = (pathlib.Path(__file__).resolve().parents[1] / "pii_names_weights.py").read_text()
        self.assertEqual(set(re.findall(r"^[A-Z]+(?= =)", src, re.M)), {"BIAS", "DATA", "ORDINARY"})
        self.assertLess(len(src), 120_000)


class Packaging(unittest.TestCase):
    def test_every_module_is_packaged(self):
        """It could not be installed at all before: pip stopped at the folder layout."""
        root = pathlib.Path(__file__).resolve().parents[1]
        text = (root / "pyproject.toml").read_text()
        for m in ("pii_guard", "pii_names", "pii_names_weights", "presidio_detector"):
            self.assertIn(f'"{m}"', text)
            self.assertTrue((root / f"{m}.py").exists())
        out = subprocess.run([sys.executable, "-c", "import pii_guard; print(pii_guard.redact('Mr Sizwe Ndaba')[0])"], capture_output=True, text=True, cwd=root)
        self.assertEqual(out.stdout.strip(), "Mr [NAME]")


if __name__ == "__main__":
    unittest.main()
