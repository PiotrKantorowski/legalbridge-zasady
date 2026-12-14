"""Lokalne kontrole LegalBridge dla pluginu „zasady-legalbridge”.

Użycie: python sprawdz.py teza|wprowadzenie|polecenie|deklaracje < wejscie.json  ->  JSON na stdout.
Moduły w katalogu agent/ są kopią z LegalBridge (zbuduj.py), nie edytuj ich tutaj.
"""

from __future__ import annotations

import json
import re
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


# Research 2.0 (sekcja 4): bez narzędzi źródłowych i rejestru sesji LegalBridge plugin nie może deklarować pełnej kwerendy,
# zweryfikowanych cytatów, ustalonej stosowalności w czasie ani niezależnej recenzji.
DEKLARACJE = {
    "pelna_kwerenda": re.compile(r"\b(pełn\w*|kompletn\w*|wyczerpując\w*) (kwerend|przegląd|research|badani)|przeszukano wszystk", re.I),
    "zweryfikowane_cytaty": re.compile(r"\b(cytat\w*|brzmieni\w*) (\w+ ){0,2}zweryfikowan|\bzweryfikowan\w* (\w+ )?(cytat|brzmieni)"
                                       r"|verified_exact|potwierdzon\w* dosłownoś", re.I),
    "stosowalnosc": re.compile(r"\b(stosowalnoś\w*|prawo właściwe|reżim\w*( czasow\w*)?) (\w+ )?(ustalon|potwierdzon|zweryfikowan|rozstrzygnię)", re.I),
    "niezalezna_recenzja": re.compile(r"\bniezależn\w* (recenzj|kontrol|model|weryfikacj|ocen)|independent_model", re.I),
}


def _slownik(v) -> dict:
    return v if isinstance(v, dict) else {}


def _wszystkie(wartosci: dict, dozwolone: set) -> bool:
    """Niepusty zbiór i każda wartość dozwolona - brak danych nigdy nie daje zgody."""
    return bool(wartosci) and all(v in dozwolone for v in wartosci.values())


def podstawy(raport: dict | None) -> dict:
    """R2-09 (odbiór GPT runda 2): każdą deklarację dopuszcza osobno konkretna część raportu legal_research2_validate.

    `status: consistent` i `finalVerification: performed` są warunkiem koniecznym, nie wystarczającym. Brak pola, pusta
    lista, blokada (`blocking`) albo brak rejestru to zawsze brak podstawy. Wynik: rodzaj -> lista niespełnionych warunków."""
    if not isinstance(raport, dict):
        return {r: ["brak_raportu"] for r in DEKLARACJE}
    etapy, warstwy = _slownik(raport.get("stages")), _slownik(raport.get("statusLayers"))
    braki = set(raport.get("missing") or []) if isinstance(raport.get("missing"), list) else {"missing_nieczytelne"}
    temporal = _slownik(raport.get("temporal"))
    wspolne = [w for w, ok in (
        ("status_nie_consistent", raport.get("status") == "consistent"),
        ("weryfikacja_koncowa_niewykonana", etapy.get("finalVerification") == "performed"),
        ("blokada", raport.get("blocking") == []),
        ("rejestr_niedostepny", _slownik(raport.get("session")).get("ledgerAvailable") is True
         and "ledger_unavailable" not in braki and "ledger_limit_reached" not in braki),
        ("dowody_niesprawdzone", etapy.get("evidence") == "ok"),
        # R3-01: `blocking=[]` to tylko bramka R2; odpowiedź wstrzymana przez weryfikację bazową (albo bez decyzji) nie
        # daje podstawy żadnej deklaracji.
        ("odpowiedz_niewydana", _slownik(raport.get("answerRelease")).get("status") == "released"
         and _slownik(raport.get("answerRelease")).get("baseStatus") == "released" and "answer_not_released" not in braki),
    ) if not ok]

    def warunki(*pary) -> list:
        return wspolne + [w for w, ok in pary if not ok]

    decyzje = [_slownik(x) for x in temporal.get("decisions") or []] if isinstance(temporal.get("decisions"), list) else []
    silnik = [_slownik(x) for x in temporal.get("engine") or []] if isinstance(temporal.get("engine"), list) else []
    return {
        "pelna_kwerenda": warunki(
            ("kwerendy_niewykonane", etapy.get("queries") == "performed" and "no_queries_in_ledger" not in braki),
            ("zakres_kwerendy_niepelny", _wszystkie(_slownik(warstwy.get("queryScope")), {"complete"})),
            ("recenzja_kompletnosci_niewykonana", etapy.get("completenessReview") == "performed_host_assisted"),
            ("luki_recenzji_lub_hipotezy", not braki & {"completeness_review_gaps", "hypotheses_not_examined",
                                                         "final_verification_before_last_queries"}),
            ("plan_niezarejestrowany", etapy.get("plan") == "registered_ex_ante" and etapy.get("issuePlanControl") == "ok"),
        ),
        "zweryfikowane_cytaty": warunki(
            ("odczyty_niewykonane", etapy.get("reads") == "performed"),
            ("cytat_niezweryfikowany_doslownie", _wszystkie(_slownik(warstwy.get("sourceVerification")), {"verified_exact"})),
            ("graf_niesprawdzony", etapy.get("graph") == "ok"),
        ),
        "stosowalnosc": warunki(
            ("prawo_w_czasie_nierozstrzygniete", temporal.get("status") == "resolved" and etapy.get("temporal") == "resolved"),
            ("decyzja_nierozstrzygnieta", bool(decyzje) and all(x.get("status") == "resolved" for x in decyzje)
             and _wszystkie(_slownik(warstwy.get("applicability")), {"resolved"})),
            ("silnik_nie_potwierdzil", bool(silnik) and len(silnik) == len(decyzje)
             and all(_slownik(x.get("decision")).get("status") == "resolved" for x in silnik)
             and not temporal.get("engineMismatches") and not temporal.get("validatorCodes")),
        ),
        # Ani plugin, ani lokalny agent nie potwierdzają niezależnej recenzji (najwyżej second_pass_same_model).
        "niezalezna_recenzja": ["niezalezna_recenzja_niedostepna"],
    }


def deklaracje(d: dict) -> dict:
    """Deklaracje w odpowiedzi bez podstawy. Pełną kwerendę, zweryfikowane cytaty i stosowalność dopuszcza każdą osobno
    raport legal_research2_validate lokalnego agenta (podstawy()); niezależnej recenzji nie potwierdza nic."""
    tekst = d.get("tekst") if isinstance(d.get("tekst"), str) else ""
    raport = d.get("raport_research2") if isinstance(d.get("raport_research2"), dict) else None
    braki = podstawy(raport)
    trafienia = []
    for rodzaj, wzor in DEKLARACJE.items():
        for m in wzor.finditer(tekst):
            if braki[rodzaj]:
                trafienia.append({"rodzaj": rodzaj, "fragment": m.group(0), "brak_podstawy": braki[rodzaj]})
    return {"wariant": "lokalny_agent_z_rejestrem" if raport else "offline_bez_rejestru",
            "raport_poparty": {r: not b for r, b in braki.items() if r != "niezalezna_recenzja"},
            "deklaracje_bez_podstawy": trafienia,
            "komunikat": "Usuń albo osłab te deklaracje: bez danych z rejestru sesji LegalBridge (wykonane kwerendy i pełny"
                         " zakres, dosłownie zweryfikowany cytat, rozstrzygnięta decyzja temporalna) nie wolno twierdzić,"
                         " że kwerenda była pełna, cytaty zweryfikowane, stosowalność ustalona ani że odpowiedź przeszła"
                         " niezależną kontrolę." if trafienia else ""}


TRYBY = {"teza": teza, "wprowadzenie": wprowadzenie_, "polecenie": polecenie, "deklaracje": deklaracje}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in TRYBY:
        print("Użycie: python sprawdz.py teza|wprowadzenie|polecenie|deklaracje < wejscie.json", file=sys.stderr)
        return 2
    dane = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
    wynik = TRYBY[argv[1]](dane)
    sys.stdout.buffer.write(json.dumps(wynik, ensure_ascii=False, indent=1).encode("utf-8") + b"\n")
    return 1 if "blad" in wynik else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
