"""Annoslaskenta tuntikeskiarvosarjoista.

Mittausasemat ilmoittavat ympäristöannosekvivalenttinopeuden H*(10) (µSv/h).
Kertynyt annos tunneittain: H = Σ Ḣ_i · 1 h. Puuttuvat tunnit paikataan
jakson saatavilla olevien tuntien keskiarvolla, ja kattavuus ilmoitetaan.

"Lisäannos" on taustatason ylittävä osuus Σ (Ḣ_i − Ḣ_tausta) · 1 h, eli
mahdollisen säteilytilanteen aiheuttama ylimääräinen annos aseman kohdalla.
Henkilön arvioitu lisäannos saadaan selaimessa kertomalla tämä
oleskelu-/suojauskertoimella K = f_ulko + f_sisä · S (lineaarinen malli).
"""
from __future__ import annotations

from statistics import median

# --- Raja-arvot (µSv/h) -------------------------------------------------------
# STUKin asemaverkon automaattinen hälytysraja on 0,4 µSv/h. Luonnollinen tausta
# Suomessa on tyypillisesti 0,05–0,30 µSv/h. Sade voi nostaa tasoa hetkellisesti
# (radonin hajoamistuotteiden huuhtoutuminen), mikä näkyy tasona "koholla".
HALYTYSRAJA = 0.4
KOHOLLA_SUHDE = 1.5  # nyt > tausta · 1.5 ...
KOHOLLA_ERO = 0.05   # ... ja nyt > tausta + 0.05 µSv/h
ONNETTOMUUS_ASEMIA = 3  # näin monta asemaa yhtä aikaa hälytysrajan yli => säteilytilanne?

JAKSOT = {"24h": 24, "7vrk": 7 * 24, "30vrk": 30 * 24}

Sarja = list[float | None]


def _viimeiset(sarja: Sarja, n: int) -> Sarja:
    return sarja[-n:] if n > 0 else []


def kertyma(sarja: Sarja, tunnit: int) -> tuple[float | None, float]:
    """Kertynyt annos (µSv) viimeisten `tunnit` tunnin ajalta ja kattavuus 0–1."""
    ikkuna = _viimeiset(sarja, tunnit)
    arvot = [x for x in ikkuna if x is not None]
    if not arvot:
        return None, 0.0
    return sum(arvot) / len(arvot) * tunnit, len(arvot) / tunnit


def tausta(sarja: Sarja, sulje_viimeiset: int = 24) -> float | None:
    """Taustataso: tuntiarvojen mediaani, viimeinen vuorokausi pois jos dataa riittää.

    Mediaani ei juuri reagoi lyhyisiin piikkeihin. Jos poikkeama kestää yli puolet
    historiasta (≈ 2 viikkoa), tausta alkaa nousta – rajoitus on dokumentoitu.
    """
    arvot = [x for x in sarja if x is not None]
    vanhat = [x for x in sarja[:-sulje_viimeiset] if x is not None] if sulje_viimeiset else arvot
    lahde = vanhat if len(vanhat) >= 48 else arvot
    return median(lahde) if lahde else None


def lisaannos(sarja: Sarja, taustataso: float | None, tunnit: int) -> float | None:
    """Taustan ylittävä annos (µSv) jaksolta; voi olla lievästi negatiivinen kohinan takia."""
    if taustataso is None:
        return None
    ikkuna = _viimeiset(sarja, tunnit)
    arvot = [x for x in ikkuna if x is not None]
    if not arvot:
        return None
    return sum(x - taustataso for x in arvot) / len(arvot) * tunnit


def taso(nyt: float | None, taustataso: float | None) -> str:
    if nyt is None:
        return "ei_dataa"
    if nyt >= HALYTYSRAJA:
        return "halytys"
    if taustataso is not None and nyt > taustataso * KOHOLLA_SUHDE and nyt > taustataso + KOHOLLA_ERO:
        return "koholla"
    return "normaali"


def kokonaistilanne(tasot: list[str]) -> dict:
    h = tasot.count("halytys")
    k = tasot.count("koholla")
    if h >= ONNETTOMUUS_ASEMIA:
        kokonais = "sateilytilanne"
    elif h > 0:
        kokonais = "yksittainen_halytys"
    elif k > 0:
        kokonais = "koholla"
    else:
        kokonais = "normaali"
    return {"taso": kokonais, "halytys_asemia": h, "koholla_asemia": k, "asemia": len(tasot)}


def rajat() -> dict:
    return {
        "halytysraja": HALYTYSRAJA,
        "koholla_suhde": KOHOLLA_SUHDE,
        "koholla_ero": KOHOLLA_ERO,
        "onnettomuus_asemia": ONNETTOMUUS_ASEMIA,
    }
