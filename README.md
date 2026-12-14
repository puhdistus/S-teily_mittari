# Säteilymittari

Verkkosivu, joka näyttää Suomen ulkoisen säteilyn annosnopeuden ja **kertyneen annoksen**
kartalla STUKin avoimesta datasta. Jos annosnopeus nousee selvästi taustatason yli
(esim. säteilyonnettomuus), sivu näyttää varoituksen ja arvioi tilanteen aiheuttaman
**lisäannoksen** sekä aseman kohdalla että käyttäjälle oleskelun mukaan.

> Ei virallinen palvelu. Säteilytilanteessa toimi viranomaisten (STUK, pelastusviranomaiset,
> Yle, 112 Suomi) ohjeiden mukaan.

## Arkkitehtuuri

```
 Ilmatieteen laitoksen avoin data (STUKin ~250 asemaa, 10 min arvot)
        │
        ├── GitHub Actions ~20 min välein: Python (mittari/)
        │     hae → tuntikeskiarvot → historia.json (31 vrk)
        │     → kertymät, tausta, hälytystasot → asemat.json
        │     → julkaisu GitHub Pagesiin (site/)
        │
        └── Selain (site/app.js): lataa asemat.json + hakee uusimmat
              arvot suoraan FMI:ltä 5 min välein (reaaliaikaisuus)
```

Palvelinta tai tietokantaa ei tarvita, ja ylläpito on ilmaista. Historia säilyy
julkaistulla sivulla: jokainen ajo lataa edellisen `historia.json`-tiedoston sieltä.

| Tiedosto | Tehtävä |
|---|---|
| `mittari/fmi.py` | Datan haku ja XML:n jäsennys (`stuk::observations::external-radiation::multipointcoverage`) |
| `mittari/historia.py` | Tuntikeskiarvohistoria, 31 vrk |
| `mittari/annos.py` | Kertymä, taustataso, lisäannos ja hälytystasot (raja-arvot tiedoston alussa) |
| `mittari/paivita.py` | Komentorivityökalu, joka ajaa koko ketjun |
| `site/` | Staattinen sivu (Leaflet-kartta, ei build-vaihetta) |

## Laskentamalli

- **Suure:** ympäristöannosekvivalenttinopeus Ḣ*(10) [µSv/h], 10 minuutin keskiarvo.
- **Kertynyt annos asemalla:** H = Σ Ḣᵢ · 1 h tuntikeskiarvoista. Puuttuvat tunnit paikataan
  jakson keskiarvolla, ja kattavuus näytetään, jos se on alle 90 %.
- **Taustataso:** aseman tuntiarvojen mediaani 30 vrk ajalta (viimeinen vuorokausi pois).
- **Lisäannos asemalla:** Σ (Ḣᵢ − Ḣ_tausta) · 1 h.
- **Arvio sinulle:** lisäannos × (f_ulko + f_sisä · S), jossa S on rakennuksen suojauskerroin.
  Malli koskee vain ulkoista säteilyä. Sisäistä annosta (hengitys, ravinto) ei arvioida.
- **Tasot:** *halytys* ≥ 0,4 µSv/h. *Koholla*, kun arvo on yli 1,5 × tausta ja yli tausta + 0,05 µSv/h.
  Kokonaistilanne on *säteilytilanne*, kun vähintään 3 asemaa on hälytystasolla yhtä aikaa.

**Tunnetut rajoitukset:**
- Sade nostaa tasoa hetkellisesti (radonin hajoamistuotteet), mikä näkyy tasona "koholla".
- Lumipeite laskee taustaa vähitellen, joten 30 vrk lisäannos voi talvella poiketa nollasta
  ±1–5 µSv.
- Jos poikkeama kestää yli noin kaksi viikkoa, mediaanitausta alkaa nousta ja lisäannos aliarvioituu.
  Korjausidea: jäädytä tausta, kun hälytys alkaa.

## Ajaminen omalla koneella

```bash
pip install -r requirements.txt
python -m mittari.paivita          # 1. kerta ~5 min (31 vrk historia), sen jälkeen ~2 s
python -m http.server -d site 8000 # avaa http://localhost:8000
pytest -q                          # testit
```

## Julkaisu GitHub Pagesiin

1. Yhdistä tämä haara `main`-haaraan (ajastetut työnkulut ajetaan vain oletushaarasta).
2. Valitse GitHubissa *Settings → Pages → Source: GitHub Actions*.
3. Käynnistä *Actions → Päivitä säteilydata ja julkaise → Run workflow*. Ensimmäinen ajo kestää noin 5 minuuttia.

GitHub voi viivästyttää ajastettuja ajoja 10–30 minuuttia. Sivu hakee kuitenkin uusimmat
arvot suoraan selaimeen, joten näkymä pysyy ajantasaisena.

## Lähteet ja lisenssit

- Mittausdata: STUK / Ilmatieteen laitos, [avoin data](https://www.ilmatieteenlaitos.fi/avoin-data) (CC BY 4.0)
- Karttapohja: © OpenStreetMap-tekijät
