"""STUKin ulkoisen säteilyn annosnopeusdatan haku Ilmatieteen laitoksen avoimesta rajapinnasta.

Data: STUKin automaattinen annosnopeusverkko (~250 asemaa), suure DR_PT10M_avg =
ympäristöannosekvivalenttinopeus H*(10), 10 minuutin keskiarvo, yksikkö µSv/h.
Aikaleima t tarkoittaa jaksoa (t - 10 min, t].
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import requests
from lxml import etree

WFS_URL = "https://opendata.fmi.fi/wfs"
STORED_QUERY = "stuk::observations::external-radiation::multipointcoverage"
PARAMETRI = "DR_PT10M_avg"
MAKS_JAKSO = timedelta(hours=24)  # yksi pyyntö kerrallaan, ~10 s / 24 h

NS = {
    "gml": "http://www.opengis.net/gml/3.2",
    "gmlcov": "http://www.opengis.net/gmlcov/1.0",
    "swe": "http://www.opengis.net/swe/2.0",
    "target": "http://xml.fmi.fi/namespace/om/atmosphericfeatures/1.1",
    "xlink": "http://www.w3.org/1999/xlink",
}


@dataclass(frozen=True)
class Asema:
    fmisid: str
    nimi: str
    alue: str
    lat: float
    lon: float


@dataclass(frozen=True)
class Mittaus:
    fmisid: str
    aika: int  # Unix-aika (s), jakson loppuhetki
    annosnopeus: float  # µSv/h


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _koordinaattiavain(lat: str | float, lon: str | float) -> tuple[float, float]:
    return (round(float(lat), 4), round(float(lon), 4))


def parsi(xml: bytes) -> tuple[dict[str, Asema], list[Mittaus]]:
    """Jäsentää multipointcoverage-vastauksen asemiksi ja mittauksiksi."""
    juuri = etree.fromstring(xml)

    # Asemien koordinaatit: <gml:Point gml:id="point-<fmisid>"><gml:pos>lat lon</gml:pos>
    pisteet: dict[str, tuple[str, str]] = {}
    for p in juuri.iterfind(".//gml:Point", NS):
        gid = p.get(f"{{{NS['gml']}}}id", "")
        pos = p.findtext("gml:pos", namespaces=NS)
        if gid.startswith("point-") and pos:
            lat, lon = pos.split()[:2]
            pisteet[gid.removeprefix("point-")] = (lat, lon)

    asemat: dict[str, Asema] = {}
    for loc in juuri.iterfind(".//target:Location", NS):
        fmisid = loc.findtext("gml:identifier", namespaces=NS)
        if not fmisid or fmisid not in pisteet:
            continue
        nimi = ""
        for n in loc.iterfind("gml:name", NS):
            if n.get("codeSpace", "").endswith("/name"):
                nimi = n.text or ""
        alue = loc.findtext("target:region", default="", namespaces=NS)
        lat, lon = pisteet[fmisid]
        asemat[fmisid] = Asema(fmisid, nimi.strip(), alue.strip(), float(lat), float(lon))

    koord_asema = {_koordinaattiavain(a.lat, a.lon): a.fmisid for a in asemat.values()}

    mittaukset: list[Mittaus] = []
    for kattavuus in juuri.iterfind(".//gmlcov:MultiPointCoverage", NS):
        kentat = [f.get("name") for f in kattavuus.iterfind(".//swe:field", NS)]
        if PARAMETRI not in kentat:
            continue
        idx = kentat.index(PARAMETRI)
        pos_teksti = kattavuus.findtext(".//gmlcov:positions", default="", namespaces=NS)
        arvo_teksti = kattavuus.findtext(".//gml:doubleOrNilReasonTupleList", default="", namespaces=NS)
        pos = pos_teksti.split()
        rivit = [r.split() for r in arvo_teksti.strip().splitlines() if r.strip()]
        if len(pos) // 3 != len(rivit):
            raise ValueError(f"Sijainteja {len(pos) // 3}, arvorivejä {len(rivit)}")
        for i, rivi in enumerate(rivit):
            lat, lon, aika = pos[3 * i : 3 * i + 3]
            arvo = float(rivi[idx])
            if arvo != arvo or arvo < 0:  # NaN tai virheellinen
                continue
            fmisid = koord_asema.get(_koordinaattiavain(lat, lon))
            if fmisid:
                mittaukset.append(Mittaus(fmisid, int(aika), arvo))
    return asemat, mittaukset


def hae(alku: datetime, loppu: datetime, istunto: requests.Session | None = None,
        aikakatkaisu: float = 120) -> tuple[dict[str, Asema], list[Mittaus]]:
    """Hakee mittaukset väliltä [alku, loppu] 10 min aika-askeleella, tarvittaessa paloissa."""
    s = istunto or requests.Session()
    asemat: dict[str, Asema] = {}
    mittaukset: list[Mittaus] = []
    t = alku
    while t < loppu:
        t2 = min(t + MAKS_JAKSO, loppu)
        r = s.get(WFS_URL, params={
            "service": "WFS", "version": "2.0.0", "request": "getFeature",
            "storedquery_id": STORED_QUERY, "timestep": "10",
            "starttime": _iso(t), "endtime": _iso(t2),
        }, timeout=aikakatkaisu)
        r.raise_for_status()
        a, m = parsi(r.content)
        asemat.update(a)
        mittaukset.extend(m)
        t = t2
    return asemat, mittaukset
