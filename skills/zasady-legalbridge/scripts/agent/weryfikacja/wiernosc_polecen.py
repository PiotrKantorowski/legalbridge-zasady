"""Deterministyczna kontrola wierności poleceniu (sekcja 6 przekazania 7.12.2026, praca „I Know Better Than You”).

Model redagujący potrafi po cichu zawęzić albo złagodzić jasne polecenie prawnika („Net 7” -> „7 dni dla kwot
bezspornych”). Kontrola bez modelu: z polecenia wyciąga jawne parametry (kwoty, procenty, terminy, daty, strony,
liczby, „bez X”, „wyłącznie X”) i sprawdza, czy są w projekcie; szuka w projekcie kwalifikatorów, których nie ma ani
w poleceniu, ani w redagowanym oryginale. Każde trafienie to odstępstwo „do oceny” prawnika - nic nie jest blokowane.

Reguły są w wiernosc_polecen_v3.json - ta sama treść i suma SHA-256 co resources/wiernosc-polecen/reguly-v3.json
w Asystencie LexPilot (App\\Dokumenty\\WiernoscPolecen). Algorytm musi być identyczny w obu produktach.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

PLIK_REGUL = Path(__file__).with_name("wiernosc_polecen_v3.json")
STATUS = "do oceny"
ZMIENNA_FLAGI = "LEGALBRIDGE_WIERNOSC_POLECEN"
_SPACJE = str.maketrans({" ": " ", " ": " ", " ": " ", " ": " ", "–": "-", "—": "-", "−": "-"})


def wlaczona() -> bool:
    """Decyzja właściciela 7.12.2026: funkcja dostępna domyślnie; wyłącza ją tylko jawne 0/false/nie/off."""
    return os.environ.get(ZMIENNA_FLAGI, "").strip().lower() not in {"0", "false", "nie", "no", "off"}


@lru_cache(maxsize=1)
def reguly() -> dict[str, Any]:
    return json.loads(PLIK_REGUL.read_text(encoding="utf-8"))


def sha_regul() -> str:
    return hashlib.sha256(PLIK_REGUL.read_bytes()).hexdigest()


def instrukcja() -> str:
    return str(reguly()["instrukcja"])


def normalizuj(tekst: str) -> str:
    return re.sub(r"\s+", " ", (tekst or "").lower().translate(_SPACJE)).strip()


@lru_cache(maxsize=256)
def _wzorzec(wzorzec: str) -> re.Pattern[str]:
    return re.compile(wzorzec.replace("{L}", reguly()["litery"]))


def _kontekst(tekst: str, od: int, do: int) -> str:
    k = int(reguly()["kontekst_znakow"])
    return tekst[max(0, od - k):do + k].strip()


def _rdzen(slowo: str) -> str:
    return slowo if len(slowo) <= 4 else slowo[:max(4, len(slowo) - 3)]


def _fraza(slowa: list[str]) -> re.Pattern[str]:
    litery = reguly()["litery"]
    return re.compile("(?<![" + litery + "])" + " ".join(re.escape(_rdzen(s)) + "[" + litery + "]*" for s in slowa))


def _liczba(calkowita: str, ulamek: str | None) -> str:
    cyfry = re.sub(r"[ .]", "", calkowita).lstrip("0") or "0"
    ulamek = (ulamek or "").rstrip("0")
    return cyfry + ("." + ulamek if ulamek else "")


def _jednostka(slowo: str) -> str:
    for klucz in sorted(reguly()["parametry"]["jednostki"], key=len, reverse=True):
        if slowo.startswith(klucz):
            return reguly()["parametry"]["jednostki"][klucz]
    return slowo


def parametry(tekst: str) -> list[dict[str, Any]]:
    """Jawne parametry w kolejności wystąpienia: typ, kanon (do porównania), tekst (jak w źródle), od, do."""
    p = reguly()["parametry"]
    t = normalizuj(tekst)
    wynik: list[dict[str, Any]] = []
    zajete: list[tuple[int, int]] = []

    def dodaj(typ: str, kanon: str, m: re.Match[str]) -> None:
        wynik.append({"typ": typ, "kanon": kanon, "tekst": m.group(0).strip(), "od": m.start(), "do": m.end()})
        zajete.append((m.start(), m.end()))

    for m in _wzorzec(p["kwota_tys"]).finditer(t):
        wartosc = int(m.group(1)) * 1000 + int(((m.group(2) or "") + "000")[:3])
        dodaj("kwota", str(wartosc) + " " + p["waluty"].get(m.group(3), m.group(3)), m)
    for m in _wzorzec(p["kwota"]).finditer(t):
        if not any(a < m.end() and m.start() < b for a, b in zajete):
            dodaj("kwota", _liczba(m.group(1), m.group(2)) + " " + p["waluty"].get(m.group(3), m.group(3)), m)
    for m in _wzorzec(p["procent"]).finditer(t):
        dodaj("procent", _liczba(m.group(1), m.group(2)) + "%", m)
    for m in _wzorzec(p["termin"]).finditer(t):
        dodaj("termin", str(int(m.group(1))) + " " + _jednostka(m.group(2)), m)
    for m in _wzorzec(p["termin_net"]).finditer(t):
        dodaj("termin", str(int(m.group(1))) + " d", m)
    for m in _wzorzec(p["data"]).finditer(t):
        dodaj("data", f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}", m)
    for m in _wzorzec(p["data_iso"]).finditer(t):
        dodaj("data", f"{m.group(1)}-{m.group(2)}-{m.group(3)}", m)
    for m in _wzorzec(p["data_slownie"]).finditer(t):
        dodaj("data", f"{m.group(3)}-{p['miesiace'].index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}", m)
    for id_strony, wzorzec in p["strony"].items():
        m = _wzorzec("(?<![{L}])(?:" + wzorzec + ")").search(t)
        if m:
            dodaj("strona", id_strony, m)
    for m in _wzorzec(p["odeslanie"]).finditer(t):
        zajete.append((m.start(), m.end()))
    for m in _wzorzec(p["liczba"]).finditer(t):
        if not any(a < m.end() and m.start() < b for a, b in zajete):
            dodaj("liczba", str(int(m.group(1))), m)
    wynik.sort(key=lambda x: (x["od"], x["typ"]))
    return _obowiazki(t, wynik)


def _obowiazki(t: str, wynik: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """v2 (R24-WIER-02): obowiązek parametru - najbliższe słowo z listy obowiązków w tym samym odcinku zdania, najpierw
    przed parametrem, potem po nim, w odległości do obowiazek_znakow („odsetki 5%, kara 10%”). None, gdy takiego nie ma."""
    p = reguly()["parametry"]
    granice = [(m.start(), m.end()) for m in _wzorzec(p["segment"]).finditer(t)]
    slowa = [(o["id"], m.start(), m.end()) for o in p["obowiazki"] for m in _wzorzec(o["wzorzec"]).finditer(t)]
    for x in wynik:
        od, do = max(0, x["od"] - p["obowiazek_znakow"]), min(len(t), x["do"] + p["obowiazek_znakow"])
        for a, b in granice:
            if b <= x["od"]:
                od = max(od, b)
            elif a >= x["do"]:
                do = min(do, a)
        przed = po = None
        for s in slowa:
            if s[1] >= od and s[2] <= x["od"] and (przed is None or s[2] > przed[2]):
                przed = s
            elif s[1] >= x["do"] and s[2] <= do and (po is None or s[1] < po[1]):
                po = s
        wybrany = przed or po
        x["obowiazek"] = wybrany[0] if wybrany else None
    return wynik


def _zamiana(x: dict[str, Any], projekt: list[dict[str, Any]], proj: str) -> dict[str, Any] | None:
    """Wartość z polecenia stoi w projekcie przy innym obowiązku, a przy obowiązku z polecenia jest inna (zamiana)."""
    if x["obowiazek"] is None or x["typ"] in ("liczba", "strona"):
        return None
    inny = None
    for y in projekt:
        if y["typ"] == x["typ"] and y["obowiazek"] == x["obowiazek"]:
            if y["kanon"] == x["kanon"]:
                return None
            inny = inny or y
    if inny is None:
        return None
    nazwa = {o["id"]: o["opis"] for o in reguly()["parametry"]["obowiazki"]}[x["obowiazek"]]
    return {
        "typ": "parametr", "id": x["typ"], "wartosc": x["tekst"], "fragment": _kontekst(proj, inny["od"], inny["do"]),
        "opis": f"Polecenie wiąże „{x['tekst']}” z: {nazwa}, a projekt ma tam „{inny['tekst']}”.", "status": STATUS,
    }


def _slowa_tresci(fraza: str, pomin_przymiotniki: bool) -> list[str]:
    p = reguly()["parametry"]
    slowa: list[str] = []
    for slowo in fraza.split(" "):
        if slowo in p["przyimki"]:
            if slowa:
                break
            continue
        slowa.append(slowo)
    if pomin_przymiotniki:
        while len(slowa) > 1 and any(slowa[0].startswith(x) for x in p["bez_przymiotniki"]):
            slowa.pop(0)
    return slowa[:2]


def _kanaly(t: str) -> list[tuple[str, int, int]]:
    """Kanały doręczenia w kolejności reguł; dopasowanie zajęte przez wcześniejszy kanał pomijane („poczta elektroniczna”)."""
    wynik: list[tuple[str, int, int]] = []
    for k in reguly()["parametry"]["kanaly"]:
        for m in _wzorzec(k["wzorzec"]).finditer(t):
            if not any(a < m.end() and m.start() < b for _, a, b in wynik):
                wynik.append((k["id"], m.start(), m.end()))
    return wynik


def _inny_kanal(proj: str, od: int, do: int, dozwolone: set[str]) -> tuple[str, int, int] | None:
    """v3 (R25-LB-05): inny kanał przy tej samej czynności - w klauzuli zdania z X albo w następnym zdaniu z „także”, „dopuszcza”..."""
    p = reguly()["parametry"]
    zdania = [(m.start(), m.end()) for m in _wzorzec(p["zdanie"]).finditer(proj)]
    klauzule = [(m.start(), m.end()) for m in _wzorzec(p["klauzula"]).finditer(proj)]
    z0 = max([b for a, b in zdania if b <= od], default=0)
    z1 = min([a for a, b in zdania if a >= do], default=len(proj))
    k0 = max([z0, *[b for a, b in klauzule if b <= od]])
    k1 = min([z1, *[a for a, b in klauzule if a >= do]])
    zakresy = [(k0, k1)]
    nastepne = min([a for a, b in zdania if a > z1], default=len(proj))
    nast = proj[z1:nastepne]
    # v4 (R26): następne zdanie z innym przedmiotem na początku („Faktury można też…” po „Zawiadomienia pocztą.”) to inna czynność.
    pierwsze = re.findall(r"[^\W\d_]+", nast)[:1]
    wlasne = re.findall(r"[^\W\d_]+", proj[z0:z1])[:1]
    inny_przedmiot = bool(pierwsze and wlasne and len(pierwsze[0]) >= 4 and pierwsze[0][:4] != wlasne[0][:4]
                          and not _wzorzec(p["dodatkowo"]).fullmatch(pierwsze[0]))
    if _wzorzec(p["dodatkowo"]).search(nast) and not inny_przedmiot:
        zakresy.append((z1, nastepne))
    return next((k for k in _kanaly(proj) if k[0] not in dozwolone and any(a <= k[1] and k[2] <= b for a, b in zakresy)), None)


def sprawdz(polecenie: str, projekt: str, oryginal: str = "") -> dict[str, Any]:
    """Odstępstwa projektu od polecenia. `oryginal` - redagowany tekst (kwalifikator już w nim obecny nie jest odstępstwem)."""
    r = reguly()
    pol, proj, orig = normalizuj(polecenie), normalizuj(projekt), normalizuj(oryginal)
    trafienia: list[dict[str, Any]] = []

    for k in r["kwalifikatory"]:
        w = _wzorzec(k["wzorzec"])
        m = w.search(proj)
        w_poleceniu = w.search(pol) or ("w_poleceniu_takze" in k and _wzorzec(k["w_poleceniu_takze"]).search(pol))
        if m and not w_poleceniu and not w.search(orig):
            trafienia.append({
                "typ": "kwalifikator", "id": k["id"], "wartosc": m.group(0).strip(),
                "fragment": _kontekst(proj, m.start(), m.end()),
                "opis": f"Projekt dodaje „{m.group(0).strip()}” ({k['opis']}), czego nie ma w poleceniu.",
                "status": STATUS,
            })

    parametry_projektu = parametry(projekt)
    w_projekcie = {(x["typ"], x["kanon"]) for x in parametry_projektu}
    # v3 (R25-LB-04): obowiązek w kluczu - ta sama wartość dla dwóch obowiązków jest sprawdzana przy każdym z nich;
    # brak wartości w projekcie zgłaszany raz.
    widziane: set[tuple[str, str, str | None]] = set()
    brak: set[tuple[str, str]] = set()
    for x in parametry(polecenie):
        klucz = (x["typ"], x["kanon"])
        if (*klucz, x["obowiazek"]) in widziane:
            continue
        widziane.add((*klucz, x["obowiazek"]))
        if x["typ"] == "liczba":
            # Liczba bez jednostki może stać w projekcie w każdej roli (np. „3 egzemplarze”, „3 raty”).
            if re.search(r"(?<![0-9])" + re.escape(x["kanon"]) + r"(?![0-9])", proj):
                continue
        elif klucz in w_projekcie:
            z = _zamiana(x, parametry_projektu, proj)
            if z:
                trafienia.append(z)
            continue
        if klucz in brak:
            continue
        brak.add(klucz)
        trafienia.append({
            "typ": "parametr", "id": x["typ"], "wartosc": x["tekst"], "fragment": "",
            "opis": f"Projekt nie zawiera parametru z polecenia ({x['typ']}): „{x['tekst']}”.",
            "status": STATUS,
        })

    p = r["parametry"]
    przeczenie = _wzorzec(p["przeczenie_przed"])
    for m in _wzorzec(p["bez"]).finditer(pol):
        fraza = m.group(1)
        if fraza.split(" ")[0] in p["bez_pomin"]:
            continue
        slowa = _slowa_tresci(fraza, True)
        if not slowa:
            continue
        for n in _fraza(slowa).finditer(proj):
            if not przeczenie.search(proj[max(0, n.start() - 30):n.start()]):
                trafienia.append({
                    "typ": "bez", "id": "bez", "wartosc": m.group(0), "fragment": _kontekst(proj, n.start(), n.end()),
                    "opis": f"Polecenie: „{m.group(0)}”, a projekt zawiera „{n.group(0)}”.", "status": STATUS,
                })
                break

    alternatywa, alternatywa_przed = _wzorzec(p["alternatywa"]), _wzorzec(p["alternatywa_przed"])
    for m in _wzorzec(p["wylacznie"]).finditer(pol):
        slowa = _slowa_tresci(m.group(1), False)
        if not slowa:
            continue
        w_proj = list(_fraza(slowa).finditer(proj))
        if not w_proj:
            trafienia.append({
                "typ": "wylacznie", "id": "wylacznie", "wartosc": m.group(0), "fragment": "",
                "opis": f"Polecenie: „{m.group(0)}”, a w projekcie brak „{' '.join(slowa)}”.", "status": STATUS,
            })
            continue
        # v2 (R24-WIER-02): „wyłącznie pocztą” -> „pocztą lub e-mailem” to dopisany inny sposób, chyba że dopuszcza go polecenie.
        w_pol = _fraza(slowa).search(pol[m.start():])
        alternatywa_w_poleceniu = bool(w_pol and alternatywa.search(pol[m.start() + w_pol.end():]))
        kanaly_pol = _kanaly(pol)
        kanal = next((k for k, a, b in kanaly_pol if w_pol and a < m.start() + w_pol.end() and m.start() + w_pol.start() < b), None)
        if alternatywa_w_poleceniu and kanal is not None:
            # v4 (R26-LB-03): „wyłącznie pocztą lub e-mailem” - każdy kanał polecenia ma zostać w zdaniu projektu z X.
            zdania_pol = [x.end() for x in _wzorzec(p["zdanie"]).finditer(pol, m.start())]
            koniec_pol = zdania_pol[0] if zdania_pol else len(pol)
            wymagane = [k for k, a, _ in kanaly_pol if m.start() <= a < koniec_pol]
            n = w_proj[0]
            zdania_proj = [(x.start(), x.end()) for x in _wzorzec(p["zdanie"]).finditer(proj)]
            z0 = max([b for a, b in zdania_proj if b <= n.start()], default=0)
            z1 = min([a for a, b in zdania_proj if a >= n.end()], default=len(proj))
            obecne = {k for k, a, b in _kanaly(proj) if z0 <= a and b <= z1}
            brak_kanalu = [k for k in dict.fromkeys(wymagane) if k not in obecne]
            if brak_kanalu:
                trafienia.append({
                    "typ": "wylacznie", "id": "wylacznie_pominiety_kanal", "wartosc": m.group(0) + pol[m.end():koniec_pol].rstrip(" ."),
                    "fragment": _kontekst(proj, z0, z1),
                    "opis": f"Polecenie dopuszcza kilka sposobów, a projekt pomija: {', '.join(brak_kanalu)}.", "status": STATUS,
                })
                continue
        for n in w_proj:
            # Polecenie z alternatywą („wyłącznie pocztą lub e-mailem”): sygnał tylko za kanał spoza polecenia.
            a = None if alternatywa_w_poleceniu else alternatywa.search(proj[n.end():])
            przed = not alternatywa_w_poleceniu and alternatywa_przed.search(proj[max(0, n.start() - 30):n.start()])
            inny = None if a or kanal is None else _inny_kanal(proj, n.start(), n.end(), {k for k, _, _ in kanaly_pol})
            if a or inny or przed:
                od, do = (inny[1], inny[2]) if inny else (n.start(), n.end() + (a.end() if a else 0))
                trafienia.append({
                    "typ": "wylacznie", "id": "wylacznie", "wartosc": m.group(0), "fragment": _kontekst(proj, min(od, n.start()), do),
                    "opis": f"Polecenie: „{m.group(0)}”, a projekt dopuszcza też inny sposób.", "status": STATUS,
                })
                break

    return {"wersja": r["wersja"], "do_oceny": len(trafienia), "trafienia": trafienia}


def tekst(wynik: dict[str, Any] | None) -> str | None:
    """Część „Odstępstwa i uwagi” do wklejenia w odpowiedź - jak WiernoscPolecen::tekst w Asystencie.

    Przy braku trafień bez liczby: „0 do oceny” nie może się pojawić obok trafienia ani zamiast niego.
    """
    if wynik is None:
        return None
    linie = [f"{i}. {t['opis']} [{t['status']}]" for i, t in enumerate(wynik.get("trafienia", []), start=1)]
    zgloszone = str(wynik.get("zgloszone") or "").strip()
    brak = zgloszone == "" or re.fullmatch(r"brak odstępstw\.?", zgloszone, re.IGNORECASE) is not None
    if not linie and brak:
        return None
    naglowek = f" - kontrola automatyczna: {len(linie)} do oceny.\n" + "\n".join(linie) if linie else " - kontrola automatyczna bez trafień."
    return "Odstępstwa i uwagi" + naglowek + ("" if brak else "\nZgłoszone przez Asystenta: " + zgloszone)
