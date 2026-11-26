"""Escribe SITIOS.json, el manifiesto congelado de la batería de embalses, a partir de lo medido por buscar.py
(candidatos_*.json, escenas.json, sequia.json). La elección (qué id entra y su nombre) está aquí, a mano, con el
porqué en ELECCION.md. No ejecuta la cadena de detección ni lee nada de internet.

Uso: python3 research/prototipos/r32-agua-externa/bateria/sitios.py
"""

import json
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CONGELADO = "2026-10-15 12:40 CEST"
WFS_EFFIS = ("https://maps.effis.emergency.copernicus.eu/effis?service=WFS&request=GetFeature&version=1.1.0"
             "&typename=ms:modis.ba.poly&bbox={s},{o},{n},{e},EPSG:4326&outputformat=geojson")

# (id del candidato en buscar.py, id del sitio, nombre, embalse). El embalse sale del lugar (Nominatim, a la orilla
# del contacto; Overpass no respondía): «probable» cuando el nombre no lo da el lugar.
INCENDIOS = [
    ("effis-monchique-2018-14031", "odelouca-2018", "Monchique (Algarve, Portugal), ago 2018", "Odelouca (Silves); probable"),
    ("EMSR837-AOI01_DEL_M9", "sil-a-rua-2025", "Ourense (Valdeorras, Galicia), ago 2025", "San Martiño, Sil (A Rúa); probable"),
    ("EMSR837-AOI17_DEL_M0", "almendra-2025", "San Cristóbal de los Mochuelos (Salamanca), ago 2025", "Almendra, Tormes (Villaseco de los Reyes); probable"),
    ("EMSR760-AOI03_DEL_M1", "tabua-2024", "Região Centro (Tábua, Portugal), sep 2024", "Aguieira, Mondego (Póvoa de Midões); probable"),
    ("EMSR824-AOI02_DEL_M6", "touvedo-2025", "Ponte da Barca (Minho, Portugal), ago 2025", "Touvedo, Lima (Entre Ambos-os-Rios); probable"),
    ("EMSR921-AOI01_DEL_M1", "la-pena-2026", "Santa Cruz de la Serós (Huesca), ago 2026", "La Peña, Gállego (Las Peñas de Riglos)"),
]
SEQUIAS = [
    ("bornos-2023", "Bornos (Cádiz), sequía de 2023", "Bornos, Guadalete"),
    ("vinuela-2023", "La Viñuela (Málaga), sequía de 2023", "La Viñuela, Guaro/Vélez"),
    ("cijara-2023", "Cíjara (Badajoz y Ciudad Real), sequía de 2023", "Cíjara, Guadiana"),
    ("sau-2023", "Sau (Barcelona), sequía de 2023", "Sau, Ter"),
]
RESERVAS = [
    ("EMSR760-AOI02_DEL_M2", "incendio", "Baião (Douro, Portugal), sep 2024; Carrapatelo, probable",
     "pasa I1-I8 y llega a la orilla (6,7 ha a ≤ 60 m), pero el vaso solo está al descubierto un 8,2 % (I4 prefiere ≥ 10 %)"),
    ("iznajar-2023", "sequia", "Iznájar (Córdoba y Granada), 2023", "pasa S1-S6 (60,2 %); Andalucía ya tiene Bornos y La Viñuela"),
    ("la-serena-2023", "sequia", "La Serena (Badajoz), 2023", "pasa S1-S6 (54,4 %); misma cuenca que Cíjara"),
    ("bravura-2024", "sequia", "Bravura (Algarve), 2024", "pasa S1-S6 (66,1 %), pero su caja corta la de Odelouca 2018"),
]


def main():
    cands = {}
    for ruta in sorted(AQUI.glob("candidatos_*.json")):
        for c in json.loads(ruta.read_text()):
            c.setdefault("id", f"{c.get('ems')}-{c.get('producto')}")
            cands[c["id"]] = c  # el último archivo gana: candidatos_ems_EMSR921.json rehace el de la primera ejecución
    escenas = json.loads((AQUI / "escenas.json").read_text())
    sequia = {s["id"]: s for s in json.loads((AQUI / "sequia.json").read_text())}
    sitios = []
    for cid, sid, nombre, embalse in INCENDIOS:
        c, e = cands[cid], escenas[cid][-1]
        assert e["pasa"] and c["d_min"] <= 300 and not c["cortes"], cid
        if "ems" in c:
            ref = dict(fuente="EMS rapid mapping (observedEventA)", activacion=c["ems"], producto=c["producto"],
                       imagen=c["imagen"], sensor=c["sensor"], json=c["json"], zip=c["zip"])
        else:
            o, s, e_, n = c["caja"]
            ref = dict(fuente="EFFIS (ms:modis.ba.poly)", effis_id=c["effis"], inicio=c["fecha"], fin=c["final"],
                       ha=c["ha"], wfs=WFS_EFFIS.format(o=o, s=s, e=e_, n=n) + f"  (filtrar id={c['effis']})")
        sitios.append(dict(
            id=sid, tipo="incendio", nombre=nombre, embalse=embalse, caja=c["caja"], fecha=e["fecha"],
            escena=dict(coleccion="earth-search sentinel-2-c1-l2a", satelite=e["sat"], items=e["ids"],
                        nubes_pct=e["nubes"], sin_dato_pct=e["sin_dato"]),
            vaso=dict(fuente="GSW occurrence 1-100, trozo de ≥ 25 ha", ha=e["vaso_ha"], caja=c["vaso_caja"],
                      visto_pct=e["vaso_visto_pct"], al_descubierto_pct=e["vaso_seco_pct"]),
            referencia=ref,
            cercania=dict(d_min_m=c["d_min"], ha_a_60m=c["ha_60"], ha_dentro_del_vaso=c.get("ha_dentro"),
                          ha_a_300m=c["ha_300"], ha_quemado=c["ha_quemado"], contacto=c["contacto"]),
            misma_orilla=c["ha_60"] >= 2, candidato=cid))
    for sid, nombre, embalse in SEQUIAS:
        s = sequia[sid]
        e = [x for x in s["escenas"] if x.get("pasa")][-1]
        assert not s["cortes"] and not s["effis_anio"] and e["vaso_seco_pct"] >= 20, sid
        sitios.append(dict(
            id=sid, tipo="sequia", nombre=nombre, embalse=embalse, caja=list(s["caja"]), fecha=e["fecha"],
            escena=dict(coleccion="earth-search sentinel-2-c1-l2a", satelite=e["sat"], items=e["ids"],
                        nubes_pct=e["nubes"], sin_dato_pct=e["sin_dato"]),
            vaso=dict(fuente="GSW occurrence 1-100, el trozo del embalse", ha=e["vaso_ha"],
                      visto_pct=e["vaso_visto_pct"], al_descubierto_pct=e["vaso_seco_pct"]),
            referencia=dict(fuente="sin incendio: EFFIS (ms:modis.ba.poly) sin perímetros en la caja ese año",
                            effis_anio=s["effis_anio"], effis_anio_anterior=s["effis_antes"]),
            candidato=sid))
    salida = dict(
        congelado=CONGELADO,
        criterio=("CRITERIO.md de esta carpeta: escrito a las 11:40 antes de buscar, con enmiendas de las 11:46 (el vaso es "
                  "GSW, Overpass caído) y de las 12:21 (zonas oficiales, pistas de antes de 2023 con EFFIS y la fecha de la "
                  "escena de sequía), las dos antes de medir candidatos nuevos. Orden de ELECCION.md: entre los que pasan "
                  "I1-I8, primero los que cumplen la preferencia de I4 (vaso ≥ 10 % al descubierto), luego más hectáreas "
                  "quemadas a ≤ 60 m del vaso; en sequía, una por región y cuenca, y dentro de ella más lecho al "
                  "descubierto; ninguna caja corta a otra de la batería. Nada de la cadena de detección se ejecutó."),
        sitios=sitios,
        reservas=[dict(candidato=i, tipo=t, nombre=n, motivo=m) for i, t, n, m in RESERVAS])
    (AQUI / "SITIOS.json").write_text(json.dumps(salida, indent=1, ensure_ascii=False))
    # ninguna caja corta a otra de la batería
    cajas = [(s["id"], s["caja"]) for s in sitios]
    for i, (a, ca) in enumerate(cajas):
        for b, cb in cajas[i + 1:]:
            assert ca[2] <= cb[0] or cb[2] <= ca[0] or ca[3] <= cb[1] or cb[3] <= ca[1], (a, b)
    print(len(sitios), "sitios:", ", ".join(f"{s['id']} ({s['fecha']})" for s in sitios))


if __name__ == "__main__":
    main()
