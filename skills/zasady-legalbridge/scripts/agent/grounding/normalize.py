from __future__ import annotations

import re
import unicodedata

from agent.weryfikacja.tekst import TYPOGRAFIA

# Jedna regula typografii dla zapisu cytatu i weryfikacji odpowiedzi (agent.weryfikacja.tekst, 3.11.2026).
QUOTE_TRANSLATION = TYPOGRAFIA

TOKEN_PATTERN = re.compile(r"[\wąćęłńóśźżĄĆĘŁŃÓŚŹŻ]+", re.UNICODE)
SENTENCE_BOUNDARY_PATTERN = re.compile(r"[.!?;](?:\s+|$)|\n+")
NUMBER_PATTERN = re.compile(r"\b\d+(?:[.,]\d+)?\b")
INTRA_WORD_HYPHEN = re.compile(r"(?<=[^\W\d_])-\s*(?=[^\W\d_])")

# Legal-writing abbreviations that end in a period without ending a sentence. A plain
# "split after . ! ? ;" treats "art." as a full stop, so a claim citing e.g. "art. 249
# k.s.h. o uchylenie..." got its supporting clause decapitated right after "art." -
# leaving only the citation stub as the "sentence" and starving the recall score that
# decides whether a correctly-quoted claim gets released. Case-insensitive; embedded
# dots (k.s.h., m.in.) are matched whole since the backward scan below keeps them.
NON_TERMINAL_ABBREVIATIONS = {
    "art", "ust", "pkt", "poz", "nr", "sygn", "r", "s", "cz", "wyd", "red", "cyt",
    "tj", "np", "zob", "por", "wyr", "post", "uchw", "ww", "tzw", "tzn", "m.in", "tut",
    "k.c", "k.k", "k.p.c", "k.p.k", "k.p.a", "k.s.h", "k.r.o", "u.p.d.o.f", "u.p.d.o.p",
    # Odbiór GPT R11 (R11-LB-01): dalsze człony odesłań („art. 5¹ zd. 2”, „lit. a”, „Dz. U.”).
    "zd", "lit", "akap", "tir", "rozdz", "zał", "dz", "dz.u",
}

POLISH_STOPWORDS = {
    "a", "aby", "albo", "ale", "ani", "bo", "by", "być", "co", "czy", "dla", "do", "gdy", "i",
    "ich", "jak", "jako", "jest", "jeżeli", "lub", "ma", "między", "na", "niech", "o", "od", "oraz",
    "po", "pod", "przez", "przy", "się", "są", "ta", "tak", "to", "u", "w", "we", "więc", "z", "za",
    "ze", "że", "który", "która", "które", "tym", "tego", "tej", "ten", "może", "mogą", "powinien",
}

NEGATION_TOKENS = {
    "nie", "brak", "bez", "zakaz", "zakazane", "niedopuszczalne", "wyklucza", "niemożliwe", "cannot",
    "not", "no", "without", "prohibited", "forbidden", "excluded",
    # Odwrócenie znaczenia całej tezy („Nieprawdą jest, że…”, „Błędny jest pogląd, że…”) - 0.27.4.
    "nieprawda", "nieprawdą", "nieprawdziwy", "nieprawdziwe", "błędny", "błędne", "błędna", "błędnie",
    "nietrafny", "nietrafne", "nietrafna", "nietrafnie", "chybiony", "chybione", "chybiona",
}


def normalize_for_match(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value or "").translate(QUOTE_TRANSLATION)
    return re.sub(r"\s+", " ", normalized).strip()


def normalize_for_compare(value: str) -> str:
    return normalize_for_match(value).casefold()


def normalize_for_quote(value: str) -> str:
    """Postać do porównania cytatu dosłownego: bez NFKC i bez ujednolicania wielkości liter.

    NFKC zamieniało indeks górny na cyfrę, więc cytat „art. 641” przechodził przy źródle
    „art. 64¹” (inny przepis). Zostaje tylko to, co wstawia renderowanie strony: odstępy,
    typograficzne cudzysłowy i myślniki.
    """
    normalized = unicodedata.normalize("NFC", value or "").translate(QUOTE_TRANSLATION)
    # Badanie RAG 28.11.2026 (E3, port z Asystenta): dywiz miedzy literami pomijany po obu stronach - wyraz
    # przeniesiony w tekscie z PDF ("przed-\nsiebiorca") nie daje falszywego "not_found".
    normalized = INTRA_WORD_HYPHEN.sub("", normalized)
    return re.sub(r"\s+", " ", normalized).strip()


# Przedrostki, które odwracają znaczenie słowa: „ważna”/„nieważna”, „skuteczna”/„bezskuteczna”.
# Lista NEGATION_TOKENS łapie tylko osobne słowa („nie”, „brak”), a zdanie z jednym
# słowem różniącym się przedrostkiem mieściło się w progu podobieństwa jako potwierdzenie.
POLARITY_PREFIXES = ("nie", "bez")


def polarity_conflict(left: list[str], right: list[str]) -> bool:
    """Czy jedno słowo występuje po jednej stronie wprost, a po drugiej z przedrostkiem przeczącym."""
    a, b = set(left), set(right)
    for first, second in ((a, b), (b, a)):
        for word in first - second:
            if len(word) >= 3 and any(prefix + word in second and prefix + word not in first for prefix in POLARITY_PREFIXES):
                return True
    return False


def tokens(value: str, *, content_only: bool = False) -> list[str]:
    result = [item.casefold() for item in TOKEN_PATTERN.findall(normalize_for_match(value))]
    if content_only:
        return [item for item in result if item not in POLISH_STOPWORDS and len(item) > 1]
    return result


def numbers(value: str) -> set[str]:
    return {item.replace(",", ".") for item in NUMBER_PATTERN.findall(normalize_for_match(value))}


def _is_abbreviation_period(text: str, period_index: int) -> bool:
    start = period_index
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] == "."):
        start -= 1
    word = text[start:period_index].strip(".").casefold()
    return word in NON_TERMINAL_ABBREVIATIONS


def sentences(value: str) -> list[str]:
    normalized = normalize_for_match(value)
    boundaries = [0]
    for match in SENTENCE_BOUNDARY_PATTERN.finditer(normalized):
        end = match.end()
        mark_index = match.start()
        if (
            normalized[mark_index] == "."
            and mark_index > 0
            and _is_abbreviation_period(normalized, mark_index)
        ):
            continue
        # R11-LB-01: wielokropek (NFKC: „…” → „...”) przed małą literą to kontynuacja zdania, nie jego koniec.
        if normalized.endswith("...", 0, mark_index + 1) and normalized[end:end + 1].islower():
            continue
        boundaries.append(end)
    if boundaries[-1] != len(normalized):
        boundaries.append(len(normalized))
    result = [normalized[start:end].strip() for start, end in zip(boundaries, boundaries[1:])]
    return [item for item in result if item]


def sentence_lead(text: str, position: int) -> str:
    """Początek zdania przed pozycją: „Nie jest prawdą, że” dla fragmentu dopasowanego w środku zdania."""
    # Znak-wartownik zamyka prefiks, więc ostatnie „zdanie” to dokładnie część przed pozycją
    # (z tymi samymi wyjątkami skrótów co sentences()).
    tail = _sentinel(text, position)
    last = sentences(text[:position] + tail)[-1]
    return last[:-len(tail)].strip()


def _sentinel(text: str, position: int) -> str:
    # Wartownik niesie wielkość pierwszej litery cytatu - od niej zależy, czy wielokropek tuż przed cytatem kończy zdanie.
    return ("a" if text[position:position + 1].islower() else "") + "\ue000"


def sentences_before(text: str, position: int) -> list[str]:
    """Pełne zdania przed zdaniem zawierającym pozycję, w tej samej postaci co sentence_lead().

    Odbiór GPT R10 (R10-LB-01): granicę zdania ustalamy w jednej reprezentacji - porównanie sentence_lead() (NFKC, „5¹” → „51”)
    z tekstem przed cytatem bez NFKC dawało fałszywą różnicę i pomijało stanowisko sądu zapisane przy cytacie."""
    return sentences(text[:position] + _sentinel(text, position))[:-1]


# Zwroty z „nie”, które niczemu nie przeczą, tylko wzmacniają twierdzenie („Nie ulega wątpliwości, że A”) - przegląd przed audytem
# rundy 7: liczone jako przeczenie dawały fałszywe potwierdzenie tezy „Nie jest prawdą, że A” i blokowały wierne cytaty.
AFFIRMATIVE_NEGATION = re.compile(r"(?<!\w)nie\s+(?:ulega\w*|budzi\w*|by\w*|ma\w*|miał\w*|wzbudza\w*)\s+(?:\w+\s+){0,1}?wątpliwości"
                                  r"|(?<!\w)nie\s+tylko(?!\w)|(?<!\w)nie\s+sposób\s+nie(?!\w)", re.IGNORECASE)


def has_negation(value: str) -> bool:
    return any(item in NEGATION_TOKENS for item in tokens(AFFIRMATIVE_NEGATION.sub(" ", value)))


def bigrams(items: list[str]) -> set[tuple[str, str]]:
    return set(zip(items, items[1:]))
