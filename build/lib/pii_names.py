"""Find people's names in text, in plain Python with nothing to install.

A list of names can't work: nobody can list every name, and "Grace" is also a word. This scores each capitalised word by
its shape, its letters and the words around it, using weights learned from court judgments in which law students marked
every person (Text Anonymization Benchmark, MIT licence), and from the layout of a public contact directory.

The weights are numbers against hashed features. They hold no names, and nobody's name can be read back out of them.

It leans towards masking too much: a missed name is a leak, a masked word is only a gap in a sentence.
"""

from __future__ import annotations

import base64
import re
import zlib
from array import array

SIZE = 1 << 17
WORD = re.compile(r"[^\W\d_]+(?:[-\u2010\u2011'\u2019\u02bc][^\W\d_]+)*")
TITLE = re.compile(r"^(?:mr|mrs|ms|miss|dr|prof|professor|judge|justice|sir|lady|lord|adv|advocate|rev|reverend|cllr|councillor|hon|honourable|mec|capt|captain|col|colonel|gen|sgt|sergeant|inspector|constable|president|"
                   r"minister|chief|king|queen|prince|princess|pastor|bishop|commander|commodore|lieutenant|lt|major|maj|brigadier|marshal|senator|detective|superintendent|sheikh|baroness|baron|dame|dj|dc|wdc|pc|deemster|mnr|mev|mej|mnu|nksz|nkk|unksz|umnu|unkk|rre|mme|ntate|mma|dkt|ngaka|njing)$")
JOIN = {"van", "der", "de", "den", "du", "von", "le", "la", "di", "da", "dos", "del", "bin", "ibn", "al", "el", "ten", "ter", "zu", "af", "av", "y", "e"}
# lowercase in front of a capital, inside one word: uMakhubela, noMario, kukaMali. In isiZulu and isiXhosa that is how a name takes part in a sentence.
PREFIXED = re.compile(r"^([a-z]{1,8}|[UN]|Ng?[aou]|Ku[a-z]{0,3}|Ka)([A-Z\u00c0-\u00de][^\W\d_]*(?:[-'\u2019][^\W\d_]+)*)$")


def _hash(s: str) -> int:
    return zlib.crc32(s.encode()) % SIZE


def _shape(w: str) -> str:
    return "X" if len(w) == 1 and w.isupper() else "XX" if w.isupper() else "xX" if PREFIXED.match(w) else "Xx" if w[0].isupper() else "x"


class Words:
    """The words of a text, with what surrounds each one."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.spans = [(m.start(), m.end()) for m in WORD.finditer(text)]
        self.words = [text[a:b] for a, b in self.spans]
        self.low = [w.lower() for w in self.words]
        self.shape = [_shape(w) for w in self.words]
        self.plain = {w for w in self.words if w.islower()}        # words this same text also uses as ordinary words

    def gap(self, i: int) -> str:
        """What stands between word i-1 and word i, simplified."""
        if i <= 0 or i >= len(self.words):
            return "^" if i <= 0 else "$"
        g = self.text[self.spans[i - 1][1]:self.spans[i][0]]
        if "\n" in g:
            return "n:" if ":" in g else "n"
        g = re.sub(r"\d+", "9", g).replace(" ", "")
        return g[:3]

    def starts(self, i: int) -> bool:
        g = self.gap(i)
        return g[:1] in ("^", "n") or g[-1:] in (".", "!", "?", "\u201c", '"') and not (i and self.shape[i - 1] == "X") and not (i and TITLE.match(self.low[i - 1]))

    def features(self, i: int) -> list[int]:
        w = self.words[i]
        m = PREFIXED.match(w)
        core = (m[2] if m else w).lower()
        # a capitalised neighbour may be a name, so only its shape is used, never its letters
        at = lambda j: "$" if not 0 <= j < len(self.words) else self.low[j] if self.shape[j] == "x" or TITLE.match(self.low[j]) else self.shape[j]      # noqa: E731
        sh = lambda j: self.shape[j] if 0 <= j < len(self.words) else "$"    # noqa: E731
        g0, g1 = self.gap(i), self.gap(i + 1)
        s = self.starts(i)
        t = bool(TITLE.match(at(i - 1))) or bool(TITLE.match(at(i - 2)) and sh(i - 1) in ("X", "Xx", "XX"))
        known = ordinary(core)
        out = [f"lx{known}{s}", f"lx{known}{t}{sh(i - 1)}{sh(i + 1)}", "b", "s" + self.shape[i], f"st{s}", f"t{t}", f"g0{g0}", f"g1{g1}", f"sp{sh(i - 1)}{self.shape[i]}{sh(i + 1)}", f"p1{at(i - 1)}|{g0 in ('', ' ')}", f"n1{at(i + 1)}|{g1 in ('', ' ')}",
               f"p2{at(i - 2)}", f"n2{at(i + 2)}", f"pl{core in self.plain}", f"len{min(len(core), 12)}", f"pg{sh(i - 1)}{g0}{s}", f"ng{g1}{sh(i + 1)}", f"stpl{s}{core in self.plain}", f"w{core}"]
        x = "^" + core + "$"
        for n in (2, 3, 4):
            out += [f"p{n}" + x[:n], f"e{n}" + x[-n:]]
        out += ["c" + x[k:k + 3] for k in range(len(x) - 2)]
        return [_hash(f) for f in out]


_weights: array | None = None
_ordinary: bytes = b""


def ordinary(word: str) -> bool:
    """Is it a word that English texts also write in small letters? "Account" is; "Tshabalala" isn't; "Grace" is both."""
    global _ordinary
    if not _ordinary:
        from pii_names_weights import ORDINARY
        _ordinary = zlib.decompress(base64.b85decode(ORDINARY))
    h = _hash(word)
    return bool(_ordinary[h >> 3] >> (h & 7) & 1)


def _load() -> array:
    global _weights
    if _weights is None:
        from pii_names_weights import DATA
        _weights = array("b", zlib.decompress(base64.b85decode(DATA)))
    return _weights


def candidate(w: Words, i: int) -> bool:
    return w.shape[i] != "x"


# words that say a text is English, and capitalised words that are never people in South African news
ENGLISH = set("the of and to in is was that for it with as on by at be he she his her from were are which had not this have or an".split())
NOT_PEOPLE = set("""january february march april may june july august september october november december monday tuesday wednesday thursday friday saturday sunday
janabari februwari matshi ephreli meyi juni julayi agasti septhemba okthoba novemba disemba janyuwari febhuwari matshi epreli julayi oktobha
pherekgong tlhakole mopitlwe moranang motsheganong seetebosigo phukwi phatwe lwetse diphalane ngwanatsele sedimonthole mosupologo labobedi laboraro labone labotlhano matlhatso tshipi
msombuluko mvulo lwesibili lwesithathu lwesine lwesihlanu mgqibelo sonto lwesibini cawa cawe mgqibelo
anc da eff ifp udm cope acdp saps sabc sars eskom transnet prasa sassa nsfas psl caf fifa uefa safa sascoc saru covid hiv aids tb nec sacp cosatu numsa num ancyl nehawu sadtu
afrika africa melika amerika america yurophu europe ngilandi england british
gauteng limpopo mpumalanga kwazulu natal kwazulu-natal kapa koloni koloni eastern western northern cape free state freistata bokone bophirima botlhaba kgalagadi
johannesburg goli pretoria tshwane tswane durban theku ethekwini ekurhuleni soweto rustenburg mahikeng mafikeng polokwane bloemfontein mangaung kimberley gqeberha bhayi monti east london mthatha pietermaritzburg mgungundlovu
nelspruit mbombela sandton midrand khayelitsha umlazi botswana zimbabwe lesotho eswatini swaziland namibia mozambique nigeria kenya ghana egypt morocco china india russia ukraine france germany spain italy brazil argentina
facebook twitter instagram youtube whatsapp google netflix microsoft apple bafana banyana kaizer chiefs orlando pirates mamelodi sundowns amakhosi amazulu supersport united celtic manchester liverpool chelsea arsenal barcelona real madrid juventus
president mopresidente presidente mongameli ramongameli tona letona ngqongqoshe mphathiswa jesu jesus modimo thixo nkulunkulu krestu bhayibhile bible
stadium stediyamu cup league park city university yunivesithi hospital sepetlele street road school high primary college airport party union association council committee radio news channel records music awards festival black white world
iceland australia croatia belgium portugal sweden denmark poland mexico japan korea senegal tunisia panama peru uruguay colombia switzerland serbia ireland scotland wales israel iran iraq syria turkey angola malawi zambia uganda tanzania rwanda ethiopia sudan somalia libya algeria cameroon mali congo burundi gabon togo benin
kgosigadi kgosi kgoro lekgotla molao setso setswana sesotho english isingisi seesimane""".split())


MONTHS = set("january february march april may june july august september october november december".split())


def _somebody(w: Words, i: int) -> bool:
    """April Ntuli and Lindokuhle September are people. "4 April Court" and "in September" are not."""
    before = w.low[i - 1] if i else ""
    return _core(w, i) in MONTHS and not re.search(r"\d", w.gap(i) + w.gap(i + 1)) and before not in ("in", "of", "on", "since", "until", "by", "from", "to", "during", "early", "late", "and", "or", "before", "after", "between")


OTHER = set("ukuthi futhi noma kodwa uma ngoba lapho kanye yena bona kusho uthe ukuba kunye kwaye okanye nto ngokuba xa le ba ke go gore mme fa ka mo re wa ya tsa di se kgotsa jaaka gonne morago ha sa na nga ngu".split())


def _english(w: Words) -> bool:
    """English unless the small words say otherwise: a short message has few of either."""
    small = [x for x, s in zip(w.low, w.shape) if s == "x"]
    a, b = sum(x in ENGLISH for x in small), sum(x in OTHER for x in small)
    known = sum(ordinary(x) for x in small)
    return a >= b and (a >= 0.08 * len(w.low) or known >= 0.5 * max(1, len(small)))


def _core(w: Words, i: int) -> str:
    m = PREFIXED.match(w.words[i])
    return re.sub(r"['\u2019]s$", "", (m[2] if m else w.words[i]).lower())


def find_names(text: str, threshold: int = -15) -> list[tuple[int, int]]:
    """(start, end) of every name found."""
    from pii_names_weights import BIAS
    w, k = Words(text), _load()
    n = len(w.words)
    if not n:
        return []
    english = _english(w)
    score = [-999] * n
    memo: dict[tuple, int] = {}
    for i in range(n):
        if w.shape[i] == "x" or TITLE.match(w.low[i]):
            continue
        f = w.features(i)
        score[i] = BIAS + sum(k[j] for j in set(f))
    memo.clear()
    name = [s > threshold for s in score]
    for i in range(n):
        if name[i] and w.shape[i] == "X" and re.match(r"\s?\d", text[w.spans[i][1]:w.spans[i][1] + 2]):
            name[i] = False                                        # "R1 250 000" is money, not an initial
    if not english:
        # The weights learned English sentences. In isiZulu, isiXhosa and Setswana a capital inside a sentence, or after a
        # lowercase prefix, is nearly always a name of something: take it, unless it is known to be a place, a day or a body.
        for i in range(n):
            c = _core(w, i)
            if w.shape[i] in ("x", "X", "XX") or c in NOT_PEOPLE or c in w.plain or len(c) < 3:
                name[i] = name[i] and w.shape[i] not in ("x", "XX") and c not in NOT_PEOPLE
            elif m := PREFIXED.match(w.words[i]):
                name[i] = m[1][-1] in "uoaUN"                # u-, no-, ngo-, ka-, kwa-; places take e- and i-
            elif not w.starts(i):
                name[i] = True
            else:
                name[i] = i + 1 < n and w.shape[i + 1] == "Xx" and w.gap(i + 1) == "" and _core(w, i + 1) not in NOT_PEOPLE
    # after a title comes a name, whatever it looks like
    for i in range(n - 1):
        if TITLE.match(w.low[i]) and w.shape[i] != "x" and w.gap(i + 1) in ("", "."):
            j = i + 1
            while j < n and (w.shape[j] == "X" and w.gap(j + 1) in (".", "") or w.low[j] in JOIN) and j - i < 5:
                j += 1
            if j < n and w.shape[j] in ("Xx", "XX") and not TITLE.match(w.low[j]) and (score[j] > threshold - 60):
                for x in range(i + 1, j + 1):
                    name[x] = True
                while j + 1 < n and j - i < 5 and w.shape[j + 1] == "Xx" and w.gap(j + 1) == "" and not TITLE.match(w.low[j + 1]) and _core(w, j + 1) not in w.plain | NOT_PEOPLE:
                    j += 1                                         # "Mr Thomas John Crompton"
                    name[j] = True
    # "Brown v. Stott": both sides of a case are people more often than not
    for i in range(1, n - 1):
        if english and w.low[i] == "v" and w.gap(i) == "" and w.gap(i + 1) in (".", ""):
            for j in (i - 1, i + 1):
                if w.shape[j] == "Xx" and w.low[j] not in ("republic", "others", "commission", "government", "council", "state", "united"):
                    name[j] = True
    # a middle name or a surname standing against a name: "Thomas John Crompton"
    for order in (range(1, n), range(n - 2, -1, -1)):
        for i in order:
            for j in (i - 1, i + 1):
                if not name[i] and 0 <= j < n and name[j] and w.shape[i] == "Xx" and w.shape[j] in ("Xx", "X") and w.gap(max(i, j)) in (("", ".") if w.shape[min(i, j)] == "X" else ("",)) and (score[i] > threshold - 45 or _somebody(w, i)) and not TITLE.match(w.low[i]) and (_core(w, i) not in w.plain | NOT_PEOPLE or _somebody(w, i)):
                    name[i] = True
    # a surname given once with its first name comes back alone: the same word is the same person all through the text
    sure = {_core(w, i) for i in range(n) if name[i] and (score[i] > 40 or not english) and w.shape[i] != "X" and len(_core(w, i)) > 2}
    sure -= w.plain | NOT_PEOPLE
    for i in range(n):
        if w.shape[i] not in ("x", "X") and _core(w, i) in sure:
            name[i] = True
    # initials and the small words inside a name: "E. Kanar", "R.J. van der Merwe"
    for i in range(n - 1, -1, -1):
        if not name[i] and i + 1 < n and name[i + 1] and ((w.shape[i] == "X" or w.shape[i] == "XX" and len(w.words[i]) < 4 and w.gap(i) != "") and w.gap(i + 1) in (".", "") or w.low[i] in JOIN and w.gap(i + 1) == "" and (i and (name[i - 1] or w.shape[i - 1] in ("X", "Xx") or w.low[i - 1] in JOIN))):
            name[i] = True
    if english:                                                    # Durban on its own is a place; Durban beside a name, or after Mr, is somebody
        for i in range(n):
            if name[i] and _core(w, i) in NOT_PEOPLE and not (i and TITLE.match(w.low[i - 1])) and not any(0 <= j < n and name[j] and _core(w, j) not in NOT_PEOPLE and w.gap(max(i, j)) in ("", ".") for j in (i - 1, i + 1)):
                name[i] = False
    for i in range(n - 1):                                         # initials that are not a person's
        if w.shape[i] == w.shape[i + 1] == "X" and w.gap(i + 1) == "." and w.low[i] + w.low[i + 1] in ("us", "uk", "na", "un", "eu", "ie", "eg", "sa", "pm", "am") and not (i + 2 < n and name[i + 2] and w.gap(i + 2) == "." and w.low[i] + w.low[i + 1] not in ("us", "uk", "na")) and not (i and TITLE.match(w.low[i - 1])):
            name[i] = name[i + 1] = False
    # a rank is part of who it is: "Lord Nolan", "Mr Justice Mance"
    for i in range(n - 2, -1, -1):
        if name[i + 1] and TITLE.match(w.low[i]) and w.shape[i] != "x" and w.gap(i + 1) in ("", ".") and w.low[i] not in ("mr", "mrs", "ms", "miss", "dr"):
            name[i] = True
    out: list[tuple[int, int]] = []
    for i in range(n):
        if name[i]:
            a, b = w.spans[i]
            if out and re.fullmatch(r"\.?[ \u00a0-]{0,2}", text[out[-1][1]:a]):
                out[-1] = (out[-1][0], b)
            else:
                out.append((a, b))
    return out
