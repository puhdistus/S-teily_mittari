"use strict";

// Esikäsitelty data (GitHub Actions päivittää) + reaaliaikainen haku suoraan FMI:stä.
const DATA_URL = "data/asemat.json";
const FMI_LATEST = "https://opendata.fmi.fi/wfs?service=WFS&version=2.0.0&request=getFeature" +
  "&storedquery_id=stuk::observations::external-radiation::latest::simple&parameters=DR_PT10M_avg";
const REAALIAIKA_VALI_MS = 5 * 60 * 1000;

const TASOT = {
  normaali: { teksti: "Normaali", vari: "#2e7d32" },
  koholla: { teksti: "Koholla", vari: "#e6a100" },
  halytys: { teksti: "Hälytysraja ylittyy", vari: "#c62828" },
  ei_dataa: { teksti: "Ei tuoretta dataa", vari: "#9e9e9e" },
};
const TILANNE_TEKSTIT = {
  normaali: "Säteilytaso normaali koko Suomessa",
  koholla: (t) => `Koholla ${t.koholla_asemia} asemalla – usein sateen aiheuttama, ei vaarallinen`,
  yksittainen_halytys: (t) => `Hälytysraja ylittyy ${t.halytys_asemia} asemalla – voi olla laitevika tai paikallinen lähde`,
  sateilytilanne: (t) => `MAHDOLLINEN SÄTEILYTILANNE: ${t.halytys_asemia} asemaa hälytysrajan yli. Seuraa viranomaisten ohjeita.`,
};
const JAKSO_NIMET = { "24h": "24 h", "7vrk": "7 vrk", "30vrk": "30 vrk" };

let data = null;
let valittu = null;     // { asema, etaisyysKm }
const merkit = new Map(); // id -> Leaflet-merkki
let valintaRengas = null;

const kartta = L.map("kartta", { preferCanvas: true }).setView([64.5, 26], 5);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 18,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
}).addTo(kartta);

// --- apufunktiot --------------------------------------------------------------------
const fmt = (x, d = 3) => (x == null ? "–" : x.toLocaleString("fi-FI", { minimumFractionDigits: d, maximumFractionDigits: d }));
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const aikaFi = (iso) => (iso ? new Date(iso).toLocaleString("fi-FI", { dateStyle: "short", timeStyle: "short" }) : "–");

function etaisyysKm(lat1, lon1, lat2, lon2) {
  const r = Math.PI / 180, R = 6371;
  const a = Math.sin((lat2 - lat1) * r / 2) ** 2 +
    Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin((lon2 - lon1) * r / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}

function laskeTaso(nyt, tausta) {
  const r = data.rajat;
  if (nyt == null) return "ei_dataa";
  if (nyt >= r.halytysraja) return "halytys";
  if (tausta != null && nyt > tausta * r.koholla_suhde && nyt > tausta + r.koholla_ero) return "koholla";
  return "normaali";
}

function laskeTilanne() {
  const t = { halytys_asemia: 0, koholla_asemia: 0 };
  for (const a of data.asemat) {
    if (a.taso === "halytys") t.halytys_asemia++;
    if (a.taso === "koholla") t.koholla_asemia++;
  }
  t.taso = t.halytys_asemia >= data.rajat.onnettomuus_asemia ? "sateilytilanne"
    : t.halytys_asemia > 0 ? "yksittainen_halytys"
    : t.koholla_asemia > 0 ? "koholla" : "normaali";
  return t;
}

function oleskelukerroin() {
  const sisa = Number(document.getElementById("sisa").value) / 100;
  const S = Number(document.getElementById("suoja").value);
  return (1 - sisa) + sisa * S;
}

// --- piirto ---------------------------------------------------------------------------
function piirraTilanne() {
  const t = laskeTilanne();
  const el = document.getElementById("tilanne");
  const teksti = TILANNE_TEKSTIT[t.taso];
  el.textContent = typeof teksti === "function" ? teksti(t) : teksti;
  el.className = `tilanne ${t.taso}`;
}

function piirraMerkit() {
  for (const a of data.asemat) {
    const vari = TASOT[a.taso].vari;
    let m = merkit.get(a.id);
    if (!m) {
      m = L.circleMarker([a.lat, a.lon], { radius: 6, weight: 1, color: "#fff", fillOpacity: 0.9 })
        .addTo(kartta)
        .on("click", (e) => { L.DomEvent.stopPropagation(e); valitse(a, null); });
      merkit.set(a.id, m);
    }
    m.setStyle({ fillColor: vari, radius: a.taso === "halytys" ? 9 : 6 });
    m.bindTooltip(`${esc(a.nimi)}: ${fmt(a.nyt)} µSv/h`);
    if (a.taso === "halytys" || a.taso === "koholla") m.bringToFront();
  }
}

function kayra(sarja, tausta) {
  const arvot = sarja.filter((x) => x != null);
  if (arvot.length < 2) return "";
  const w = 300, h = 70, p = 4;
  const min = Math.min(...arvot, tausta ?? Infinity) * 0.95;
  const max = Math.max(...arvot, tausta ?? -Infinity) * 1.05;
  const x = (i) => p + (i / (sarja.length - 1)) * (w - 2 * p);
  const y = (v) => h - p - ((v - min) / (max - min || 1)) * (h - 2 * p);
  let d = "", kyna = false;
  sarja.forEach((v, i) => {
    if (v == null) { kyna = false; return; }
    d += `${kyna ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
    kyna = true;
  });
  const tv = tausta != null
    ? `<line class="taustaviiva" x1="${p}" x2="${w - p}" y1="${y(tausta)}" y2="${y(tausta)}"/>` : "";
  return `<svg class="kayra" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img"
    aria-label="Annosnopeus viimeiset ${sarja.length} tuntia, vaihteluväli ${fmt(Math.min(...arvot))}–${fmt(Math.max(...arvot))} µSv/h">
    ${tv}<path class="viiva" d="${d}"/></svg>`;
}

function piirraAsema() {
  if (!valittu) return;
  const a = data.asemat.find((x) => x.id === valittu.asema.id) || valittu.asema;
  const K = oleskelukerroin();
  const rivit = Object.keys(data.jaksot).map((k) => {
    const j = a.annos[k];
    const oma = j.lisa == null ? null : Math.max(0, j.lisa * K);
    const kattavuus = j.kattavuus < 0.9 ? ` <span title="Datakattavuus">(${Math.round(j.kattavuus * 100)} %)</span>` : "";
    return `<tr><td>${JAKSO_NIMET[k] || k}${kattavuus}</td><td>${fmt(j.asema, 1)}</td>
      <td>${fmt(j.lisa, 2)}</td><td>${fmt(oma, 2)}</td></tr>`;
  }).join("");
  const etaisyys = valittu.etaisyysKm != null
    ? `<p class="pieni">Lähin asema valitsemastasi kohdasta: ${fmt(valittu.etaisyysKm, 0)} km</p>` : "";

  document.getElementById("asema").innerHTML = `
    <h2>${esc(a.nimi)} <span class="pieni">${esc(a.alue)}</span></h2>
    ${etaisyys}
    <div class="iso">${fmt(a.nyt)} <span class="yksikko">µSv/h</span></div>
    <p><span class="merkki ${a.taso}">${TASOT[a.taso].teksti}</span>
      <span class="pieni">Mitattu ${aikaFi(a.nyt_aika)} · tausta ${fmt(a.tausta)} µSv/h</span></p>
    ${kayra(a.sarja, a.tausta)}
    <p class="pieni">Tuntikeskiarvot, viimeiset ${a.sarja.length} h. Katkoviiva = taustataso.</p>
    <h2>Kertynyt annos (µSv)</h2>
    <table>
      <thead><tr><th>Jakso</th><th>Asemalla</th><th>Lisäannos asemalla</th><th>Arvio sinulle</th></tr></thead>
      <tbody>${rivit}</tbody>
    </table>
    <p class="pieni">"Asemalla" = koko mitattu annos, josta suurin osa on luonnollista taustasäteilyä.
      "Lisäannos" = taustatason ylittävä osuus eli mahdollisen säteilytilanteen aiheuttama annos.
      Normaalitilanteessa se on lähellä nollaa; pienet ±-arvot ovat luonnollista vaihtelua
      (sade, lumipeite).</p>`;
}

function valitse(asema, etaisyys) {
  valittu = { asema, etaisyysKm: etaisyys };
  if (valintaRengas) valintaRengas.remove();
  valintaRengas = L.circleMarker([asema.lat, asema.lon],
    { radius: 13, weight: 3, color: "#1d2330", fill: false, interactive: false }).addTo(kartta);
  piirraAsema();
}

function piirraKaikki() {
  piirraTilanne();
  piirraMerkit();
  piirraAsema();
  document.getElementById("paivitys").textContent =
    `Historia päivitetty ${aikaFi(data.paivitetty)}. Viimeisin mittaus ${aikaFi(data.viimeisin_mittaus)}.`;
}

// --- reaaliaikainen päivitys FMI:stä ----------------------------------------------------
async function haeReaaliaikainen() {
  try {
    const r = await fetch(FMI_LATEST);
    if (!r.ok) return;
    const xml = new DOMParser().parseFromString(await r.text(), "text/xml");
    const avain = (lat, lon) => `${Number(lat).toFixed(4)},${Number(lon).toFixed(4)}`;
    const asemat = new Map(data.asemat.map((a) => [avain(a.lat, a.lon), a]));
    let uusin = null;
    for (const el of xml.getElementsByTagNameNS("*", "BsWfsElement")) {
      const nimi = el.getElementsByTagNameNS("*", "ParameterName")[0]?.textContent;
      if (nimi !== "DR_PT10M_avg") continue;
      const [lat, lon] = el.getElementsByTagNameNS("*", "pos")[0].textContent.trim().split(/\s+/);
      const aika = el.getElementsByTagNameNS("*", "Time")[0].textContent;
      const arvo = parseFloat(el.getElementsByTagNameNS("*", "ParameterValue")[0].textContent);
      const a = asemat.get(avain(lat, lon));
      if (!a || !Number.isFinite(arvo)) continue;
      if (!a.nyt_aika || new Date(aika) >= new Date(a.nyt_aika)) {
        a.nyt = arvo;
        a.nyt_aika = aika;
        a.taso = laskeTaso(arvo, a.tausta);
      }
      if (!uusin || aika > uusin) uusin = aika;
    }
    if (uusin) data.viimeisin_mittaus = uusin;
    piirraKaikki();
  } catch (e) {
    console.warn("Reaaliaikainen haku epäonnistui, näytetään esikäsitelty data.", e);
  }
}

// --- käynnistys -----------------------------------------------------------------------
kartta.on("click", (e) => {
  if (!data) return;
  let paras = null, d = Infinity;
  for (const a of data.asemat) {
    const x = etaisyysKm(e.latlng.lat, e.latlng.lng, a.lat, a.lon);
    if (x < d) { d = x; paras = a; }
  }
  if (paras) valitse(paras, d);
});

const sisa = document.getElementById("sisa");
sisa.addEventListener("input", () => {
  document.getElementById("sisa-arvo").textContent = `${sisa.value} %`;
  piirraAsema();
});
document.getElementById("suoja").addEventListener("change", piirraAsema);

(async () => {
  try {
    const r = await fetch(DATA_URL, { cache: "no-cache" });
    data = await r.json();
  } catch (e) {
    document.getElementById("tilanne").textContent = "Datan lataus epäonnistui";
    return;
  }
  piirraKaikki();
  kartta.fitBounds(L.latLngBounds(data.asemat.map((a) => [a.lat, a.lon])), { padding: [12, 12] });
  await haeReaaliaikainen();
  setInterval(haeReaaliaikainen, REAALIAIKA_VALI_MS);
})();
