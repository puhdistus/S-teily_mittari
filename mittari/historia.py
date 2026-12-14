"""Tuntikeskiarvohistoria (JSON) – säilytetään 31 vuorokautta."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from .fmi import Asema, Mittaus

TUNTI = 3600
SAILYTYS_TUNTEJA = 31 * 24
VERSIO = 1


def tunnin_alku(aika: int) -> int:
    """10 min arvo hetkellä t kuvaa jaksoa (t-10 min, t] => kuuluu tuntiin, jossa t-1 on."""
    return ((aika - 1) // TUNTI) * TUNTI


class Historia:
    def __init__(self) -> None:
        self.asemat: dict[str, dict] = {}
        self.tunnit: dict[str, dict[int, float]] = defaultdict(dict)  # fmisid -> {tunnin alku: µSv/h}
        self.viimeisin: dict[str, tuple[int, float]] = {}

    # --- tallennus ---------------------------------------------------------------
    @classmethod
    def lataa(cls, polku: Path) -> "Historia":
        h = cls()
        if not polku.exists():
            return h
        d = json.loads(polku.read_text(encoding="utf-8"))
        if d.get("versio") != VERSIO:
            return h
        alku = d["alku"]
        h.asemat = d["asemat"]
        for fid, sarja in d["sarjat"].items():
            h.tunnit[fid] = {alku + i * TUNTI: v for i, v in enumerate(sarja) if v is not None}
        h.viimeisin = {fid: (t, v) for fid, (t, v) in d.get("viimeisin", {}).items()}
        return h

    def tallenna(self, polku: Path) -> None:
        alku, loppu = self.aikavali()
        d = {"versio": VERSIO, "alku": alku, "askel": TUNTI, "asemat": self.asemat,
             "sarjat": {fid: self.sarja(fid, alku, loppu) for fid in self.asemat},
             "viimeisin": self.viimeisin}
        polku.parent.mkdir(parents=True, exist_ok=True)
        polku.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # --- päivitys ----------------------------------------------------------------
    def viimeisin_tunti(self) -> int | None:
        kaikki = [t for s in self.tunnit.values() for t in s]
        return max(kaikki) if kaikki else None

    def lisaa(self, asemat: dict[str, Asema], mittaukset: list[Mittaus], haun_alku: int) -> None:
        """Lisää haetut 10 min arvot. Haun alku on tasatunti; arvot hetkellä <= alku
        kuuluvat edelliseen, vajaaksi jäävään tuntiin ja ohitetaan."""
        for a in asemat.values():
            self.asemat[a.fmisid] = {"nimi": a.nimi, "alue": a.alue, "lat": a.lat, "lon": a.lon}
        if not mittaukset:
            return
        uusin = max(m.aika for m in mittaukset)
        ryhmat: dict[tuple[str, int], list[float]] = defaultdict(list)
        for m in mittaukset:
            if m.aika <= haun_alku:
                continue
            ryhmat[(m.fmisid, tunnin_alku(m.aika))].append(m.annosnopeus)
            vanha = self.viimeisin.get(m.fmisid)
            if vanha is None or m.aika >= vanha[0]:
                self.viimeisin[m.fmisid] = (m.aika, m.annosnopeus)
        for (fid, tunti), arvot in ryhmat.items():
            if tunti + TUNTI <= uusin:  # vain täydet tunnit
                self.tunnit[fid][tunti] = round(sum(arvot) / len(arvot), 4)
        self.karsi()

    def karsi(self) -> None:
        loppu = self.viimeisin_tunti()
        if loppu is None:
            return
        raja = loppu - (SAILYTYS_TUNTEJA - 1) * TUNTI
        for fid in list(self.tunnit):
            self.tunnit[fid] = {t: v for t, v in self.tunnit[fid].items() if t >= raja}

    # --- luku --------------------------------------------------------------------
    def aikavali(self) -> tuple[int, int]:
        loppu = self.viimeisin_tunti()
        if loppu is None:
            return 0, -TUNTI
        alku = min(t for s in self.tunnit.values() for t in s)
        return alku, loppu

    def sarja(self, fid: str, alku: int, loppu: int) -> list[float | None]:
        s = self.tunnit.get(fid, {})
        return [s.get(t) for t in range(alku, loppu + TUNTI, TUNTI)]
