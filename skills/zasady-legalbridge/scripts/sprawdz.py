"""Lokalne kontrole LegalBridge dla pluginu „zasady-legalbridge”.

Użycie: python sprawdz.py teza|wprowadzenie|polecenie < wejscie.json  ->  JSON na stdout.
Moduły w katalogu agent/ są kopią z LegalBridge (zbuduj.py), nie edytuj ich tutaj.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent.grounding.normalize import normalize_for_quote  # noqa: E402
from agent.weryfikacja import kontrola_tresci, wiernosc_polecen, wprowadzenie  # noqa: E402


def _bez_odstepow(t: str) -> str:
    return " ".join(normalize_for_quote(t).split())


def teza(d: dict) -> dict:
    # Bez źródła albo z pustym cytatem nie ma czego porównać: „dosłowny” byłby fałszywym potwierdzeniem (GPT R27-PL-01).
    puste = [k for k in ("teza", "cytat", "zrodlo") if not isinstance(d.get(k), str) or not _bez_odstepow(d[k])]
    if puste:
        return {"status": "nie_sprawdzono", "blad": "puste_pole", "pola": puste, "cytat_doslowny": None, "uwaga": None}
    teza_, cytat, zrodlo = d["teza"], d["cytat"], d["zrodlo"]
    return {
        "status": "sprawdzono",
        "cytat_doslowny": _bez_odstepow(cytat) in _bez_odstepow(zrodlo),
        "uwaga": kontrola_tresci.kontrola(teza_, cytat, zrodlo, orzeczenie=bool(d.get("orzeczenie")))
        or _odrzucone_ograniczenie(teza_, zrodlo),
    }


def _odrzucone_ograniczenie(teza_: str, zrodlo: str) -> dict | None:
    """GPT R30-04 (T01): teza powtarza dosłownie wyjątek ze źródła, ale go odrzuca („…przed lipcem (to nieprawda)”).
    kontrola() uznaje taki człon za zachowany; pełny most blokuje tezę dopiero progiem poparcia, którego plugin nie ma."""
    k = kontrola_tresci
    if not k._odrzucone_w_tezie(teza_):
        return None
    tz = k.normalizuj(teza_)
    for zdanie in k.KONIEC_ZDANIA.split(k.normalizuj(zrodlo)):
        for czlon in (c.strip(" ,.;") for c in k.DALSZY_CZLON.split(zdanie)[1:]):
            if czlon and czlon in tz and (k.DALSZE_OGRANICZENIE.search(czlon) or k.WYJATKOWE.search(czlon)):
                return {"przyczyna": "odrzucone_ograniczenie", "ograniczenie": czlon}
    return None


def wprowadzenie_(d: dict) -> dict:
    braki = wprowadzenie.bez_wprowadzenia(d["tekst"])
    return {"cytaty_bez_wprowadzenia": braki, "komunikat": wprowadzenie.KOMUNIKAT if braki else ""}


def polecenie(d: dict) -> dict:
    return wiernosc_polecen.sprawdz(d["polecenie"], d["projekt"], d.get("oryginal", ""))


TRYBY = {"teza": teza, "wprowadzenie": wprowadzenie_, "polecenie": polecenie}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in TRYBY:
        print("Użycie: python sprawdz.py teza|wprowadzenie|polecenie < wejscie.json", file=sys.stderr)
        return 2
    dane = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    wynik = TRYBY[argv[1]](dane)
    sys.stdout.buffer.write(json.dumps(wynik, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
    return 1 if "blad" in wynik else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
