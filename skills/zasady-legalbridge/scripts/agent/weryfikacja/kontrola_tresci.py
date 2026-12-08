"""Kontrola treści tezy wobec cytatu (zadanie 3 ujednolicenia z Asystentem, 6.12.2026).

Port semantyki Asystenta LexPilot `app/Research/Weryfikacja/KontrolaTresci.php` (main da56c8b4, rundy R9-R16): po pozytywnej
ocenie leksykalnej (`evaluate_support` = supports) teza musi zachować to, co w zdaniu źródła ogranicza albo określa normę.
Wynik inny niż None obniża dowód do „insufficient” - nigdy odwrotnie; progi `evaluate_support` bez zmian.

Przyczyny (słownik Asystenta):
- `czlon_bez_dowodu` - człon zdania złożonego bez śladu w cytacie (liczby, rdzenie, skutek z tym samym przeczeniem);
- `brak_powiazania` - część tezy bez własnej części źródła: inny wykonawca/adresat, inne słowo treści lub liczba, sklejenie
  członów różnych czynności; od strony źródła - termin, chwila, koszt, kierunek „przed/po”, przesłanka i role (R15-R16);
- `pominiete_ograniczenie` - teza pomija warunek albo wyjątek ograniczający skutek („chyba że”, „w obu przypadkach tylko”);
- `zmieniona_przeslanka` - teza zmienia przesłankę: liczba (także słownie), relacja, jednostka, stopień, zła/dobra wiara,
  wyjątek↔warunek, „niezależnie od”.

Pozycje znaków liczone w `str` (w PHP bajty) - spójnie w obrębie jednego tekstu. Wyrażenia `\\p{L}` jako `[^\\W\\d_]`.
shortcut: reguły leksykalne bez parsera składni (jak w Asystencie) - wymienić razem z Asystentem, gdy dojdzie parser.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable

from .tekst import do_porownania

L = r"[^\W\d_]"
NL = r"(?<![^\W\d_])"
NA = r"(?![^\W\d_])"


def _rx(wzor: str, flagi: int = 0) -> re.Pattern[str]:
    return re.compile(wzor.replace(r"\p{L}", L), flagi)


PRZYPISANIE = _rx(r"(?<!\p{L})(?:przyj\p{L}*|wskaza\p{L}*|wskazuj\p{L}*|stwierdzi\p{L}*|uzna\p{L}*|orzek\p{L}*|podkre[śs]li\p{L}*|"
                  r"zwa[żz]y\p{L}*|wyja[śs]ni\p{L}*|stanowisk\p{L}*|zdaniem|w\s+ocenie|pogl[ąa]d\p{L}*|rozstrzygn\p{L}*|teza|uchwal\p{L}*|"
                  r"przes[ąa]dzi\p{L}*)(?!\p{L})", re.I)
WNIOSEK = _rx(r"^\s*(?:zatem|a\s+zatem|w\s+konsekwencji|wobec\s+tego|dlatego|tym\s+samym|w\s+rezultacie|w\s+efekcie|reasumuj[ąa]c|"
              r"podsumowuj[ąa]c)(?!\p{L})", re.I)
CZLONY = _rx(r",\s+(?:a\s+(?:ponadto|także|również)|a|natomiast|zaś|ponadto|oraz|lecz|ale|jednak|jednakże)\s+|"
             r"\s+(?:a\s+(?:ponadto|także|również)|oraz)\s+", re.I)
ISTOTNY = re.compile(
    r"\b(termin|w\s+ci[ąa]gu|nie\s+p[óo][źz]niej\s+ni[żz]|od\s+(?:dnia\s+)?dor[ęe]czeni|(?:jednego|dw[óo]ch|dwu|trzech|czterech|pi[ęe]ciu|"
    r"sze[śs]ciu|siedmiu|o[śs]miu|dziewi[ęe]ciu|dziesi[ęe]ciu|czternastu|dwudziestu|trzydziestu|jeden|dwa|trzy|cztery|pi[ęe][ćc]|siedem|"
    r"czterna[śs]cie|trzydzie[śs]ci)\s+(dni|dzie[ńn]|tydzie|tygodni|miesi|rok|lat)|\d+\s*(dni|miesi|lat|tygodni)|kar[aęyom]|grzywn|sankcj|"
    r"odsetk|nieważn|bezskuteczn|przedawni|obowiąz|musi|zobowiązan|wyjąt|chyba\s+że|zaskarż|zażaleni|apelacj|odwołani|sprzeciw|"
    r"\d[\d\s]*(zł|%|euro|eur|usd|chf)|za\s+późno|po\s+terminie|uprawomocni|podlega\s+(?:odrzuceniu|oddaleniu|zwrotowi|umorzeniu)|"
    r"wysokości\s+(?:\d|jedn|dw|trz|czter|pię|sześ))", re.I)
ODESLANIE = _rx(r"(?<!\p{L})art\.|§|\b[IVX]+\s+(?:\p{L}|-){1,8}\s+\d+/\d+")
PRZESLANKA = _rx(r"(?<!\p{L})(?:jeżeli|jeśli|gdy|o\s+ile|pod\s+warunkiem|w\s+razie|w\s+przypadku|z\s+wyjątkiem|chyba\s+że|"
                 r"nie\s+dotyczy)(?!\p{L})")
ATRYBUCJA = _rx(r"(?<!\p{L})(?:s[ąa]d\p{L}*|sn|nsa|tk|trybuna\p{L}*|stron\p{L}*|powod\p{L}*|powód|pozwan\p{L}*|skarżąc\p{L}*|"
                r"uczestni\p{L}*|wnioskodaw\p{L}*|organ\p{L}*|utrzymywa\p{L}*|twierdzi\p{L}*|argumentowa\p{L}*|podnosi\p{L}*|podni\p{L}*|"
                r"zarzuca\p{L}*|zarzuci\p{L}*|oznacza|wynika|należy|trzeba)(?!\p{L})")
TERMIN = _rx(
    r"(?<!\p{L})(?:niezwłocznie|bezzwłocznie|natychmiast\p{L}*|dopiero|najpóźniej|najwcześniej|uprzednio|w\s+terminie|w\s+ciągu|przed|"
    r"po|od|na\s+koszt"
    # R16-02: granica „do” tylko z określnikiem czasu i częstotliwość („co miesiąc”).
    r"|do\s+(?:\d|końca|upływu|chwili|czasu|momentu|terminu|zakończenia|rozpoczęcia)|co\s+(?:\p{L}+\s+)?(?:dzień|dni|tydzień|tygodni\p{L}*|"
    r"miesiąc\p{L}*|kwartał\p{L}*|rok|roku|lat\p{L}*|godzin\p{L}*)"
    r"|codziennie|corocznie|comiesięcznie|raz\s+w\s+\p{L}+"
    # Ślepy R16: chwila, miara przed punktem odniesienia i przesłanka wyrażona przyimkiem („na wniosek”, „za zgodą”).
    r"|w\s+(?:dniu|dacie|chwili|momencie)|z\s+(?:chwilą|dniem)|co\s+najmniej|nie\s+(?:później|wcześniej|mniej|dłużej)\s+niż"
    r"|(?:\d+|\p{L}+)\s+(?:dni|dnia|godzin\p{L}*|tygodni\p{L}*|miesięcy|lat)(?:\s+robocz\p{L}*)?\s+(?:przed|po|od)"
    r"|na\s+(?:wniosek|żądanie|wezwanie)|za\s+(?:zgodą|zezwoleniem|uprzednią))(?!\p{L})[^,;]*")
KONCOWKI = frozenset([
    "", "a", "e", "i", "y", "o", "u", "ą", "ę", "ie", "ia", "iu", "ii", "ią", "ię", "io", "em", "om", "ow", "ach", "ami",
    "owi", "owie", "emu", "ego", "ej", "ym", "ych", "ymi", "im", "imi", "ich", "iem", "iom", "iach", "iami", "ek", "ku", "ka", "ki", "kiem",
    "ny", "na", "ne", "ni", "nej", "nego", "nemu", "nym", "nych", "nymi", "nie", "nia", "niu", "niem", "niom", "niach", "enie", "enia", "eniu",
    "eniem", "any", "ana", "ane", "ani", "anego", "anej", "anym", "anych", "ony", "ona", "one", "eni", "onego", "onej", "onym", "onych",
    "ywany", "ywana", "ywane", "ywani", "ywanego", "ywanej", "wany", "wana", "wane", "wani", "zony", "zona", "zone", "zeni", "owany", "owana",
    "owane", "owani", "owanego", "owanej", "je", "ją", "uje", "ują", "ywać", "ać", "ić", "eć", "ł", "ła", "ło", "li", "ły",
    "ył", "yła", "yło", "yli", "yły", "ił", "iła", "iło", "ili", "iły", "ący", "ąca", "ące", "ącego", "ącej", "ącemu", "ącym", "ących", "ącymi",
    "ce", "cy", "cę", "cą", "ca", "cow", "com", "cami", "ąc", "ęcy", "ęce"])
FUNKCYJNE = re.compile(r"(?:i|a|w|we|z|ze|o|u|na|do|od|za|ku|bez|pod|nad|przy|dla|się|są|być|nie|lub|czy|że|iż|to|ten|ta|te|tę|ci|jak|gdy|co|"
                       r"ani|by|już|też|ich|jej|go|mu|je|on|ona|ono|oni|one|nich|niego|niej|nim|nią|nimi|niemu|art|ust|pkt|lit|zd|par|poz|nr|"
                       r"kc|kpc|kk|kp|dz|tj|np|r)")
LICZEBNIK = _rx(r"(?<!\p{L})(?:jeden|jedna|jedno|jednego|jednej|dwa|dwie|dwóch|dwu|dwoma|trzy|trzech|trzema|cztery|czterech|pięć|pięciu|"
                r"sześć|sześciu|siedem|siedmiu|osiem|ośmiu|dziewięć|dziewięciu|dziesięć|dziesięciu|\p{L}+naście|\p{L}+nastu|\p{L}+dzieści|"
                r"\p{L}+dziestu|\p{L}+dziesiąt|\p{L}+dziesięciu|sto|stu|\p{L}+set|\p{L}+stu|dwieście|(?:trzy|cztery)sta|tysiąc\p{L}*|"
                r"tysięc\p{L}*)(?!\p{L})")
MIANOWNIK = re.compile(r"(?:sąd|sekretariat|powód|powodowie|pozwan[yai]|wierzyciel|wierzyciele|dłużnik|dłużnicy|wnioskodaw(?:ca|czyni|cy)|"
                       r"uczestni(?:k|czka|cy)|skarżąc[yaei]|prokurator|organ)")
CZYNNOSCI = re.compile(r",\s*(?:a|natomiast|zaś|lecz|ale|jednak|jednakże)\s+|;|\s+(?:i|oraz)\s+(?=(?:sąd|sekretariat|powód|pozwan[yai]|"
                       r"wierzyciel|dłużnik|wnioskodaw(?:ca|czyni)|uczestnik|skarżąc[yai]|prokurator|organ|komornik|zarząd)\s)")
CZYNNOSCI_ZRODLA = re.compile(r",\s*(?:a|natomiast|zaś|lecz|ale|jednak|jednakże)\s+|;")
CZESCI = re.compile(r",?\s+(?:i|oraz)\s+")
PRZESZKODA = r"(?:wyklucza|wykluczają|wyłącza|wyłączają|uniemożliwia|uniemożliwiają|blokuje|blokują|udaremnia|stoi\s+na\s+przeszkodzie)"
OBIE = _rx(r"(?<!\p{L})(?:w\s+obu\s+(?:przypadkach|wypadkach)|w\s+każdym\s+z\s+tych\s+(?:przypadków|wypadków)|obie\s+czynności|"
           r"w\s+obydwu\s+przypadkach)(?!\p{L})")
AKTOR = _rx(r"(?:sąd|sądu|sądowi|sądem|sądzie|sekretariat\p{L}*|powód|powod\p{L}+|pozwan\p{L}+|wierzyciel\p{L}*|dłużni\p{L}+|"
            r"wnioskodaw\p{L}+|uczestni\p{L}+|skarżąc\p{L}+|prokurator\p{L}*|organ|organu|organowi|organem|organie)")
NIETRESCIOWE = _rx(r"(?:zgodnie|według|myśl|podstawie|przepis\p{L}*|artykuł\p{L}*|ustaw\p{L}*|kodeks\p{L}*|jest|są|będzie|może|mogą|także|"
                   r"również|przez|któr\p{L}*|tego|jego|tym|tej|przy|albo|jako|oraz|lecz|zostaje|zostanie|zostaną|został\p{L}*|bywa)")
ISTNIENIE = _rx(r"(?<!\p{L})(?:przysługuj\p{L}*|należ\p{L}*\s+się|powsta(?:je|ją|ło|ła|ł)|nabywa\p{L}*|ma(?:ją)?\s+prawo|uprawnion\p{L}*|"
                r"może|mogą)(?!\p{L})")
SANKCJE = [g.replace(r"\p{L}", L) for g in (
    "wymierz", "grzywn", r"(?:kar[aęyoą]|kar(?:om|ami|ach|ze))(?!\p{L})(?!\s+umown)|karn", "nakład|nałoż|nakłada", "sankcj", "pozbawi",
    "nieważn", r"odszkodow|naprawi\p{L}*\s+szkod")]
WARUNEK = _rx(r"(?<!\p{L})(?:wyłącznie|(?<!(?<!\p{L})nie\s)tylko|jedynie|jeżeli|jeśli|gdy|o\s+ile|pod\s+warunkiem|w\s+razie|w\s+przypadku|"
              r"z\s+wyjątkiem|chyba\s+że|nie\s+dotyczy)(?!\p{L})")
ZAWEZENIE = _rx(r"(?<!\p{L})(?:wyłącznie|(?<!(?<!\p{L})nie\s)tylko|jedynie|pod\s+warunkiem|z\s+wyjątkiem|chyba\s+że|nie\s+dotyczy)(?!\p{L})")
BEZWARUNKOWO_WZOR = r"(?<!\p{L})(?:niezależnie\s+od|bez\s+względu\s+na|w\s+każdym\s+(?:przypadku|wypadku))(?!\p{L})".replace(r"\p{L}", L)
BEZWARUNKOWO = re.compile(BEZWARUNKOWO_WZOR)
# 7.12.2026: sposób wyrażony „drogą <przymiotnik>-ną” to przysłówek („drogą elektroniczną” = „elektronicznie”, „drogą pisemną” =
# „pisemnie”) - ta sama treść w innej części mowy, nie synonim; wspólna postać dla tezy i źródła (też w evaluate_support).
SPOSOB = _rx(r"(?<!\p{L})drog[ąa]\s+(\p{L}+)n[ąa](?!\p{L})", re.I)


def sposob(t: str) -> str:
    return SPOSOB.sub(r"\1nie", t)


ROWNOWAZNE = [(_rx(r"(?<!\p{L})nie\s+(?:zachowa|dochowa)\p{L}*"), "uchybienie"), (_rx(r"(?<!\p{L})uchybi\p{L}*"), "uchybienie"),
              # R14: czynność spóźniona - ustawowe określenie i jego opis (art. 370 k.p.c.: apelacja „wniesiona po upływie terminu”).
              (_rx(r"(?<!\p{L})(?:wniesion\p{L}*\s+po\s+(?:upływie\s+)?(?:ustawowego\s+)?termin(?:u|ie)|spóźnion\p{L}*)"), "spóźniona"),
              (SPOSOB, r"\1nie")]
WYJATEK = _rx(r"(?<!\p{L})(?:z\s+wyjątkiem|chyba\s+że|nie\s+dotyczy)(?!\p{L})")
PRZECIWNE = [[g.replace(r"\p{L}", L) for g in grupa] for grupa in (
    [r"zł(?:a|ej|ą|y|ego|ym|e)", r"dobr(?:a|ej|ą|y|ego|ym|e)"], ["przed", "po"],
    [r"powyżej|ponad|więcej|wyższ\p{L}*", r"poniżej|mniej|niższ\p{L}*"], [r"zł|złot\p{L}*", "euro|eur"],
    ["dni|dnia|dzień", r"tydzień|tygodni\p{L}*", r"miesiąc\p{L}*|miesięc\p{L}*", "rok|roku|lat|lata"])]
SPOJNIK = re.compile(r"(?:,\s*|\s)(?:i|oraz|a|natomiast|zaś)(?=[\s,])")
SKUTKI = [g.replace(r"\p{L}", L) for g in (
    "wymierz", "grzywn", r"kar[aęyoą](?!\p{L})|kar(?:om|ami|ach)(?!\p{L})|karn", "odrzuc", "oddal", "umarz|umorz",
    "uchyl", "zasądz|zasadz", "zwrac|zwrot", "odsetk", "nieważn", "bezskuteczn", "przedawni", "unieważni", "obciąż", "nakład|nałoż|nakłada",
    "sankcj", "pozbawi", "zakaz", "rozwiąz", "wypowi")]
_BEZ_SKROTU = "(?<!art)(?<!ust)(?<!pkt)(?<!poz)(?<!nr)(?<!zd)(?<!par)(?<!lit)"
GRANICA = re.compile(r";|" + _BEZ_SKROTU + r"\.(?:\s|$)")
KONIEC_ZDANIA = re.compile(_BEZ_SKROTU + r"\.(?:\s|$)")
# Odbiór GPT R17 (sekcja 3): granica zdania zapisanego źródła dzieli czynności także wewnątrz cytatu (niezależne drugie zdanie).
CZYNNOSCI_ZDANIA = re.compile(CZYNNOSCI_ZRODLA.pattern + "|" + KONIEC_ZDANIA.pattern)
ODESLANIE_LICZBY = _rx(r"(?<!\p{L})(?:art|ust|pkt|poz|nr|par|zd|lit)\.?\s*\d+\S*")
PRZEZ = _rx(r"(?<!\p{L})przez\s+(\p{L}+)")
BIERNA = _rx(r"(?<!\p{L})(?:jest|są|był\p{L}*|został\p{L}*|zostaje|zostają|zostanie|zostaną|bywa\p{L}*)(?!\p{L})")
SLOWO = _rx(r"\p{L}+")
SLOWO2 = _rx(r"\p{L}{2,}")
SLOWO4 = _rx(r"\p{L}{4,}")
SLOWO5 = _rx(r"\p{L}{5,}")
NIE = _rx(r"(?<!\p{L})nie(?!\p{L})")
DO_KROPKI = re.compile(r"^.*\.\s+", re.S)
RAMA = re.compile(r"(?:,?\s*(?:że|iż|ponieważ|gdyż|bowiem)|:)\s*$")
NIEWIDOCZNE = str.maketrans({"­": None, "​": None, "﻿": None})
DYWIZ = _rx(r"(?<=\p{L})-\s*(?=\p{L})")


def _g(wzor: str) -> re.Pattern[str]:
    return re.compile(NL + "(?:" + wzor + ")")


def _jest(wzor: str, tekst: str) -> bool:
    return re.search(NL + "(?:" + wzor + ")" + NA, tekst) is not None


def _unikalne(lista: list[str]) -> list[str]:
    return list(dict.fromkeys(lista))


def normalizuj(tekst: str) -> str:
    """Odpowiednik Dowody::normalizujTekst: typografia, dywiz między literami, białe znaki, małe litery."""
    tekst = unicodedata.normalize("NFC", tekst or "").translate(NIEWIDOCZNE)
    for znak in ("**", "__", "*", "`"):
        tekst = tekst.replace(znak, "")
    tekst = DYWIZ.sub("", do_porownania(tekst))
    return re.sub(r"\s+", " ", tekst).strip().lower()


def _rownowazne(tekst: str) -> str:
    for wzor, postac in ROWNOWAZNE:
        tekst = wzor.sub(postac, tekst)
    return tekst


def _istotny_czlon(czlon: str) -> bool:
    return ISTOTNY.search(czlon) is not None


def czlon_bez_dowodu(zdanie: str, fragment: str) -> str | None:
    """Każdy istotny człon zdania złożonego ma ślad we fragmencie: jego liczby, rdzeń, połowę własnych słów i skutek (R7-R8)."""
    czlony = CZLONY.split(zdanie)
    if len(czlony) < 2:
        return None
    f = fragment.lower()
    liczby_f = set(re.findall(r"\d+", f))

    def rdzenie(x: str) -> list[str]:
        return [s[:5] for s in SLOWO5.findall(x.lower())]

    for i, czlon in enumerate(czlony):
        if not _istotny_czlon(czlon) or ODESLANIE.search(czlon):
            continue
        w = rdzenie(czlon)
        inne = set(rdzenie(" ".join(c for j, c in enumerate(czlony) if j != i)))
        wlasne = [x for x in _unikalne(w) if x not in inne]
        pokryte = [x for x in wlasne if x in f]
        if (set(re.findall(r"\d+", czlon)) - liczby_f or not any(x in f for x in w)
                or len(pokryte) * 2 < len(wlasne) or not skutek_w_dowodzie(czlon.lower(), f)):
            return czlon.strip(" \t\n.,;")
    return None


def skutek_w_dowodzie(czlon: str, fragment: str) -> bool:
    """Czynność i skutek prawny członu są we fragmencie, z tym samym przeczeniem (R8-AS-02)."""
    for g in SKUTKI:
        if not _g(g).search(czlon):
            continue
        przeczenie = re.compile(NL + r"nie\s+(?:" + g + ")")
        if not _g(g).search(fragment) or bool(przeczenie.search(czlon)) != bool(przeczenie.search(fragment)):
            return False
    return True


def pominiete_ograniczenie(zdanie: str, fragment: str, zrodlo: str) -> dict[str, str] | None:
    """Warunek albo wyjątek zdania źródła ograniczający skutek, którego teza nie podaje albo zmienia (R9-R13)."""
    zz = zdanie_zrodla(fragment, zrodlo)
    if zz is None:
        return None
    s, pf, f, _ = zz
    teza = normalizuj(zdanie)
    niejasne: dict[str, str] | None = None
    for czlon in CZLONY.split(teza):
        wynik = lambda o, r, p: {"czlon": czlon.strip(" \t\n.,;"), "ograniczenie": o, "roznica": r, "przyczyna": p}  # noqa: E731
        if BEZWARUNKOWO.search(czlon) and not BEZWARUNKOWO.search(s):
            return wynik(s.strip(" ,.;"), "warunek", "zmieniona_przeslanka")
        ws = WARUNEK.search(s)
        if WARUNEK.search(czlon) and ws:
            ps = CZYNNOSCI.split(s[ws.start():])[0].strip(" ,.;")
            rp = "wyjątek" if WYJATEK.search(ps) else "warunek"
            if ps and zachowane_ograniczenie(czlon, ps, rp) == "zmieniona_przeslanka":
                return wynik(ps, rp, "zmieniona_przeslanka")
        bx = re.search(NL + r"(brak" + L + r"*|nie" + L + r"{2,}(?:nie|cie|nia|cia))((?:\s+" + L + r"+)*?)\s+" + PRZESZKODA, s)
        if bx:
            fraza = (bx.group(1) + bx.group(2)).strip()
            glowa = None if bx.group(1).startswith("brak") else bx.group(1)
            jest = lambda r: re.search(NL + re.escape(r), teza) is not None  # noqa: E731
            zachowana = all(jest(w[:4]) for w in SLOWO4.findall(bx.group(2))) and (
                re.search(NL + r"(?:brak" + L + r"*|nie|bez)" + NA, teza) is not None if glowa is None
                else jest(glowa[:6]) or (NIE.search(teza) is not None and jest(glowa[3:7])))
            if not zachowana:
                return wynik(fraza, "warunek", "pominiete_ograniczenie")
        sankcja = "|".join(g for g in SANKCJE if _g(g).search(czlon))
        moje = sankcja or "|".join(g for g in SKUTKI if _g(g).search(czlon))
        x = _g(moje).search(s) if moje else None
        if moje and x is None:
            continue
        war = WARUNEK if sankcja or ISTNIENIE.search(czlon) else ZAWEZENIE
        poz, dl = (x.start(), len(x.group())) if x is not None else (pf, len(f))
        inne = _g("|".join(g for g in SKUTKI if not _g(g).search(czlon)))
        od = 0
        trafienia = list(inne.finditer(s[:poz]))
        if trafienia:
            ost = trafienia[-1].start()
            spojniki = list(SPOJNIK.finditer(s[ost:poz]))
            od = ost + spojniki[-1].start() if spojniki else poz
        a = CZYNNOSCI.search(s, poz + dl)
        do = a.start() if a else len(s)
        a = inne.search(s[:do], poz + dl)
        if a:
            b = SPOJNIK.search(s[poz:a.start()])
            do = poz + b.start() if b else a.start()
        # R10-AS-05: „tylko grzywnę” zawęża katalog kar, nie jest warunkiem (spacje tej samej długości - pozycje bez zmian).
        odcinek = re.sub(NL + r"(?:wyłącznie|tylko|jedynie)\s+(?=(?:" + "|".join(SANKCJE + SKUTKI) + "))",
                         lambda m: " " * len(m.group()), s[od:do])
        ograniczenia = []
        w = war.search(odcinek)
        if w and w.start() < poz - od:
            ograniczenia.append(odcinek[w.start():poz - od])
        if od > 0:
            a = _g("|".join(SKUTKI)).search(s)
            if a:
                glowa_zd = s[:min(a.start(), od)]
                w = war.search(glowa_zd)
                if w:
                    ograniczenia.append(glowa_zd[w.start():])
        w = war.search(odcinek, max(0, poz - od))
        if w:
            ograniczenia.append(odcinek[w.start():])
        ogon = s[do:]
        w = war.search(ogon) if do < len(s) and re.match(r"(?:,\s*|\s)(?:i|oraz)\s", ogon) else None
        if w:
            przed_war = ogon[:w.start()]
            ob = OBIE.search(przed_war)
            if ob:
                ograniczenia.append(ogon[ob.start():])
            elif przed_war.rstrip().endswith(","):
                ograniczenia.append(ogon[w.start():])
            elif niejasne is None:
                o = ogon[w.start():].strip(" ,.;")
                r = "wyjątek" if WYJATEK.search(o) else "warunek"
                przyczyna = zachowane_ograniczenie(teza, o, r) if o else None
                if przyczyna is not None:
                    niejasne = wynik(o, r, przyczyna)
        for o in ograniczenia:
            o = o.strip(" ,.;")
            r = "wyjątek" if WYJATEK.search(o) else "warunek"
            przyczyna = zachowane_ograniczenie(czlon, o, r)
            if przyczyna is not None:
                return wynik(o, r, przyczyna)
    return niejasne


def zachowane_ograniczenie(czlon: str, ograniczenie: str, roznica: str) -> str | None:
    """None - teza zachowuje ograniczenie; inaczej `pominiete_ograniczenie` albo `zmieniona_przeslanka` (R10-R11)."""
    if _odrzucone_w_tezie(czlon):  # D5
        return "pominiete_ograniczenie"
    czlon, ograniczenie = _rownowazne(czlon), _rownowazne(ograniczenie)
    w = WARUNEK.search(czlon)
    if w is None:
        return "pominiete_ograniczenie"
    zrodlo = WARUNEK.sub(" ", ograniczenie)
    teza = WARUNEK.sub(" ", czlon[w.start():])
    rdzenie = _unikalne([y[:5] for y in SLOWO5.findall(zrodlo)])
    if sum(1 for y in rdzenie if y in czlon) * 2 < len(rdzenie):
        return "pominiete_ograniczenie"
    if bool(WYJATEK.search(czlon)) != (roznica == "wyjątek") or _jest("nie", zrodlo) != _jest("nie", teza):
        return "zmieniona_przeslanka"
    if set(liczby(zrodlo)) != set(liczby(teza)):
        return "zmieniona_przeslanka"
    for grupa in PRZECIWNE:
        for i, a in enumerate(grupa):
            if _jest(a, zrodlo) and not _jest(a, teza) and any(j != i and _jest(b, teza) for j, b in enumerate(grupa)):
                return "zmieniona_przeslanka"
    r, tt = SLOWO.findall(zrodlo), SLOWO.findall(teza)
    for i, slowo in enumerate(r):
        nie = slowo.startswith("nie")
        rdzen = (slowo[3:] if nie else slowo)[:5]
        ma, przeciwne = ("nie" + rdzen, rdzen) if nie else (rdzen, "nie" + rdzen)
        if len(slowo) >= 4 and len(rdzen) >= 4 and _jest(re.escape(przeciwne) + L + "*", teza) and not _jest(re.escape(ma) + L + "*", teza):
            return "zmieniona_przeslanka"
        # Stopień: określenie przed słowem, które teza powtarza, zostaje („rażącego niedbalstwa” - nie „lekkiego”).
        przed = r[i - 1] if i > 0 else ""
        k = next((n for n, y in enumerate(tt) if len(slowo) >= 5 and y.startswith(slowo[:5])), None)
        if k is None or len(przed) < 4 or przed[:min(5, len(przed) - 1)] in teza:
            continue
        w_tezie = tt[k - 1] if k > 0 else ""
        koncowka = r"(?:ego|ej|ym|ych|ymi|ą|e|a|y|i)$"
        if re.search(r"(?:ego|ej|ym|ych|ymi)$", przed) or (re.search(koncowka, przed) and len(w_tezie) >= 4 and re.search(koncowka, w_tezie)):
            return "zmieniona_przeslanka"
    return None


def zdanie_zrodla(fragment: str, zrodlo: str) -> tuple[str, int, str, str] | None:
    """Zdanie (do kropki poza skrótem albo średnika) wokół fragmentu: (zdanie, pozycja fragmentu, fragment, zdanie poprzednie)."""
    # Kropka kończąca cytat kończy zdanie źródła (fragment modelu w Asystencie zwykle jej nie ma; cytaty w LB często tak).
    f = normalizuj(fragment.strip(" \t\n„”\"'")).rstrip(" .")
    z = normalizuj(zrodlo)
    p = z.find(f) if f else -1
    if p < 0:
        return None
    przed = GRANICA.split(z[:p])[-1]
    # Odstępstwo od Asystenta: wstęp przed cytatem zakończony „że”, „ponieważ”, dwukropkiem („Sąd oddalił apelację, ponieważ”,
    # „Nie ulega wątpliwości, że”, „Jak trafnie wskazał SN,”) to rama wypowiedzi - jej stosunek do cytatu ocenia LB osobno (_lead_stance), nie norma.
    # Odbiór GPT R17 (sekcja 3): wstęp z warunkiem („Jeżeli akta są jawne, sąd przyjmuje, że”) nie jest neutralny - zostaje.
    if (RAMA.search(przed) and not WARUNEK.search(przed)) or (przed.rstrip().endswith(",") and PRZYPISANIE.search(przed)
                                                               and not WARUNEK.search(przed)):
        przed = ""
    zdania = KONIEC_ZDANIA.split(z[:p])
    return przed + f + GRANICA.split(z[p + len(f):])[0], len(przed), f, zdania[-2] if len(zdania) >= 2 else ""


def _role(t: str) -> list[str]:
    return _unikalne([_rola_aktora(m.group(2), bool(m.group(1)))
                      for m in re.finditer(NL + r"(przez\s+)?(" + L + r"+)", t) if AKTOR.fullmatch(m.group(2))])


def _podzial_z_pozycja(wzor: re.Pattern[str], tekst: str) -> list[tuple[str, int]]:
    wynik, od = [], 0
    for m in wzor.finditer(tekst):
        wynik.append((tekst[od:m.start()], od))
        od = m.end()
    wynik.append((tekst[od:], od))
    return wynik


def dotyczy_czynnosci(zdanie: str, fragment: str, zrodlo: str, etykieta: str = "", orzeczenie: bool = False, obie_strony: bool = False) -> bool:
    """Kontrakt członu (R11-R16): każda część tezy ma własną część zdania źródła - skutek, role, słowa treści, liczby, „nie”;
    z `obie_strony` także od strony źródła (termin, chwila, koszt, przesłanka, role)."""
    zz = zdanie_zrodla(fragment, zrodlo)
    if zz is None:
        return True
    s, pf, f, poprzednie = zz
    # Ten sam wstęp „…, że” w tezie i w zdaniu źródła („Nie jest prawdą, że X” cytowane wprost) - pomijany po obu stronach.
    wstep = re.match(r"(.*?)(?<!chyba)(?<!tak),?\s+że\s+", WNIOSEK.sub("", normalizuj(zdanie)).strip())
    if wstep and s.startswith(wstep.group()):
        s, pf = s[len(wstep.group()):], max(0, pf - len(wstep.group()))
    elif len(b := bez_wstepu(s)) < len(s):
        # Odbiór GPT R17 (sekcja 3, role): wstęp atrybucyjny wewnątrz cytatu („Sąd uznał, że A zawiadamia B”) ustala mówiącego;
        # wykonawcę i odbiorcę porównujemy w samej czynności, inaczej zamiana stron uchodziła przy pełnym cytacie.
        s, pf = b, max(0, pf - (len(s) - len(b)))
    teza = _rownowazne(re.sub(r"^.*?(?<!chyba)(?<!tak),?\s+że\s+", "", WNIOSEK.sub("", normalizuj(zdanie)), count=1))
    teza = re.sub(BEZWARUNKOWO_WZOR + ".*$", "", teza)
    # Kara umowna w przypadku zależnym („o karę umowną”) to przedmiot roszczenia, nie skutek (R12).
    teza = re.sub(NL + r"kar(?:y|ę|ą|ze|om|ami|ach)\s+umown" + L + "*", " ", teza)
    m = re.search(r"\d+(?:/\d+)?", etykieta)
    wlasne = m.group() if m else None
    czlony_tezy = [c for c in CZLONY.split(teza) if c.strip(" \t\n.,;")]
    if len(czlony_tezy) >= 2:
        czlony_tezy = [c for c in czlony_tezy if not ODESLANIE.search(c) or (wlasne is not None and wlasne in c)]
    kontynuacja = " " + poprzednie if not _role(teza) and not _role(s) else ""
    r15 = None
    if obie_strony:
        r15 = {"wstep": s[:pf] if orzeczenie else "", "teza": teza, "zdanie": _rownowazne(s),
               # R16-03: teza bez samego wstępu atrybucyjnego - treść obowiązku przed „że” zostaje.
               "tezaPelna": _rownowazne(bez_wstepu(WNIOSEK.sub("", normalizuj(zdanie)))),
               # Odstępstwo od Asystenta: role źródła porównywane z całą tezą - sąd we wstępie tezy („SN w wyroku … wskazał, że”)
               # odpowiada sądowi w opisie cytatu („Sąd Najwyższy w wyroku z dnia …, II CSK 123/19, …”).
               "role": " ".join(_role(normalizuj(zdanie)))}
    czlony = [[_rownowazne(x) for x in CZESCI.split(c)] for c, od in _podzial_z_pozycja(CZYNNOSCI_ZDANIA, s)
              if od <= pf + len(f) and od + len(c) >= pf]
    wiele = len(CZYNNOSCI_ZDANIA.split(s)) >= 2
    for czlon_tezy in czlony_tezy:
        czesci_tezy = CZESCI.split(czlon_tezy)
        for j, czesc in enumerate(czesci_tezy):
            jest = False
            for ci, czesci in enumerate(czlony):
                poprzedni = czlony[ci - 1] if ci > 0 else []
                lista = poprzedni + czesci
                if any(czesc_w_dowodzie(czesc, j, " ".join(czesci_tezy[:j]), lista, k + len(poprzedni), wiele or len(czesci) >= 2,
                                        kontynuacja, r15) for k in range(len(czesci))):
                    jest = True
                    break
            if not jest:
                return False
    return True


def czesc_w_dowodzie(p: str, j: int, przed_teza: str, czesci: list[str], k: int, podmiot_z_formy: bool, kontynuacja: str,
                     r15: dict[str, str] | None = None) -> bool:
    def glowna_z(t: str) -> str:
        w = WARUNEK.search(t)
        return OBIE.sub(" ", t[:w.start()] if w else t)

    w = WARUNEK.search(p)
    war = w.start() if w else len(p)
    glowna, przeslanka = p[:war], WARUNEK.sub(" ", p[war:])
    # Ślepy R16 (KU03): część po „i” wewnątrz warunku postawionego na początku - do przecinka należy do przesłanki.
    w = PRZESLANKA.search(przed_teza) if j > 0 else None
    kp = p.find(",")
    otwarty = bool(w and "," not in przed_teza[w.start():] and not slowa_tresci(DO_KROPKI.sub("", przed_teza[:w.start()], count=1))
                   and kp >= 0)
    if otwarty:
        glowna, przeslanka = p[kp + 1:], p[:kp]
    sk = czesci[k]
    slowa_tezy = [y.replace("ó", "o") for y in slowa_tresci(glowna + " " + przed_teza + (" " + przeslanka if otwarty else ""))]
    tylko_teza = (all(x.replace("ó", "o") in slowa_tezy for x in slowa_tresci(glowna_z(sk)))
                  and not set(_role(glowna_z(sk))) - set(_role(glowna + " " + przed_teza)))
    dziedziczy = k > 0 and tylko_teza
    # Dalsza część tezy („… i zwraca opłatę”) - część źródła bez słów spoza tezy (własny wykonawca, inna osoba).
    if j > 0 and not tylko_teza:
        return False
    c = (" ".join(czesci[:k]) + " " if dziedziczy else "") + sk
    if not skutek_w_dowodzie(p, c) or set(_role(glowna)) - set(_role(c)):
        return False
    # Odstępstwo od Asystenta: „nie” liczone we własnej części źródła - przejęta część poprzednia („Strona nie musi przedstawić
    # rachunku i musi dołączyć dowód”) nie przenosi swojego przeczenia na następną czynność.
    if len(NIE.findall(glowna)) != len(NIE.findall(glowna_z(sk))):
        return False
    kontekst = SLOWO.sub(lambda m: " " if AKTOR.fullmatch(m.group()) else m.group(), c + kontynuacja)
    slowa = slowa_tresci(glowna) + ([] if WARUNEK.search(" ".join(czesci)) else slowa_tresci(przeslanka))
    wyrazy = SLOWO.findall(kontekst)
    m = re.match(r"\s*(" + L + r"+)", czesci[0] if dziedziczy else sk) if podmiot_z_formy else None
    podmiot = m.group(1) if m else ""
    przez = PRZEZ.findall(glowna)

    def pokryte(x: str) -> bool:
        return any(ten_sam_rdzen(x, v) and celownik(v) == celownik(x) and (v != podmiot or v == x or x in przez) for v in wyrazy)

    brak = [x for x in slowa if (re.search(NL + r"(?:brak|nie)", kontekst) is None if x.startswith("brak") else not pokryte(x))]
    bez_odeslan = ODESLANIE_LICZBY.sub(" ", glowna)
    liczby_dowodu = liczby(sk) or liczby(c)
    if brak or set(liczby(bez_odeslan)) - set(liczby_dowodu):
        return False
    if r15 is None:
        return True
    zr = sk[len(r15["wstep"]):] if r15["wstep"] and sk.startswith(r15["wstep"]) else sk

    # Ślepy R16 (DE01, RE03): określenie terminu ciągnie się po „i”, gdy dalsza część zaczyna się od rzeczownika odczasownikowego.
    def ciag(i: int) -> bool:
        return 0 <= i < len(czesci) and re.match(r"\s*" + L + r"+(?:ni|ci)(?:a|u|e|em|ach|ami)" + NA, czesci[i]) is not None

    zt = (czesci[k - 1] + " " if ciag(k) and k > 0 else "") + zr + (" " + czesci[k + 1] if ciag(k + 1) else "")
    if not zrodlo_w_tezie(r15["tezaPelna"], glowna_z(zt), r15["role"].split()):
        return False
    gz, pz = przeslanka_(zr)
    gt = glowna if otwarty else przeslanka_(p)[0]
    if pz is not None:
        pelna = pelna_przeslanka(r15["zdanie"], zr)
        pz = pelna if pelna is not None else pz
        pt = pelna_przeslanka(r15["teza"], p)
        if pt is None:
            pt = przeslanka_(r15["teza"])[1]
        if (not brak_jako_przeslanka(pz, r15["teza"])) if pt is None else (not przeslanka_zachowana(pz, pt)):
            return False
    else:
        wz = pelna_przeslanka(r15["zdanie"], r15["zdanie"])
        if wz is not None and zr.strip() and zr.strip() in wz:
            # R16-01: część źródła po „oraz” wewnątrz warunku to nie czynność - pasuje tylko do części tezy, która też leży w warunku.
            wt = pelna_przeslanka(r15["teza"], r15["teza"])
            pp = p.split(",")[0].strip(" .;")
            return wt is not None and pp != "" and pp in wt
    return te_same_role(gt, OBIE.sub(" ", gz))


def pelna_przeslanka(tekst: str, czesc: str) -> str | None:
    """Cała przesłanka, której znacznik stoi w `czesc` - do końca zdania albo granicy następnej czynności (R16-01)."""
    w = PRZESLANKA.search(czesc)
    if w is None:
        return None
    od = tekst.find(czesc[w.start():])
    if od < 0:
        return None
    ogon = tekst[od + len(w.group()):]
    przed = bez_wstepu(DO_KROPKI.sub("", czesc[:w.start()], count=1))
    granica = r"," if not slowa_tresci(przed) else r",\s*(?:i|oraz|a|natomiast|zaś|lecz|ale)\s|;"
    return WARUNEK.sub(" ", re.split(granica, ogon, maxsplit=1)[0])


def przeslanka_zachowana(zrodlo: str, teza: str) -> bool:
    slowa_tezy = slowa_tresci(teza)
    for v in slowa_tresci(zrodlo):
        if not re.fullmatch(r"stron" + L + "*", v) and not any(ten_sam_rdzen(v, x) or ten_sam_rdzen(x, v) for x in slowa_tezy):
            return False
    return (len(NIE.findall(zrodlo)) == len(NIE.findall(teza)) and not set(liczby(zrodlo)) - set(liczby(teza))
            and te_same_role(teza, zrodlo, False))


def brak_jako_przeslanka(przeslanka: str, teza: str) -> bool:
    """„X nie <czasownik> Y” = „brak Y” / „bez Y” w tezie (ten sam Y)."""
    z = re.search(NL + r"nie\s+" + L + r"+\s+(" + L + r"+)\s*$", przeslanka.strip(" ,.;"))
    t = re.search(NL + r"(?:brak" + L + r"*|bez)\s+(" + L + r"+)", teza)
    return bool(z and t and ten_sam_rdzen(t.group(1), z.group(1)))


def bez_wstepu(t: str) -> str:
    """Tekst bez wstępu atrybucyjnego („Sąd uznał, że”) - treść obowiązku przed „że” zostaje (R16-03)."""
    m = re.match(r"(.*?)(?<!chyba)(?<!tak),?\s+że\s+", t)
    from agent.grounding.normalize import AFFIRMATIVE_NEGATION  # import w funkcji: grounding.verifier importuje ten moduł

    # Odbiór GPT R17 (sekcja 3): neutralna zapowiedź („Nie ulega wątpliwości, że”) też jest wstępem - bez własnej treści i przeczenia.
    neutralny = m is not None and not slowa_tresci(AFFIRMATIVE_NEGATION.sub(" ", m.group(1))) and AFFIRMATIVE_NEGATION.search(m.group(1))
    if not m or not (PRZYPISANIE.search(m.group(1)) or ATRYBUCJA.search(m.group(1)) or neutralny) or WARUNEK.search(m.group(1)):
        return t
    return t[len(m.group()):]


def przeslanka_(t: str) -> tuple[str, str | None]:
    """Część główna i przesłanka (bez znacznika); przesłanka na początku kończy się przecinkiem."""
    w = PRZESLANKA.search(t)
    if w is None:
        return t, None
    przed, od = t[:w.start()], t[w.end():]
    k = od.find(",")
    if not slowa_tresci(przed) and k >= 0:
        return od[k + 1:], od[:k]
    return przed, WARUNEK.sub(" ", od)


def _tresciowe_slowa(t: str, wzor: re.Pattern[str] = SLOWO) -> list[str]:
    return [x for x in wzor.findall(t) if not FUNKCYJNE.fullmatch(x) and not NIETRESCIOWE.fullmatch(x)]


def zrodlo_w_tezie(teza: str, zrodlo: str, role_tezy: list[str] | None = None) -> bool:
    """Pokrycie od źródła do tezy (R15-R16): termin, chwila, koszt, kierunek, liczby, role i wykonawca przed „że”."""
    zrodlo = bez_wstepu(zrodlo)

    def czysc(t: str) -> str:
        t = re.sub(NL + r"(od|do|przed|po|z)\s+dni(?:a|u)" + NA, r"\1", t)
        return ODESLANIE_LICZBY.sub(" ", t)

    zrodlo, teza = czysc(zrodlo), czysc(teza)
    terminy = " ".join(m.group() for m in TERMIN.finditer(zrodlo))
    slowa_tezy = slowa_tresci(teza)

    def jest(v: str, w: list[str]) -> bool:
        return any(ten_sam_rdzen(v, x) or ten_sam_rdzen(x, v) for x in w)

    if not all(jest(v, slowa_tezy) for v in slowa_tresci(terminy)):
        return False
    skutek = re.compile(r"(?:" + "|".join(SKUTKI) + ")")

    def sasiedzi(t: str) -> list[str]:
        w = _tresciowe_slowa(t)
        wynik = []
        for i, x in enumerate(w):
            if x == "spóźniona":
                wynik += [y for y in (w[i - 1] if i > 0 else None, w[i + 1] if i + 1 < len(w) else None)
                          if y is not None and y != "spóźniona" and not skutek.match(y)]
        return wynik

    sz = sasiedzi(zrodlo)
    if sz and not any(jest(v, sasiedzi(teza)) for v in sz):
        return False

    # Ślepy R16 (AU06): wykonawca zdania głównego przed „że” ten sam w tezie.
    def podmiot(t: str) -> str | None:
        m = re.match(r"(.*?),?\s+że\s+", DO_KROPKI.sub("", t, count=1))
        if not m:
            return None
        slowa = _tresciowe_slowa(m.group(1))
        return slowa[0] if slowa else None

    pz, pt = podmiot(zrodlo), podmiot(teza)
    if pz is not None and pt is not None and not ten_sam_rdzen(pt, pz) and not ten_sam_rdzen(pz, pt):
        return False
    return not set(_role(zrodlo)) - set(_role(teza)) - set(role_tezy or []) and not set(liczby(terminy)) - set(liczby(teza))


def te_same_role(teza: str, zrodlo: str, czesc_glowna: bool = True) -> bool:
    """Role z formy wyrazu (R15-02): zamiana wykonawcy i adresata, koszt po innej stronie, inny wykonawca strony biernej."""
    def norm(t: str) -> list[str]:
        return _unikalne([x.replace("ó", "o") for x in slowa_tresci(t)])

    wt, wz = norm(teza), norm(zrodlo)
    zmiany: list[tuple[str, str]] = []
    uzyte: list[str] = []
    for x in wt:
        formy = [v for v in wz if ten_sam_rdzen(x, v) or ten_sam_rdzen(v, x)]
        if x in formy:
            uzyte.append(x)
            continue
        if formy:
            v = formy[0]
            n = 0
            while n < min(len(x), len(v)) and x[n] == v[n]:
                n += 1
            zmiany.append((x[n:], v[n:]))
            uzyte += formy
    if len(uzyte) != len(set(uzyte)):
        return False

    def bierna(t: str) -> bool:
        return PRZEZ.search(t) is not None and BIERNA.search(t) is not None

    if bierna(teza) or bierna(zrodlo):
        def wykonawca(t: str) -> str:
            m = PRZEZ.search(t) if bierna(t) else None
            if m:
                return m.group(1).replace("ó", "o")
            slowa = _tresciowe_slowa(t, SLOWO2)
            return (slowa[0] if slowa else "").replace("ó", "o")

        a, b = wykonawca(teza), wykonawca(zrodlo)
        return a == b or ten_sam_rdzen(a, b) or ten_sam_rdzen(b, a)

    def inaczej(a: list[str], b: list[str]) -> bool:
        if not a:
            return False
        f = [v for v in b if ten_sam_rdzen(a[0], v) or ten_sam_rdzen(v, a[0])]
        return bool(f) and a[0] not in f

    if czesc_glowna and (inaczej(wt, wz) or inaczej(wz, wt)):
        return False
    if any(i != j and kt == kz for i, (kt, _) in enumerate(zmiany) for j, (_, kz) in enumerate(zmiany)):
        return False
    return len(zmiany) < 2


def slowa_tresci(t: str) -> list[str]:
    return [x for x in SLOWO2.findall(t) if not AKTOR.fullmatch(x) and not NIETRESCIOWE.fullmatch(x) and not FUNKCYJNE.fullmatch(x)
            and not LICZEBNIK.search(x)]


def ten_sam_rdzen(x: str, v: str) -> bool:
    """Ta sama leksema w innej odmianie: wspólny rdzeń i końcówki fleksyjne z listy (R14-AS-02)."""
    x, v = x.replace("ó", "o"), v.replace("ó", "o")
    if x == v:
        return True
    n = min(4, len(x))
    p = v.find(x[:n])
    if p < 0 or (n < 4 and p > 0):
        return False
    v = v[p:]
    dl = 0
    while dl < min(len(x), len(v)) and x[dl] == v[dl]:
        dl += 1
    if dl < n:
        return False
    return any(x[r:] in KONCOWKI and v[r:] in KONCOWKI for r in range(dl, max(n, dl - 2) - 1, -1))


def celownik(slowo: str) -> bool:
    return len(slowo) >= 5 and re.search(r"(?:owi|emu)$", slowo) is not None


def liczby(t: str) -> list[str]:
    """Pełne wartości liczb: cyfry bez odstępów tysięcy i liczebniki słowne („dwudziestu dwóch” = 22, „czternastu” = 14)."""
    wartosci = [y.strip().replace(" ", "") for y in re.findall(r"\d[\d ]*(?:[,.]\d+)?", t)]
    suma = biezaca = 0
    w = False
    for slowo in re.split(r"[\W\d_]+", t):
        v = wartosc_liczebnika(slowo) if LICZEBNIK.search(slowo) else None
        if v is None:
            if w:
                wartosci.append(str(suma + biezaca))
            suma, biezaca, w = 0, 0, False
            continue
        w = True
        if v == 1000:
            suma, biezaca = suma + max(biezaca, 1) * 1000, 0
        else:
            biezaca += v
    if w:
        wartosci.append(str(suma + biezaca))
    return _unikalne(wartosci)


def wartosc_liczebnika(w: str) -> int | None:
    def baza(t: str) -> int | None:
        for p, c in (("dziewię", 9), ("dziesię", 10), ("jed", 1), ("dw", 2), ("trz", 3), ("czter", 4), ("pię", 5), ("sze", 6),
                     ("sied", 7), ("osi", 8), ("ośm", 8)):
            if t.startswith(p):
                return c
        return None

    def razy(b: int | None, k: int, plus: int = 0) -> int | None:
        return None if b is None else b * k + plus

    if w.startswith("tysi"):
        return 1000
    if w in ("sto", "stu"):
        return 100
    if re.search(r"na(?:ście|stu)$", w):
        return razy(baza(w), 1, 10)
    m = re.match(r"(" + L + r"+?)dzie(?:si|ści|st)", w)
    if m:
        return razy(baza(m.group(1)), 10)
    if re.search(r"(?:ście|st[au]|set)$", w):
        return razy(baza(w), 100)
    return baza(w)


def _rola_aktora(slowo: str, przez: bool) -> str:
    klucz = "sąd" if slowo.startswith("sąd") else slowo.replace("ó", "o")[:5]
    return klucz + "|" + ("wykonawca" if przez or MIANOWNIK.fullmatch(slowo) else "odbiorca")


def kontrola(teza: str, cytat: str, zrodlo: str, *, orzeczenie: bool = False, etykieta: str = "", kontekst: str = "") -> dict[str, Any] | None:
    """Niespójność tezy z cytatem i zdaniem źródła albo None. Kolejność jak KontrolaTresci::ocen po „zgodne”.
    `kontekst` - cała odpowiedź: zastrzeżenie z sąsiedniego zdania źródła oddane w innym jej zdaniu jest zachowane (R27) tylko wtedy,
    gdy odpowiedź je stosuje, a nie neguje, odrzuca albo przypisuje stronie lub innej sytuacji (R28, _stosuje)."""
    czlon = czlon_bez_dowodu(teza, cytat)
    if czlon is not None:
        return {"przyczyna": "czlon_bez_dowodu", "czlon": czlon}
    # R21 (LB21-02): teza = człon główny + ograniczenie z dalszego członu źródła - powiązanie i zakres ocenia człon główny.
    glowa = glowa_z_ograniczeniem_po_sredniku(teza, cytat, zrodlo)
    tc = glowa + "." if glowa else teza
    # R22 (K4): teza powtarza dosłownie kilka członów cytatu („A; wyjątek stanowią X”) - każdy człon tezy ma własny człon źródła,
    # więc powiązanie, ograniczenia w zdaniu i zakres ocenia się per człon; dalsze ograniczenia - na całej tezie.
    nt = normalizuj(teza).strip(" \t\n.;")
    czesci = [c for c in DALSZY_CZLON.split(nt) if c.strip(" ,.")] if not glowa and nt and nt in normalizuj(cytat) else []
    tezy = [c.strip(" ,.") + "." for c in czesci] if len(czesci) >= 2 else [tc]
    powiazanie: Callable[[bool], dict[str, Any] | None] = lambda obie: (  # noqa: E731
        None if all(dotyczy_czynnosci(x, cytat, zrodlo, etykieta, orzeczenie, obie) for x in tezy) else {"przyczyna": "brak_powiazania"})
    wynik = powiazanie(False)
    if wynik is None:
        # R26 (H4V): przy tezie z kilku członów ograniczenie, które cała teza podaje dosłownie, nie jest pominięte.
        o = next((r for x in tezy if (r := pominiete_ograniczenie(x, cytat, zrodlo)) is not None
                  and not (len(tezy) > 1 and normalizuj(r["ograniczenie"]).strip(" ,.;") in nt)), None)             or ograniczenie_po_sredniku(teza, cytat, zrodlo, kontekst)
        wynik = {"przyczyna": "pominiete_ograniczenie", **o} if o is not None else powiazanie(True)
    if wynik is None:
        # R25: teza powtarzająca kilka członów - zakres czynności liczony na całej tezie (człon „student składa wniosek…” jest w niej,
        # choć nie w części o wszystkich wnioskodawcach).
        o = next((r for x in (tezy if len(tezy) == 1 else [teza]) if (r := pominiety_zakres(x, cytat, zrodlo)) is not None), None)
        wynik = {"przyczyna": "pominiete_ograniczenie", **o} if o is not None else None
    return wynik



# Odbiór GPT R20 (WSP20-02) i R21 (LB21-01, WSP21-01): dalszy człon (po średniku) tego samego zdania źródła ogranicza skutek
# członu, który oddaje teza („Umowa jest nieważna; skutek ten następuje wyłącznie w razie braku zgody wspólników”, „…; zasada ta
# nie ma zastosowania do…”) - niezależnie od tego, czy cytat go obejmuje. Powiązanie z poprzednim członem: jawne odesłanie
# („skutek ten”, „zasada ta”, „przepis ten”…), znacznik na początku członu („; chyba że…”) albo ten sam skutek ze znacznikiem.
# Odesłanie bez rozpoznanego znacznika też ogranicza - znaczenia nie ustalamy, teza zostaje do oceny. Niezależna druga reguła przechodzi.
DALSZE_OGRANICZENIE = _rx(r"(?<!\p{L})(?:wyłącznie|(?<!(?<!\p{L})nie\s)tylko|jedynie|o\s+ile|pod\s+warunkiem|z\s+wyjątkiem|chyba\s+że|"
                          r"nie\s+dotyczy|nie\s+(?:ma|mają)\s+zastosowania|nie\s+stosuje\s+się|w\s+razie|"
                          r"w\s+przypadku|jeżeli|jeśli|gdy)(?!\p{L})")
NIE_STOSUJE = _rx(r"nie\s+(?:(?:ma|mają)\s+zastosowania|stosuje\s+się)")
_ODSYLANE = r"(?:skut|zasad|przepis|reguł|norm|nieważnoś|bezskutecznoś|sankcj|obowiąz|uprawnieni|wyłączeni|ograniczeni)\p{L}*"
_ZAIMEK = r"(?:ten|ta|to|tej|tego|tę|tym|ów|owa|owo|powyższ\p{L}*|wskazan\p{L}*|określon\p{L}*)"
ODESLANIE_DO_SKUTKU = _rx(r"(?<!\p{L})(?:" + _ODSYLANE + r"\s+" + _ZAIMEK + "|" + _ZAIMEK + r"\s+" + _ODSYLANE + r"|powyższ\p{L}*)(?!\p{L})")


# Odbiór GPT R22 (R22-WSP-01): domyślna reguła odwrócona. Każdy dalszy człon zdania (po średniku albo po „, jednak/ale/przy czym”)
# ogranicza tezę, chyba że jest wyraźnie niezależny: zaczyna się od własnego podmiotu innego niż podmiot członu tezy i jej skutek,
# nie odsyła do poprzedniego członu i nie zapowiada wyjątku. Przy wątpliwości - ograniczenie (blokada, do oceny prawnika).
DALSZY_CZLON = _rx(r";|,\s*(?:jednak|jednakże|ale|lecz|przy\s+czym)\s+")
WYJATKOWE = _rx(r"(?<!\p{L})(?:wyjąt(?:ek|ki|ku|ków)|wyłącz(?!nie(?!\p{L}))\p{L}*|odmienn\p{L}*|odstęp\p{L}*|jednak|jednakże|nie\s+dotyczy|"
                r"nie\s+(?:ma|mają)\s+zastosowania|nie\s+stosuje\s+się)(?!\p{L})")
NIEPODMIOT = {"przed", "przy", "jednak", "także", "również", "natomiast", "ponadto", "tylko", "jedynie", "wyłącznie", "wobec", "według",
              "spod", "poza", "oprócz", "zarazem", "zatem", "dlatego", "wtedy", "wówczas", "tutaj", "jeżeli", "jeśli", "chyba"}
# Słowa ramy wyjątku - bez znaczenia dla jego treści („wyjątek stanowią umowy X” = „z wyjątkiem umów X”).
RAMA_WYJATKU = _rx(r"(?<!\p{L})(?:z\s+wyjątkiem|chyba\s+że|nie\s+dotyczy|nie\s+(?:(?:ma|mają)\s+zastosowania|stosuje\s+się)(?:\s+(?:do|wobec))?|"
                   r"(?:od|spod|do|wobec|dla)?\s*(?:" + _ODSYLANE + r"\s+" + _ZAIMEK + "|" + _ZAIMEK + r"\s+" + _ODSYLANE + r"))(?!\p{L})")
SLOWA_RAMY = {"wyjątek", "wyjątki", "wyjątku", "wyjątków", "stanowią", "stanowi", "dotyczy", "dotyczą", "przewidziano", "przewiduje", "dla",
              "odmiennie", "traktuje", "traktują", "się", "jednak", "są", "jest", "wyłączone", "wyłączona", "wyłączony", "wyłączeni",
              "następuje", "następują",
              # R24: zaimek względny parafrazy („z wyjątkiem konsumenta, który ma …” = „konsument ma …”).
              "ktory", "ktora", "ktore", "ktorzy"}  # po zamianie „ó” na „o”


def _klucze_tresci(t: str) -> set[str]:
    """Treść ograniczenia bez ramy wyjątku, słowa do rdzenia (4 litery; „przed”/„przez” w całości), liczby dosłownie."""
    t = RAMA_WYJATKU.sub(" ", normalizuj(t)).replace("ó", "o")
    return {s if len(s) <= 3 or s in ("przed", "przez") or s.isdigit() else s[:4]
            for s in re.findall(L + r"+|\d+", t) if s not in SLOWA_RAMY}


# Ślepa próba CC do R22: „Wniosek podlega opłacie; zwolnieni są od niej członkowie samorządu” - zaimek osobowy odsyła do treści
# poprzedniego członu, a imiesłów z łącznikiem na początku („zwolnieni są”, „wyłączone są”) to orzeczenie, nie własny podmiot.
# Odbiór GPT R23 (R23-WSP-01): zaimek sam niczego nie rozstrzyga („jej wysokość ustala zarząd” to czynność poboczna). Dalszy człon
# z własnym podmiotem ogranicza tezę, gdy odnosi się do treści członu tezy (wspólny rdzeń albo zaimek) i odwraca albo uchyla jego
# skutek wobec części adresatów: przeczenie, „bez”, możność („może złożyć wniosek bez…”, „może usunąć nieważność”), zwolnienie.
ODWROCENIE = _rx(r"(?<!\p{L})(?:nie|bez|beze|może|mogą|można|zwoln\p{L}*|zwaln\p{L}*|woln\p{L}*|wyjęt\p{L}*|usun\p{L}*|uchyl\p{L}*|znies\p{L}*)(?!\p{L})")
ZAIMEK_TRESCI = _rx(r"(?<!\p{L})(?:jej|niej|nią|ją|jego|go|niego|jemu|niemu|nim|ich|nich|nimi|im)(?!\p{L})")
LACZNIK = {"jest", "są", "był", "była", "było", "byli", "były", "został", "została", "zostało", "zostali", "zostały", "zostaje",
           "zostają", "będzie", "będą"}


# Odbiór GPT R24 (R24-WSP-01): wykonawca dalszego członu może być podgrupą adresatów członu tezy („konsument” wobec „każdy
# wnioskodawca”) - kod tej relacji nie rozstrzyga. Człon, który dla swojego wykonawcy zmienia parametr tej samej czynności, ogranicza
# tezę (ocena prawnika): ten sam czasownik (słowo po wykonawcy) przy tym samym przedmiocie, odesłanie zaimkiem wskazującym („na tę czynność”, „tej kwoty”),
# dokument zastępczy („w jego miejsce”, „zamiast”), kwota („zero złotych”, „nieodpłatnie”) albo termin przy czasowniku bez własnej
# czynności („ma … trzydzieści dni”), gdy człon tezy też podaje termin. Klasy gramatyczne, nie lista adresatów; ta sama reguła
# co KontrolaTresci::zmienionyParametr w Asystencie.
_WSKAZANIE = _rx(r"(?<!\p{L})(?:\p{L}{4,}\s+(?:ten|ta|te|tej|tego|tych)|(?:ten|ta|te|tę|tą|tej)\s+\p{L}{4,})(?!\p{L})")
_ZASTEPSTWO = _rx(r"(?<!\p{L})(?:w\s+(?:\p{L}+\s+)?miejsce|zamiast|równoważn\p{L}*|zastępcz\p{L}*)(?!\p{L})")
# R25 (R25-LB-02): kwota ogranicza tylko obowiązek pieniężny z członu tezy („kasjer otrzymuje wynagrodzenie stu złotych” przy
# „przedkłada pełnomocnictwo” - nie).
_KWOTA = _rx(r"(?<!\p{L})(?:(?:nie|bez)?odpłatn\p{L}*|bezpłatn\p{L}*|zero|połow\p{L}*|(?:\d+|\p{L}+)\s+(?:zł|złot\p{L}*|euro|groszy|procent\p{L}*)|"
             # R26: ułamek i część świadczenia („jednej czwartej kaucji”, „jedną trzecią odprawy”, „część honorarium”).
             r"\p{L}+\s+(?:drug|trzeci|czwart|piąt|szóst|ósm|dziesiąt)\p{L}*|częś[ćc]\p{L}*|ułam\p{L}*)(?!\p{L})")
_PIENIEZNY = _rx(r"(?<!\p{L})(?:opłat\p{L}*|składk\p{L}*|kwot\p{L}*|złot\p{L}*|zł|stawk\p{L}*|cen[aęy]|należnoś\p{L}*|wpis\p{L}*|koszt\p{L}*|"
                 r"wpłac\p{L}*|uiszcz\p{L}*|płac\p{L}*|kaucj\p{L}*)(?!\p{L})")
_TERMIN = _rx(r"(?<!\p{L})(?:\d+|\p{L}+)\s+(?:dni|dnia|tygodni\p{L}*|miesi[ąę]c\p{L}*|lat|roku|godzin\p{L}*)(?!\p{L})")
_TERMIN_TEZY = _rx(r"(?<!\p{L})(?:(?:\d+|\p{L}+)\s+(?:dni|dnia|tygodni\p{L}*|miesi[ąę]c\p{L}*|lat|roku|godzin\p{L}*)|termin\p{L}*)(?!\p{L})")
# R25: sposób albo forma tej samej czynności („osobiście” - „pocztą”, „elektronicznie” - „w formie papierowej”).
_SPOSOB = _rx(r"(?<!\p{L})(?:osobiście|poczt\p{L}*|listem|elektroniczn\p{L}*|papierow\p{L}*|ustnie|pisemn\p{L}*|na\s+piśmie|telefoniczn\p{L}*|"
              r"faks\p{L}*|e-mail\p{L}*|w\s+formie|bezpośredni\p{L}*|za\s+pośrednictwem|przez\s+pełnomocnika|"
              # R26: kanał opisany rzeczownikiem („przez portal”, „przez system teleinformatyczny”, „kurierem”, „za pomocą platformy”).
              r"kurier\p{L}*|portal\p{L}*|platform\p{L}*|teleinformatyczn\p{L}*|epuap|skrzynk\p{L}*|za\s+pomocą|drogą)(?!\p{L})")
_ZAIMEK_PRZEDMIOTU = _rx(r"(?<!\p{L})(?:je|ją|go|ich|jej|jego|nią|niego|nich|nim)(?!\p{L})")
_BEZ_CZYNNOSCI = _rx(r"(?:ma|mają|posiada|posiadają|przysługuj[eą]|jest|są|wynosi|wynoszą|może|mogą|otrzymuj[eą]|dysponuj[eą])")
_ODCZASOWNIKOWY = _rx(r"(?:enie|enia|eniu|anie|ania|aniu|ęcie|ęcia)")


# R26 (R26-LB-01/02): świadczenie pieniężne nazwane w członie, którego człon tezy nie zna („kasjer otrzymuje wynagrodzenie” przy
# „wpłaca kaucję”) - odrębne zobowiązanie. Słowa ogólne nie wiążą członów jako wspólny przedmiot („w wysokości”, „w ciągu”).
_SWIADCZENIE = _rx(r"(?<!\p{L})(?:wynagrodz\p{L}*|prowizj\p{L}*|honorar\p{L}*|premi\p{L}*|diet\p{L}*|stypend\p{L}*|odpraw\p{L}*|ryczałt\p{L}*|"
                   r"zasił\p{L}*|nagrod\p{L}*|kaucj\p{L}*|opłat\p{L}*|składk\p{L}*|czynsz\p{L}*|wpisow\p{L}*|zwrot\p{L}*|ekwiwalent\p{L}*|"
                   r"dodat\p{L}*|zaliczk\p{L}*|odszkodowa\p{L}*|grzywn\p{L}*|kar[aęy])(?!\p{L})")
_OGOLNE = _rx(r"(?:wysokoś\p{L}*|kwot\p{L}*|ciągu|termin\p{L}*|okres\p{L}*|każd\p{L}*|wszys\p{L}*|pełn[aeyiąo]\p{L}{0,2}|cał\p{L}*|"
              r"częś\p{L}*|złot\p{L}*|procent\p{L}*|dni|dnia|miesi\p{L}*|roku|lat|tygodn\p{L}*)")


def zmieniony_parametr(slowa: list[str], czlon: str, glowny: str) -> bool:
    w_glownym = SLOWO4.findall(glowny)
    wspolne = lambda v: any(ten_sam_rdzen(v, x) or ten_sam_rdzen(x, v) for x in w_glownym)  # noqa: E731
    tresc = lambda x: len(x) >= 4 and _OGOLNE.fullmatch(x) is None  # noqa: E731
    v = slowa[1] if len(slowa) > 1 else ""
    # R26 (R26-LB-02): wykonawca bywa opisany kilkoma słowami („przedsiębiorca prowadzący działalność wnosi…”), więc czynność
    # i przedmiot szuka się w całym członie po pierwszym słowie, nie tylko na drugiej pozycji.
    dalsze = [x for x in slowa[1:] if tresc(x)]
    wspolne_dalsze = [x for x in dalsze if wspolne(x)]
    przedmiot = _ZAIMEK_PRZEDMIOTU.search(czlon) is not None or any(wspolne(x) for x in slowa[2:] if tresc(x))
    # Wykonawca dalszego członu jako podgrupa adresata członu tezy („pracownik zatrudniony na okres próbny” - „każdemu pracownikowi”).
    adresat = any(wspolne(x) for x in slowa[:3] if len(x) >= 4)
    # R25 (R25-LB-01): ta sama czynność - ten sam czasownik albo rzeczownik odczasownikowy o tym samym początku
    # („wnosi odwołanie” - „wniesienie odwołania”, „zgłasza szkodę” - „zgłoszenie szkody”).
    # Czynność to czasownik (druga pozycja) albo słowo zgodne z rzeczownikiem odczasownikowym członu tezy; sam wspólny przedmiot
    # („sąd rozpoznaje skargę” przy „wniesienie skargi”) to inna czynność.
    czynnosc = (len(v) >= 4 and wspolne(v)) or any(any(_ODCZASOWNIKOWY.search(y[-4:]) and y[:2] == x[:2] for y in w_glownym) for x in dalsze)
    # Ten sam czasownik przy tym samym przedmiocie; „wynajmujący zwraca kaucję” przy „zwraca lokal” - inna czynność.
    if przedmiot and len(v) >= 4 and wspolne(v):
        return True
    # R26: czynność i przedmiot za wieloczłonowym opisem wykonawcy - dwa różne wspólne słowa treści albo jedno z zaimkiem.
    if len(set(wspolne_dalsze)) >= 2 or (wspolne_dalsze and _ZAIMEK_PRZEDMIOTU.search(czlon)):
        return True
    if _WSKAZANIE.search(czlon) or _ZASTEPSTWO.search(czlon):
        return True
    # R26 (R26-LB-01): kwota ogranicza świadczenie członu tezy, gdy dotyczy tego samego świadczenia (wspólny przedmiot, ten sam
    # adresat albo świadczenie członu tezy bez własnego w dalszym członie). Własne, inne świadczenie - odrębne zobowiązanie (kasjer).
    if _KWOTA.search(czlon):
        wlasne = [m.group() for m in _SWIADCZENIE.finditer(czlon) if not wspolne(m.group())]
        pieniezny = _PIENIEZNY.search(glowny) or _SWIADCZENIE.search(glowny) or _KWOTA.search(glowny)
        if not wlasne and (przedmiot or adresat or pieniezny):
            return True
    # Termin - gdy człon tezy też go podaje, przy czasowniku bez własnej czynności albo przy tej samej czynności i przedmiocie.
    if (_TERMIN.search(czlon) and _TERMIN_TEZY.search(glowny)
            and (any(_BEZ_CZYNNOSCI.fullmatch(x) for x in slowa[1:4]) or (czynnosc and przedmiot))):
        return True
    return bool(_SPOSOB.search(czlon) and _SPOSOB.search(glowny) and przedmiot)


def _niezalezny(czlon: str, glowny: str) -> bool:
    """Człon ustanawia odrębną czynność: własny podmiot (pierwsze słowo) inny niż podmiot i skutek członu tezy, bez odesłania i wyjątku."""
    # R26 (S10 na torze orzeczenia): rama przypisania („Sąd uznał, że …”) nie jest podmiotem członu tezy - jak w Asystencie.
    glowny = re.sub(r"^.*?,?\s+że\s+", "", glowny)
    slowa = SLOWO.findall(czlon)
    if len(slowa) < 3 or ODESLANIE_DO_SKUTKU.search(czlon) or WYJATKOWE.search(czlon):
        return False
    if zmieniony_parametr(slowa, czlon, glowny):
        return False
    rdzenie_tezy = {w[:4].replace("ó", "o") for w in SLOWO.findall(glowny) if len(w) >= 4}
    if ODWROCENIE.search(czlon) and (ZAIMEK_TRESCI.search(czlon) or any(w[:4].replace("ó", "o") in rdzenie_tezy for w in slowa if len(w) >= 4)):
        return False
    if slowa[1] in LACZNIK and slowa[0].endswith(("ni", "ne", "na", "ny", "ty", "te", "ta", "ci")):
        return False
    w = DALSZE_OGRANICZENIE.search(czlon)
    if w is not None and w.start() == 0:
        return False
    pierwsze, podmiot = slowa[0], (SLOWO.findall(glowny) or [""])[0]
    # Przysłówek albo rzeczownik odczasownikowy na początku („inaczej jest…”, „postanowienie…”) - podmiot niepewny, więc nie niezależny.
    # R25: „sąd” to podmiot mimo trzech liter (jak AKTOR w Asystencie).
    if (len(pierwsze) < 4 and pierwsze != "sąd") or pierwsze in NIEPODMIOT or pierwsze.endswith(("ej", "ie")) or pierwsze[:4].replace("ó", "o") == podmiot[:4].replace("ó", "o"):
        return False
    # Skutek albo orzecznik członu tezy jako podmiot dalszego członu, także przeciwny („nieważna” - „ważność zachowują…”).
    skutkowe = [m.group(1) for m in _rx(NL + r"(?:jest|są|był\p{L}*|zosta\p{L}*)\s+(\p{L}+)").finditer(glowny)]
    skutkowe += [w for w in SLOWO.findall(glowny) if any(_g(g).match(w) for g in SKUTKI)]
    rdzen = (pierwsze[3:] if pierwsze.startswith("nie") else pierwsze)[:4]
    return not any(rdzen in w for w in skutkowe)


def _zachowane(tz: str, czlon: str, o: str) -> bool:
    if _odrzucone_w_tezie(tz):  # D5
        return False
    return czlon in tz or any(_klucze_tresci(tz[m.start():]) == _klucze_tresci(o) for m in DALSZE_OGRANICZENIE.finditer(tz))


def ograniczenie_po_sredniku(teza: str, cytat: str, zrodlo: str, kontekst: str = "") -> dict[str, str] | None:
    """Dalszy człon zdania źródła z cytatem (po średniku, „, jednak”…) ograniczający człon tezy, którego teza nie zachowuje.
    R27: także zastrzeżenie przed regułą (wcześniejszy człon) i w sąsiednim zdaniu źródła - patrz _zastrzezenie_obok."""
    f = normalizuj(cytat.strip(" \t\n„”\"'")).rstrip(" .;")
    z = normalizuj(zrodlo)
    p = z.find(f) if f else -1
    if p < 0:
        return None
    # Zdanie od początku do kropki za POCZĄTKIEM cytatu - ograniczenie może leżeć w cytacie, przecinać jego koniec albo za nim.
    zdanie = KONIEC_ZDANIA.split(z[:p])[-1] + KONIEC_ZDANIA.split(z[p:])[0]
    czlony = [c.strip(" ,.") for c in DALSZY_CZLON.split(zdanie)]
    tz = normalizuj(teza).strip(" \t\n.,;")
    slowa = set(SLOWO4.findall(tz))
    # Człon źródła, który teza oddaje: najwięcej wspólnych słów (przy remisie pierwszy).
    k = max(range(len(czlony)), key=lambda i: (len(slowa & set(SLOWO4.findall(czlony[i]))), -i))
    for czlon in czlony[k + 1:]:
        if not czlon or (czlon in tz and not _odrzucone_w_tezie(tz)) or _niezalezny(czlon, czlony[k]):
            continue
        w = DALSZE_OGRANICZENIE.search(czlon)
        o = czlon[w.start():] if w is not None else czlon
        if w is not None and NIE_STOSUJE.fullmatch(w.group()):
            # „nie ma zastosowania do X” = wyjątek X.
            o = "z wyjątkiem " + re.sub(r"^(?:do|wobec)\s+", "", czlon[w.end():].strip())
        if _zachowane(tz, czlon, o):
            continue
        r = "wyjątek" if WYJATEK.search(o) or WYJATKOWE.search(czlon) else "warunek"
        przyczyna = "zmieniona_przeslanka" if DALSZE_OGRANICZENIE.search(tz) else "pominiete_ograniczenie"
        return {"czlon": tz, "ograniczenie": o, "czlonZrodla": czlon, "roznica": r, "przyczyna": przyczyna}
    # R27 (R27-WSP-01): zastrzeżenie po obu stronach reguły - wcześniejsze człony zdania, zdanie poprzednie i zdania za zdaniem tezy.
    # R28 (R28-02, G2): za regułą wszystkie dalsze zdania podanego fragmentu źródła, nie tylko objęte cytatem i jedno następne -
    # niezależne zdanie pośrednie („Wypłata następuje w czerwcu”) nie odcina wyjątku przy krótkim cytacie. Powiązanie rozstrzyga
    # _zastrzezenie_obok (adresat albo świadczenie członu tezy ze zmienionym parametrem), więc dalsze zdania nie blokują same z siebie.
    start = p - len(KONIEC_ZDANIA.split(z[:p])[-1])
    poprzednie = [s for s in KONIEC_ZDANIA.split(z[:start]) if s.strip()][-1:]
    nastepne = [s for s in KONIEC_ZDANIA.split(z[start + len(zdanie):]) if s.strip()]
    trafienia = []
    for czlon, dalej in [(c, False) for c in czlony[:k]] + [(c, False) for c in poprzednie] + [(c, True) for c in nastepne]:
        czlon = czlon.strip(" ,.;")
        tresc = re.sub(r"^.*?,?\s+że\s+", "", czlon)  # bez ramy przypisania („Sąd uznał, że …”)
        # D5: obecność treści w tezie liczy się tylko wtedy, gdy teza jej nie odrzuca i nie przypisuje komuś innemu.
        if not tresc or _stosuje(tresc, kontekst) or (not _odrzucone_w_tezie(tz) and (tresc in tz or _klucze_tresci(tresc) <= _klucze_tresci(tz))):
            continue
        if _zastrzezenie_obok(czlon, czlony[k], dalej):
            r = "wyjątek" if WYJATEK.search(czlon) or WYJATKOWE.search(czlon) else "zastrzeżenie"
            trafienia.append({"czlon": tz, "ograniczenie": tresc, "czlonZrodla": tresc, "roznica": r, "przyczyna": "pominiete_ograniczenie"})
    # Przy kilku zastrzeżeniach najpierw to, które zmienia wniosek (kwota, zero, wyłączenie) - przypadek J z R27.
    return next((t for t in trafienia if _ZMIENIA_WNIOSEK.search(t["ograniczenie"])), trafienia[0] if trafienia else None)


# R28 (R28-02): zastrzeżenie, które zmienia treść wniosku, a nie tylko tryb (kwota, zero, część, przeczenie, wyłączenie).
_ZMIENIA_WNIOSEK = _rx(_KWOTA.pattern + r"|(?<!\p{L})(?:nie|bez|zwoln\p{L}*|wyłącz\p{L}*|nie\s+dotyczy)(?!\p{L})")


# R28 (R28-01): zastrzeżenie przytoczone w odpowiedzi jest zachowane tylko wtedy, gdy odpowiedź je stosuje - zdanie z nim go nie
# neguje, nie nazywa błędnym, nie przypisuje stronie ani innej sytuacji i nie dopisuje nic po nim (poza nawiasem z podstawą). Przed
# zastrzeżeniem dopuszczalne są tylko spójniki, odesłanie do przepisu i rama przyjęcia przez sąd bez przeczenia. W wątpliwości -
# niezachowane, teza zostaje do oceny.
_SPOJNIKI_KONTEKSTU = {"jednak", "jednakże", "ale", "lecz", "natomiast", "zaś", "a", "i", "oraz", "także", "również", "też", "ponadto",
                       "przy", "tym", "czym", "zarazem", "wyjątek", "wyjątkiem", "wyjątkowo", "z", "zastrzeżeniem", "stanowi", "jest",
                       "to", "że", "iż", "zgodnie", "w", "myśl", "dodatkowo", "jednocześnie", "przepisu", "art", "ust", "pkt", "zd", "par"}
_ZLA_OCENA = _rx(r"(?<!\p{L})(?:błędn\p{L}*|myln\p{L}*|wadliw\p{L}*|bezpodstawn\p{L}*|chybion\p{L}*|niesłuszn\p{L}*|nietrafn\p{L}*|"
                 r"niezasadn\p{L}*|nieprawidłow\p{L}*|niewłaściw\p{L}*|instancj\p{L}*|okręgow\p{L}*|rejonow\p{L}*)(?!\p{L})")
_RAMA_SADU = _rx(r"^(?:.*?(?<!\p{L})(?:s[ąa]d\p{L}*|sn|nsa|tk|trybuna\p{L}*)(?!\p{L}).*?\s)?(?:przyj\p{L}*|uzna\p{L}*|wskaza\p{L}*|"
                 r"stwierdzi\p{L}*|podkreśli\p{L}*|wyjaśni\p{L}*)(?:\s+(?:także|również|też|ponadto|jednak|jednocześnie))?,?\s+(?:że|iż)\s*$")


def _stosuje(tresc: str, kontekst: str) -> bool:
    if not tresc or not kontekst:
        return False
    # R29-01: kropki w nawiasie („z 1 marca 2021 r., I CSK 9/21”) nie dzielą zdań.
    tekst = re.sub(r"\([^)]*\)", lambda m: m.group().replace(".", "․"), normalizuj(kontekst))
    zdania = KONIEC_ZDANIA.split(tekst)
    for nr, zdanie in enumerate(zdania):
        i = zdanie.find(tresc)
        if i < 0:
            continue
        # R29-01 (katalog B06): pomijany jest tylko nawias bibliograficzny; nawias z oceną, przeczeniem albo przypisaniem stanowiska
        # („(to nieprawda)”, „(tak twierdzi pozwany)”) jest treścią zdania - zastrzeżenie nie jest wtedy zastosowane.
        przed = zdanie[:i]
        po = re.sub(r"\([^)]*\)", lambda m: " " if _bibliograficzny(m.group()) else m.group(), zdanie[i + len(tresc):])
        if po.strip(" \t\n,.;:") or NIE.search(przed):
            continue
        przed = ODESLANIE_LICZBY.sub(" ", przed)
        przed = re.sub(r"(?<!\p{L})(?:k\.?\s*p\.?\s*c|k\.?\s*c|k\.?\s*p|k\.?\s*k|k\.?\s*s\.?\s*h)\.?(?!\p{L})".replace(r"\p{L}", L), " ", przed)
        if _rama_sadu(przed):
            przed = ""
        if not all(w in _SPOJNIKI_KONTEKSTU for w in SLOWO.findall(przed)):
            continue
        # R29-04 (katalog B02): późniejsze odrzucenie w odpowiedzi („Pogląd ten jest błędny.”, „Stanowisko to odrzucam.”,
        # „Żadna z powyższych reguł nie ma tu zastosowania.”) cofa zastosowanie - w wątpliwości teza zostaje do oceny.
        return not any(_odrzuca(d) for d in zdania[nr + 1:])
    return False


# R29-01 (katalog B06): nawias zawiera wyłącznie odesłanie - jednostkę, akt, publikator, sygnaturę, datę, sąd.
_SLOWO_BIBLIOGRAFII = _rx(
    r"(?:art|ust|pkt|par|lit|zd|poz|nr|dz|u|m|p|c|k|h|s|r|z|w|i|a|t|tj|zm|późn|sygn|akt|dnia|roku|zob|por|także|też|oraz|"
    r"wyrok\p{L}*|uchwał\p{L}*|postanowieni\p{L}*|ustaw\p{L}*|kodeks\p{L}*|cywiln\p{L}*|pracy|postępowani\p{L}*|karn\p{L}*|spółek|handlow\p{L}*|"
    r"rozporządzeni\p{L}*|tekst|jedn|jednolit\p{L}*|orzecz\p{L}*|s[ąa]d\p{L}*|sa|sn|nsa|wsa|tk|najwyższ\p{L}*|apelacyjn\p{L}*|okręgow\p{L}*|rejonow\p{L}*|"
    r"administracyjn\p{L}*|wojewódzk\p{L}*|trybunał\p{L}*|konstytucyjn\p{L}*|izby|izba|pełn\p{L}*|skład\p{L}*|"
    r"stycznia|lutego|marca|kwietnia|maja|czerwca|lipca|sierpnia|września|października|listopada|grudnia)")
_SYGNATURA = _rx(r"(?<!\p{L})(?:[ivxlcdm]+\s+)?\p{L}{1,4}\s+\d+/\d+(?!\p{L})")
_SAD_W_NAWIASIE = _rx(r"(?<!\p{L})(?:s[ąa]d\p{L}*|sa|sn|nsa|wsa|tk)(?!\p{L})")


def _bibliograficzny(nawias: str) -> bool:
    t = _SYGNATURA.sub(" ", nawias.strip("()").replace("․", ".").lower())
    sad = _SAD_W_NAWIASIE.search(t) is not None
    slowa = SLOWO.findall(t)
    return all(_SLOWO_BIBLIOGRAFII.fullmatch(w) or (sad and j > 0 and slowa[j - 1] == "w") for j, w in enumerate(slowa))


# R29-04 (katalog B02): zdanie odrzuca wcześniejsze stanowisko - anafora z oceną albo odrzuceniem, albo odrzucenie w pierwszej osobie.
_ANAFORA = _rx(r"(?<!\p{L})(?:pogląd\p{L}*|stanowisk\p{L}*|tez\p{L}*|wniosek|wniosku|wnioski|ocen\p{L}*|twierdzeni\p{L}*|zastrzeżeni\p{L}*|wyjąt\p{L}*|"
               r"wariant\p{L}*|reguł\p{L}*|przesłan\p{L}*|ten|ta|to|tego|tej|tę|tym|powyższ\p{L}*)(?!\p{L})")
_ODRZUCENIE = _rx(r"(?<!\p{L})(?:odrzuc\p{L}*|nie\s+(?:podziel\p{L}*|zgadz\p{L}*|przyjm\p{L}*|stosuj\p{L}*|odnosz\p{L}*|ma\s+(?:tu\s+)?zastosowania|"
                  r"mają\s+(?:tu\s+)?zastosowania|dotycz\p{L}*|jest\s+(?:prawdą|trafn\p{L}*|słuszn\p{L}*))|nieprawd\p{L}*|żadn\p{L}*)(?!\p{L})")
_ODRZUCAM = _rx(r"(?<!\p{L})(?:odrzucam|nie\s+(?:podzielam|zgadzam|przyjmuję|stosuję|odnoszę))(?!\p{L})")


# Odbiór GPT R30-03 („Ten pogląd jest fałszywy.”, „Ten wyjątek nie obowiązuje.”): lista zwrotów odrzucenia nigdy nie będzie pełna,
# więc KAŻDE dalsze zdanie, które wraca do stanowiska przez odesłanie, stawia tezę do oceny - chyba że całe zdanie jest dozwoloną
# formą aprobaty (_AFIRMACJA). Ta sama reguła co odrzuca() w Asystencie.
_STANOWISKO = (r"(?:pogląd\p{L}*|stanowisk\p{L}*|tez[aęyi]|tezie|tezą|wyjąt\p{L}*|zastrzeżeni\p{L}*|reguł\p{L}*|zasad\p{L}*|ocen[aęyi]|oceną|"
               r"twierdzeni\p{L}*|wariant\p{L}*|przesłan\p{L}*|wniosek|wniosku|wnioski|regulacj\p{L}*|interpretacj\p{L}*|wykładni\p{L}*)")
_WSKAZUJACY = (r"(?:ten|ta|to|tego|tej|tę|tym|ci|te|tych|takie\p{L}*|taki\p{L}*|tak\p{L}{1,3}|powyższ\p{L}*|wskazan\p{L}*|przytoczon\p{L}*|"
               r"omówion\p{L}*|przedstawion\p{L}*|opisan\p{L}*|wspomnian\p{L}*|cytowan\p{L}*)")
_ODESLANIE_STANOWISKA = _rx(r"(?<!\p{L})(?:" + _WSKAZUJACY + r"\s+(?:\p{L}+\s+)?" + _STANOWISKO + "|" + _STANOWISKO + r"\s+" + _WSKAZUJACY + r")(?!\p{L})")
_AFIRMACJA = _rx(r"^(?:" + _WSKAZUJACY + r"\s+(?:\p{L}+\s+)?" + _STANOWISKO + "|" + _STANOWISKO + r"\s+" + _WSKAZUJACY + r")\s+"
                 r"(?:jest\s+(?:trafn|słuszn|prawidłow|zasadn)\p{L}*|należy\s+(?:podzielić|zaaprobować)|zasługuje\s+na\s+(?:aprobatę|akceptację|uwzględnienie)|"
                 r"podzielam|ma\s+(?:tu\s+)?zastosowanie|znajduje\s+(?:tu\s+)?zastosowanie|stosuje\s+się)$")


def _odrzuca(zdanie: str) -> bool:
    return bool((_ANAFORA.search(zdanie) and (_ZLA_OCENA.search(zdanie) or _ODRZUCENIE.search(zdanie))) or _ODRZUCAM.search(zdanie)
                or (_ODESLANIE_STANOWISKA.search(zdanie) and not _AFIRMACJA.search(zdanie.strip(" \t\n.,;:!"))))


# R29-02 (katalog B03): warunek, relacja strony albo innego podmiotu w ramie - głos nie jest głosem sądu ani autora.
_OBCY_GLOS = _rx(r"(?<!\p{L})(?:jeżeli|jeśli|gdyby|gdy|o\s+ile|czy|ewentualn\p{L}*|rzekom\p{L}*|według|zdaniem|twierdz\p{L}*|podnos\p{L}*|podni\p{L}*|"
                 r"zarzuc\p{L}*|zarzuci\p{L}*|utrzymuj\p{L}*|wywodz\p{L}*|wywiód\p{L}*|uważ\p{L}*|wnosi\p{L}*|pozwan\p{L}*|powod\p{L}*|powód|wnioskodaw\p{L}*|"
                 r"uczestni\p{L}*|skarżąc\p{L}*|skarżon\p{L}*|stron\p{L}*|pełnomocni\p{L}*|organ\p{L}*|apelując\p{L}*|obrońc\p{L}*|prokurator\p{L}*|doktryn\p{L}*|"
                 r"komentator\p{L}*|autor\p{L}*|nie)(?!\p{L})")
_ZE = _rx(r"(?<!\p{L})(?:że|iż)(?!\p{L})")


# R30-03: słowa, które mogą poprzedzać sąd w ramie, i nazwa sądu z odesłaniem do orzeczenia między sądem a czasownikiem.
_SPOJNIKI_RAMY = {"jednak", "jednakże", "ponadto", "także", "również", "przy", "tym", "zarazem", "natomiast", "ale", "lecz", "a", "i",
                  "oraz", "zaś", "dodatkowo", "jednocześnie", "dalej", "następnie", "wreszcie", "zgodnie", "z"}
_SAD_SLOWO = _rx(r"^(?:s[ąa]d\p{L}*|sn|nsa|tk|trybuna\p{L}*)$")
_CZASOWNIK_RAMY = _rx(r"^(?:przyj|uzna|wskaza|stwierdzi|podkreśli|wyjaśni)\p{L}*$")
_NAZWA_SADU = _rx(r"^(?:s[ąa]d\p{L}*|sn|nsa|tk|sa|wsa|trybunał\p{L}*|najwyższ\p{L}*|apelacyjn\p{L}*|administracyjn\p{L}*|wojewódzk\p{L}*|naczeln\p{L}*|"
                  r"konstytucyjn\p{L}*|izb\p{L}*|cywiln\p{L}*|pracy|ubezpieczeń|społecznych|karn\p{L}*|gospodarcz\p{L}*|kontroli|nadzwyczajnej|publicznych|spraw|"
                  r"wyrok\p{L}*|uchwal\p{L}*|uchwał\p{L}*|postanowieni\p{L}*|orzeczeni\p{L}*|z|dnia|r|roku|sygn|akt|sprawie|w|składzie|skład\p{L}*|siedmiu|pełn\p{L}*|"
                  r"stycznia|lutego|marca|kwietnia|maja|czerwca|lipca|sierpnia|września|października|listopada|grudnia|także|również|też|ponadto|jednak|jednocześnie)$")
_SYGNATURA_RAMY = _rx(r"(?<!\p{L})(?:[ivxlcdm]+\s+)?\p{L}{1,4}\s+\d+/\d+(?!\p{L})")
_SLOWO = _rx(r"\p{L}+")


def _rama_sadu(przed: str) -> bool:
    """R29-02: rama przyjęcia przez sąd - podmiotem całej wypowiedzi jest sąd, bez warunku, relacji strony i zagnieżdżenia
    („Pozwany twierdzi, że sąd przyjął, że …”, „Jeżeli sąd przyjął, że …” - nie jest ramą sądu).

    Odbiór GPT R30-03 („Pracodawca zapewnia: sąd przyjął, że …”, „Gazeta informuje: …”): lista dozwolona zamiast listy obcych głosów.
    Przed sądem tylko spójniki; między sądem a czasownikiem tylko nazwa sądu, miejscowość po „w” i odesłanie do orzeczenia."""
    przed = przed.strip(" ,:")
    if (_RAMA_SADU.search(przed) is None or _ZLA_OCENA.search(przed) is not None or _OBCY_GLOS.search(przed) is not None
            or len(_ZE.findall(przed)) != 1):
        return False
    slowa = _SLOWO.findall(_SYGNATURA_RAMY.sub(" ", przed))
    sad = None
    for i, w in enumerate(slowa):
        if _SAD_SLOWO.match(w):
            sad = i
            break
        if w not in _SPOJNIKI_RAMY:
            return False
    if sad is None:
        return False
    koniec = len(slowa) - 1
    while koniec > sad and not _CZASOWNIK_RAMY.match(slowa[koniec]):
        koniec -= 1
    for i in range(sad + 1, koniec):
        if not _NAZWA_SADU.match(slowa[i]) and not (slowa[i - 1] == "w" and i + 1 <= koniec):
            return False
    return True


# D5 (katalog: wyjątek rozpoznany w tekście to nie wyjątek zastosowany): teza odrzuca albo przypisuje komuś treść.
_ODRZUCONE_W_TEZIE = _rx(r"(?<!\p{L})(?:błędn\p{L}*|myln\p{L}*|wadliw\p{L}*|bezpodstawn\p{L}*|chybion\p{L}*|niesłuszn\p{L}*|nietrafn\p{L}*|niezasadn\p{L}*|"
                         r"nieprawd\p{L}*|rzekom\p{L}*|według|zdaniem|odrzucam|(?:twierdz|podnos|zarzuc|utrzymuj|wywodz)\p{L}*,?\s+(?:że|iż))(?!\p{L})")


def _odrzucone_w_tezie(teza: str) -> bool:
    t = normalizuj(teza)
    return any(not _bibliograficzny(n) for n in re.findall(r"\([^)]*\)", t)) or _ODRZUCONE_W_TEZIE.search(t) is not None


# R27: jawne odesłanie zdania do poprzedniego („Nie dotyczy to …”, „to nie ma zastosowania”) - obok ODESLANIE_DO_SKUTKU.
ODESLANIE_TO = _rx(r"(?<!\p{L})(?:(?:dotyczy|stosuje\s+się|ma\s+zastosowanie)\s+to|to\s+(?:nie\s+)?(?:dotyczy|stosuje|ma))(?!\p{L})")
_PARAMETR = (_KWOTA, _TERMIN, _SPOSOB, _ZASTEPSTWO)
KWANTYFIKATOR = _rx(r"(?:każd|wszys|cał)\p{L}*$")


def _ten_sam_adresat(x: str, a: str) -> bool:
    """Ten sam rdzeń; R28: także z „e” ruchomym w mianowniku („uczeń” - „uczniowi”, „kupiec” - „kupcowi”)."""
    if ten_sam_rdzen(x, a) or ten_sam_rdzen(a, x):
        return True
    ruchome = lambda w: re.sub(r"e([ńc])$", lambda m: "n" if m.group(1) == "ń" else "c", w)  # noqa: E731
    return any(len(r) >= 4 and r != w and v.startswith(r) for w, v in ((x, a), (a, x)) for r in [ruchome(w)])


def _zastrzezenie_obok(czlon: str, glowny: str, dalej: bool) -> bool:
    """Odbiór GPT R27 (R27-WSP-01): sąsiednie zdanie albo człon przed regułą ogranicza człon tezy, gdy jest z nim powiązany:
    jawne odesłanie ze znacznikiem wyjątku (tylko za regułą: „Nie dotyczy to …”, „Przepis ten nie …”) albo podgrupa tego samego
    adresata (wspólny rdzeń w pierwszych słowach) z odmiennym parametrem (kwota, termin, sposób, zastępstwo - jak zmieniony_parametr)
    lub z odwróceniem skutku co do wspólnej treści („… może złożyć ofertę elektronicznie”). Inne zdania - niezależne (prawnik
    nie dostaje blokady za każde zdanie akapitu)."""
    # Rama przypisania („Sąd uznał, że …”) nie jest adresatem - ani w członie tezy, ani w zastrzeżeniu przed nim.
    glowny, czlon = (re.sub(r"^.*?,?\s+że\s+", "", x) for x in (glowny, czlon))
    if dalej and (ODESLANIE_DO_SKUTKU.search(czlon) or ODESLANIE_TO.search(czlon)) and (
            WYJATKOWE.search(czlon) or DALSZE_OGRANICZENIE.search(czlon) or ODWROCENIE.search(czlon)):
        return True
    slowa = SLOWO.findall(czlon)
    w_glownym = SLOWO4.findall(glowny)
    wspolne = lambda v: any(ten_sam_rdzen(v, x) or ten_sam_rdzen(x, v) for x in w_glownym)  # noqa: E731
    # Podmiot zastrzeżenia (pierwsze słowo poza kwantyfikatorem) to adresat członu tezy: jego podmiot albo celownik („przysługuje
    # każdemu pracownikowi”). Wspólne słowo w dalszej części („Opiekun podpisuje wykaz …” obok „Sekretarz przechowuje wykaz”,
    # „Termin do wniesienia apelacji …” obok „sąd odrzuca apelację wniesioną …”) nie czyni zdania podgrupą adresatów.
    podmiot = lambda s: [x for x in s[:2] if not KWANTYFIKATOR.match(x)][:1]  # noqa: E731
    adresaci = podmiot(SLOWO.findall(glowny)) + [x for x in w_glownym if celownik(x)]
    # R28 (R28-02, G1): „Dla <grupy> premia wynosi zero złotych” - podmiotem jest świadczenie członu tezy, a grupa stoi w „dla”.
    # Wiąże wspólne świadczenie (poza adresatem, słowami ogólnymi i „przysługuje”) ze zmienionym parametrem albo odwróceniem;
    # inne świadczenie dla tej grupy („dla pracowników biurowych pracodawca organizuje szkolenie”) nie wiąże.
    if "dla" in slowa:  # R29-03 (katalog A07): grupa „dla …” w dowolnym miejscu zdania
        adresat = lambda x: any(_ten_sam_adresat(x, a) for a in adresaci)  # noqa: E731
        swiadczenie = [x for x in slowa if len(x) >= 4 and _OGOLNE.fullmatch(x) is None and ISTNIENIE.fullmatch(x) is None
                       and not adresat(x) and wspolne(x)]
        if swiadczenie and (any(w.search(czlon) for w in _PARAMETR) or ODWROCENIE.search(czlon)):
            return True
    if len(slowa) < 3 or not any(_ten_sam_adresat(x, a) for x in podmiot(slowa) for a in adresaci):
        return False
    # Wspólna treść poza adresatem („… otrzymuje połowę kaucji” przy „zwrot kaucji”) - to samo świadczenie także wtedy, gdy człon
    # nazywa przesłankę innym świadczeniem („zalegający z czynszem”).
    tresc = any(len(x) >= 4 and _OGOLNE.fullmatch(x) is None and wspolne(x) for x in slowa[1:])
    if any(w.search(czlon) for w in _PARAMETR) and (tresc or zmieniony_parametr(slowa, czlon, glowny)):
        return True
    return bool(ODWROCENIE.search(czlon)) and tresc


def glowa_z_ograniczeniem_po_sredniku(teza: str, cytat: str, zrodlo: str) -> str | None:
    """Część tezy przed ograniczeniem, gdy reszta tezy oddaje treść ograniczenia z dalszego członu zdania źródła i teza zachowuje
    wszystkie dalsze ograniczenia."""
    if ograniczenie_po_sredniku(teza, cytat, zrodlo) is not None:
        return None
    for w in DALSZE_OGRANICZENIE.finditer(teza):
        glowa = teza[:w.start()].rstrip(" ,;")
        if not glowa or ";" in glowa:
            continue
        o = ograniczenie_po_sredniku(glowa + ".", cytat, zrodlo)
        if o is not None and _klucze_tresci(o["ograniczenie"]) == _klucze_tresci(teza[w.start():]):
            return glowa
    return None


def dopowiedziane_ograniczenie(teza: str, cytat: str, zrodlo: str, *, orzeczenie: bool = False) -> str | None:
    """Część tezy przed końcowym ograniczeniem („…, chyba że przywrócono termin”), gdy ograniczenie spoza wąskiego cytatu jest
    dokładnie tym z tego samego zdania źródła, którego brak kontrola wskazałaby przy samej czynności z cytatu (wzór Asystenta:
    cytat wskazuje miejsce, ograniczenie ocenia się na zdaniu źródła). Całą tezę i tak sprawdza potem `kontrola`; inaczej None."""
    w = next((m for m in WARUNEK.finditer(teza) if teza[:m.start()].rstrip().endswith(",")), None)
    if w is not None:
        glowa = teza[:w.start()].rstrip(" ,")
        o = kontrola(glowa + ".", cytat, zrodlo, orzeczenie=orzeczenie)
        ograniczenie = normalizuj(teza[w.start():]).strip(" ,.;")
        if (o is not None and o["przyczyna"] == "pominiete_ograniczenie" and ograniczenie
                and normalizuj(str(o.get("ograniczenie") or "")).strip(" ,.;") == ograniczenie):
            return glowa
    # R21 (LB21-02): ograniczenie z dalszego członu źródła (po średniku) dopisane do tezy bez przecinka - progi bez zmian.
    return glowa_z_ograniczeniem_po_sredniku(teza, cytat, zrodlo)

# Odbiór GPT R17 (P1): określenie przyimkowe albo przesłanka czynności („po zapłacie opłaty i kaucji”, „za zgodą A i B”,
# „do Wielkanocy”, „pod rygorem utraty premii”) - człon po „i/oraz” należy do niego, chyba że zaczyna nową czynność (inny wykonawca).
OKRESLENIE = _rx(r"(?<!\p{L})(?:po|przed|do|od|za|pod|na|w|we|z|ze|bez|przy|wobec|według|najpóźniej|najwcześniej|wyłącznie|tylko|"
                 r"jedynie|jeżeli|jeśli|gdy|o\s+ile|chyba\s+że|z\s+wyjątkiem)(?!\p{L})")


# Okoliczniki bez wpływu na zakres normy („w tej sprawie”, „w okolicznościach tej sprawy”, „w świetle art. 5 k.c.”) - ich pominięcie nie zmienia czynności.
NEUTRALNE = _rx(r"(?<!\p{L})w\s+(?:tej|niniejszej|przedmiotowej|rozpoznawanej|omawianej|danej)\s+sprawie(?!\p{L})|(?<!\p{L})w\s+świetle(?!\p{L})"
                r"|(?<!\p{L})w\s+okolicznościach\s[^,;.]{0,40}?sprawy(?!\p{L})")


def _czynnosci_zrodla(s: str) -> list[str]:
    """Czynności zdania źródła: granica zdania, „, a/natomiast…”, „;”, „i <wykonawca>”; „i/oraz” poza otwartym określeniem."""
    wynik: list[str] = []
    for czynnosc in (c for zdanie in GRANICA.split(s) for c in CZYNNOSCI.split(zdanie)):
        czesci = CZESCI.split(czynnosc)
        biezaca = czesci[0]
        for czesc in czesci[1:]:
            ost = list(OKRESLENIE.finditer(biezaca))
            # Otwarte określenie: znacznik bez przecinka do końca członu - „i kaucji” dopełnia „po zapłacie opłaty”.
            if ost and "," not in biezaca[ost[-1].start():]:
                biezaca += " i " + czesc
            else:
                wynik.append(biezaca)
                biezaca = czesc
        wynik.append(biezaca)
    return [c for c in wynik if c.strip(" ,.;")]


def pominiety_zakres(teza: str, cytat: str, zrodlo: str) -> dict[str, str] | None:
    """Odbiór GPT R17 (P1): teza oddaje czynność ze zdania źródła, ale pomija część jej zakresu - drugi element łącznej przesłanki,
    termin, skutek albo inne określenie tej samej czynności. Czynność „oddana” = ponad połowa jej słów treści w tezie;
    niezależna druga czynność (inny czasownik, inne zdanie) nie musi być w tezie. Wierne powtórzenie przechodzi."""
    zz = zdanie_zrodla(cytat, zrodlo)
    if zz is None:
        return None
    t = _rownowazne(bez_wstepu(WNIOSEK.sub("", normalizuj(teza))))
    slowa_tezy = [x.replace("ó", "o") for x in slowa_tresci(t)]
    for czynnosc in _czynnosci_zrodla(NEUTRALNE.sub(" ", _rownowazne(bez_wstepu(zz[0])))):
        # Wtrącona atrybucja przed tezą („Sąd Najwyższy w wyroku …, II CSK 123/19, umowa …”) nie jest zakresem czynności.
        p = next((m.start() for m in SLOWO2.finditer(czynnosc)
                  if any(ten_sam_rdzen(m.group(), y) or ten_sam_rdzen(y, m.group()) for y in slowa_tezy)), 0)
        if "," in czynnosc[:p] and (ATRYBUCJA.search(czynnosc[:p]) or PRZYPISANIE.search(czynnosc[:p])) and not WARUNEK.search(czynnosc[:p]):
            czynnosc = czynnosc[p:]
        slowa = _unikalne([x.replace("ó", "o") for x in slowa_tresci(czynnosc)])
        pokryte = [x for x in slowa if any(ten_sam_rdzen(x, y) or ten_sam_rdzen(y, x) for y in slowa_tezy)]
        brak = [x for x in slowa if x not in pokryte]
        # 7.12.2026: czynność rozpoznajemy po jej części przed przesłanką - wspólny wyjątek zdania („…, chyba że strony umówiły się
        # inaczej”), który teza słusznie przenosi do innej czynności, nie czyni z niej oddania tej czynności. Brak liczony jak dotąd.
        w = PRZESLANKA.search(czynnosc)
        rdzen = _unikalne([x.replace("ó", "o") for x in slowa_tresci(czynnosc[:w.start()])]) if w is not None else []
        rdzen = rdzen or slowa
        # Odbiór GPT R18 (LB-01, H04): wierny podciąg czynności („uiszcza czynsz z góry” wobec „… do dziesiątego dnia”) jest jej
        # oddaniem także przy połowie słów - pominięty termin nie może przejść przez próg większości.
        # Odbiór GPT R19 (LB-TERMIN-19): bez względu na szyk i stronę - termin przed podmiotem („Do dziesiątego dnia każdego
        # miesiąca najemca uiszcza…”) też ogranicza czynność, więc teza złożona wyłącznie ze słów czynności ją oddaje, choćby
        # pokrywała mniej niż połowę.
        zawarta = len(slowa_tezy) > 1 and all(any(ten_sam_rdzen(x, y) or ten_sam_rdzen(y, x) for x in slowa) for y in slowa_tezy)
        if (zawarta or sum(x in pokryte for x in rdzen) * 2 > len(rdzen)) and (brak or set(liczby(ODESLANIE_LICZBY.sub(" ", czynnosc))) - set(liczby(t))):
            return {"czlon": czynnosc.strip(" ,.;"), "ograniczenie": " ".join(brak), "roznica": "zakres"}
    return None


def liczby_slowne(t: str) -> set[str]:
    """Wartości liczebników zapisanych słowami („czternastu” = 14) - do porównania z cyframi w `evaluate_support`."""
    return set(liczby(re.sub(r"\d[\d ]*(?:[,.]\d+)?", " ", t)))


def strona_bierna(t: str) -> bool:
    """Strona bierna z wykonawcą („jest wydawana … przez szpital”) - R13 Asystenta."""
    t = t.lower()
    return PRZEZ.search(t) is not None and BIERNA.search(t) is not None
