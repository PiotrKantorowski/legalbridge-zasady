"""Typografia cytatów - jedna reguła dla zapisu (legal_store_quote) i weryfikacji odpowiedzi.

Przed 3.11.2026 zapis porównywał wyłącznie białe znaki, a weryfikacja odpowiedzi ujednolicała też
cudzysłowy i myślniki: cytat modelu z prostym cudzysłowem odpadał przy zapisie, a przy weryfikacji
by przeszedł. Różnice, które wstawia renderowanie albo przepisywanie (cudzysłów typograficzny vs prosty,
półpauza vs dywiz, twarde spacje), nie są różnicą treści. Wszystko inne - litery, cyfry, indeksy
górne („art. 64¹” to nie „art. 641”), interpunkcja - zostaje i obala cytat.

Zamiana jest 1:1 (znak na znak), więc pozycja w tekście po zamianie jest pozycją w tekście źródła:
porównujemy na kopii, a dowodem zostaje wycinek oryginału z jego typografią.
"""

from __future__ import annotations

TYPOGRAFIA = str.maketrans(
    {
        " ": " ",
        " ": " ",
        " ": " ",
        "“": '"',
        "”": '"',
        "„": '"',
        "‟": '"',
        "«": '"',
        "»": '"',
        "’": "'",
        "‘": "'",
        "‚": "'",
        "–": "-",
        "—": "-",
        "‑": "-",
        "−": "-",
    }
)


def do_porownania(tekst: str) -> str:
    """Postać do porównania cytatu: ta sama długość co wejście (zamiana znak na znak)."""
    return (tekst or "").translate(TYPOGRAFIA)
