"""Hakee uusimmat mittaukset, päivittää historian ja kirjoittaa selaimen datan.

Käyttö:
    python -m mittari.paivita --historia site/data/historia.json --ulos site/data/asemat.json
"""
from __future__ import annotations

import argparse
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from . import annos, fmi
from .historia import SAILYTYS_TUNTEJA, TUNTI, Historia

log = logging.getLogger("mittari")

NYT_VANHENEE = 2 * TUNTI   # asemaa ei näytetä "nyt"-arvona, jos viimeisin mittaus on vanhempi
SPARKLINE_TUNTEJA = 72
PAALLEKKAISYYS = 2 * TUNTI  # haetaan pari tuntia taaksepäin, jos myöhästyneitä arvoja on tullut


def _iso(t: int | None) -> str | None:
    return None if t is None else datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hakuvali(h: Historia, nyt: int) -> tuple[int, int]:
    vanhin = (nyt // TUNTI) * TUNTI - SAILYTYS_TUNTEJA * TUNTI
    viim = h.viimeisin_tunti()
    alku = vanhin if viim is None else max(vanhin, viim - PAALLEKKAISYYS)
    return alku, nyt


def koosta(h: Historia, nyt: int) -> dict:
    alku, loppu = h.aikavali()
    asemat = []
    for fid, tiedot in sorted(h.asemat.items(), key=lambda kv: kv[1]["nimi"]):
        sarja = h.sarja(fid, alku, loppu)
        tt = annos.tausta(sarja)
        viim = h.viimeisin.get(fid)
        nyt_arvo = viim[1] if viim and nyt - viim[0] <= NYT_VANHENEE else None
        jaksot = {}
        for nimi, tunnit in annos.JAKSOT.items():
            kert, kattavuus = annos.kertyma(sarja, tunnit)
            lisa = annos.lisaannos(sarja, tt, tunnit)
            jaksot[nimi] = {
                "asema": None if kert is None else round(kert, 3),
                "lisa": None if lisa is None else round(lisa, 3),
                "kattavuus": round(kattavuus, 3),
            }
        asemat.append({
            "id": fid, **tiedot,
            "nyt": nyt_arvo, "nyt_aika": _iso(viim[0]) if viim else None,
            "tausta": None if tt is None else round(tt, 4),
            "taso": annos.taso(nyt_arvo, tt),
            "annos": jaksot,
            "sarja": sarja[-SPARKLINE_TUNTEJA:],
        })
    viimeisin = max((v[0] for v in h.viimeisin.values()), default=None)
    return {
        "paivitetty": _iso(nyt),
        "viimeisin_mittaus": _iso(viimeisin),
        "sarja_loppu": _iso(loppu + TUNTI) if loppu >= alku else None,
        "rajat": annos.rajat(),
        "jaksot": annos.JAKSOT,
        "tilanne": annos.kokonaistilanne([a["taso"] for a in asemat]),
        "asemat": asemat,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--historia", type=Path, default=Path("site/data/historia.json"))
    p.add_argument("--ulos", type=Path, default=Path("site/data/asemat.json"))
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    h = Historia.lataa(a.historia)
    nyt = int(time.time())
    alku, loppu = hakuvali(h, nyt)
    log.info("Haetaan %s – %s", _iso(alku), _iso(loppu))
    asemat, mittaukset = fmi.hae(datetime.fromtimestamp(alku, timezone.utc),
                                 datetime.fromtimestamp(loppu, timezone.utc))
    log.info("%d asemaa, %d mittausta", len(asemat), len(mittaukset))
    h.lisaa(asemat, mittaukset, haun_alku=alku)
    h.tallenna(a.historia)

    data = koosta(h, nyt)
    a.ulos.parent.mkdir(parents=True, exist_ok=True)
    a.ulos.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    t = data["tilanne"]
    log.info("Tilanne: %s (hälytys %d, koholla %d / %d asemaa)",
             t["taso"], t["halytys_asemia"], t["koholla_asemia"], t["asemia"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
