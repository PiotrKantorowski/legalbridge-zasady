"""Cytat blokowy bez wprowadzenia - port `BramkaCytatow::bezWprowadzenia` z Asystenta LexPilot (53387f56, 1.12.2026).

Decyzja właściciela (e-book „Reklama aptek”): każdy cytat ma wprowadzenie - kilka słów albo zdanie, kto i o czym mówi -
i tworzy z nim logiczną całość. Brak wprowadzenia: nad blokiem (>) stoi nagłówek, inny cytat albo podpis źródła bez
dwukropka („SN, wyrok z 2.10.2007 r., II CSK 289/07”; „SA w Krakowie, I ACa 99/13:” to krótkie wprowadzenie). Cytat
wyrwany ze zdania: zaczyna się w pół zdania (mała litera, [...], …), a wiersz nad nim kończy zdanie kropką. Cytat na
samym początku tekstu nie jest oceniany; przekład pod oryginałem („Tłumaczenie…”) też nie.
"""

from __future__ import annotations

import re

KOMUNIKAT = ("cytat nie ma wprowadzenia albo jest wyrwany ze zdania - poprzedź go zdaniem, kto i o czym mówi,"
             " tak by razem tworzyły logiczną całość.")
_MIN_CYTAT = 25
_SYGNATURA = re.compile(
    r"(?<![^\W_])(?<!/)((?:[IVXL]{1,6}\s+)?[A-Z][A-Za-z]{0,6}(?:/[A-Z][a-z]{1,3})?(?:\s+[A-Z][a-z]{0,3})?\s+\d{1,6}/\d{2,4})(?![\d/])"
)
_ODESLANIE = re.compile(r"(?<![^\W\d_])(?:zob|por|vide|cf)(?![^\W\d_])", re.IGNORECASE)
_ODWOLANIE_DO_PRZEPISU = re.compile(r"(?<![^\W\d_])(?:art\.|§)", re.IGNORECASE)
_NAGLOWEK = re.compile(r"\s*#{1,6}\s|\s*\*\*[^*]+\*\*\s*$")
_POMINIECIE = re.compile(r"\[\s*(?:\.\.\.|…)\s*\]|\(\s*(?:\.\.\.|…)\s*\)|\.\.\.|…")
_KONIEC_ZDANIA = re.compile(r"[.!?][”\")]*\s*$")
_PRZEKLAD = re.compile(r"t[łl]umaczeni|przek[łl]ad|orygina[łl]", re.IGNORECASE)


def _podpis(linia: str) -> bool:
    """Wiersz to sam podpis źródła: kończy się sygnaturą (ewentualnie z adresem), bez „zob.”/„por.”."""
    if not linia or len(linia) > 160 or _ODESLANIE.search(linia):
        return False
    trafienia = list(_SYGNATURA.finditer(linia))
    return bool(trafienia) and bool(
        re.fullmatch(r"[\s.,;:)\]*_]*(?:\(https?://[^)\s]*\))?[\s.,;:)\]*_]*", linia[trafienia[-1].end(1):]))


def bez_wprowadzenia(tekst: str) -> list[str]:
    """Cytaty blokowe bez wprowadzenia albo wyrwane ze zdania (tekst cytatu, wiersze złączone spacją)."""
    wynik: list[str] = []
    linie = (tekst or "").splitlines()
    przed: dict | None = None
    od: int | None = None
    for i, linia in enumerate([*linie, ""]):
        if re.match(r"\s*>", linia):
            od = i if od is None else od
            continue
        if od is not None:
            blok = [re.sub(r"^\s*>\s?", "", wiersz).strip() for wiersz in linie[od:i]]
            # Podpis pod cytatem („— SN, III CZP 1/20”) nie jest częścią cytatu.
            cytat = " ".join(w for w in blok if w and not re.match(r"[—–-]\s", w))
            pierwszy = blok[0].strip(" \t\"'„”“‟«»‚‘’")
            if przed is not None and len(cytat) >= _MIN_CYTAT and not _PRZEKLAD.search(przed["tekst"]):
                # Przepis pod nagłówkiem, który go wskazuje („### Zgłoszenie (art. 33 ust. 1–4 RODO)” + „1. W przypadku…”), sam się
                # przedstawia - kalibracja Asystenta 1.12.2026 (6696cfb6): 27 z 37 oznaczeń z produkcji było tego rodzaju.
                przepis = przed["naglowek"] and bool(re.match(r"Art\.\s*\d", pierwszy) or (
                    _ODWOLANIE_DO_PRZEPISU.search(przed["tekst"]) and re.match(r"(?:§|\d+[a-z]?[.)]\s|ust\.|pkt)", pierwszy)))
                brak = (przed["naglowek"] and not przepis) or przed["cytat"] or (_podpis(przed["tekst"]) and not przed["tekst"].endswith(":"))
                wyrwany = (bool(_POMINIECIE.match(pierwszy)) or pierwszy[:1].islower()) and bool(_KONIEC_ZDANIA.search(przed["tekst"]))
                if brak or wyrwany:
                    wynik.append(cytat)
            przed = {"tekst": "", "naglowek": False, "cytat": True}
            od = None
        if linia.strip():
            przed = {"tekst": linia.strip(), "naglowek": bool(_NAGLOWEK.match(linia)), "cytat": False}
    return wynik
