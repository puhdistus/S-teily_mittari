from pathlib import Path

import pytest

from mittari import annos, fmi
from mittari.historia import TUNTI, Historia, tunnin_alku

FIXTURE = Path(__file__).parent / "fixtures" / "stuk_pieni.xml"


def test_parsi_asemat_ja_mittaukset():
    asemat, mittaukset = fmi.parsi(FIXTURE.read_bytes())
    assert set(asemat) == {"103170", "103172"}
    assert asemat["103170"].nimi == "Helsinki Vuosaaren Satama"
    assert asemat["103172"].alue == "Espoo"
    assert asemat["103172"].lat == pytest.approx(60.2078)
    # NaN ohitetaan
    assert len(mittaukset) == 5
    espoo = [m.annosnopeus for m in mittaukset if m.fmisid == "103172"]
    assert espoo == [0.090, 0.095, 0.100]


def test_tunnin_alku_jakso_paattyy_aikaleimaan():
    h = 1797188400  # tasatunti
    assert tunnin_alku(h) == h - TUNTI      # arvo klo HH:00 kuvaa edellistä tuntia
    assert tunnin_alku(h + 600) == h


def _mittaukset(fid, alku_tunti, tunteja, arvo):
    return [fmi.Mittaus(fid, alku_tunti + i * 600, arvo) for i in range(1, tunteja * 6 + 1)]


def test_historia_vain_taydet_tunnit_ja_tallennus(tmp_path):
    asema = fmi.Asema("1", "Testi", "Alue", 60.0, 25.0)
    alku = 1797188400
    m = _mittaukset("1", alku, 3, 0.1)[:-2]  # viimeinen tunti vajaa
    h = Historia()
    h.lisaa({"1": asema}, m, haun_alku=alku)
    assert sorted(h.tunnit["1"]) == [alku, alku + TUNTI]
    assert h.viimeisin["1"][1] == 0.1

    polku = tmp_path / "h.json"
    h.tallenna(polku)
    h2 = Historia.lataa(polku)
    assert h2.tunnit["1"] == h.tunnit["1"]
    assert h2.asemat["1"]["nimi"] == "Testi"


def test_kertyma_ja_kattavuus():
    sarja = [0.1] * 20 + [None] * 4
    annos_, kattavuus = annos.kertyma(sarja, 24)
    assert annos_ == pytest.approx(2.4)  # puuttuvat paikataan keskiarvolla
    assert kattavuus == pytest.approx(20 / 24)
    assert annos.kertyma([None] * 5, 24) == (None, 0.0)


def test_lisaannos_piikista():
    sarja = [0.1] * 100 + [0.6] * 2  # 2 h piikki +0.5 µSv/h
    tt = annos.tausta(sarja)
    assert tt == pytest.approx(0.1)
    assert annos.lisaannos(sarja, tt, 24) == pytest.approx(1.0)


def test_tasot():
    assert annos.taso(None, 0.1) == "ei_dataa"
    assert annos.taso(0.11, 0.1) == "normaali"
    assert annos.taso(0.2, 0.1) == "koholla"
    assert annos.taso(0.09, 0.05) == "normaali"  # suhde ylittyy mutta ero < 0.05
    assert annos.taso(0.45, 0.1) == "halytys"


def test_kokonaistilanne():
    assert annos.kokonaistilanne(["normaali"] * 5)["taso"] == "normaali"
    assert annos.kokonaistilanne(["halytys", "normaali"])["taso"] == "yksittainen_halytys"
    assert annos.kokonaistilanne(["halytys"] * 3)["taso"] == "sateilytilanne"
