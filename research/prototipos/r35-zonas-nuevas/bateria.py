"""Define la batería de R35 por regla y la congela en `bateria.json` (este directorio), antes de medir.

Regla (fijada el 15 oct, antes de medir ningún registro):
- **Incendios**: los de EFFIS ≥ 500 ha de 2026 con activación de Copernicus EMS en España, salvo las de los
  pares oficiales (EMSR900 Ávila-Madrid, EMSR898 La Mierla, EMSR913 Niebla), más los tres mayores de
  Portugal. Son los incendios que Indra tiene más a mano: los tres pares oficiales son de EMS.
- **Encuadre**: el de Copernicus Browser, en Web Mercator (EPSG:3857), de 2500 × 1546 px como Niebla y La
  Mierla, con el píxel de 16,2 m o de 32,4 m de Mercator (el de los pares oficiales: 16,13–16,24 y 32,26),
  que en el terreno son ~12 y ~24 m/px. El centro, el del incendio movido al azar (semilla 35) hasta ±6 km
  en x y ±4 km en y. Las dos escalas, con el mismo centro y la misma fecha.
- **Fecha**: la primera pasada desde el día del incendio, hasta 20 días después, que cubre ≥ 98 % del
  encuadre de 24 m con ≤ 60 % de nubes (la de EFFIS es la de detección: el incendio ya arde).
- **Variante con nubes**: para los cinco primeros incendios por fecha que la tengan, la primera pasada de los
  30 días siguientes al incendio con 20–70 % de nubes y ≥ 98 % de cobertura, solo a 24 m.
- **Zonas sin incendio**: de una lista fija de paisajes, las cuatro primeras cuyo encuadre de 24 m no toca la
  caja de ninguna zona de la biblioteca del camino A, en la primera pasada con ≤ 20 % de nubes desde su
  fecha. Las dos escalas.

Uso: cd backend && uv run --with pystac-client python ../research/prototipos/r35-zonas-nuevas/bateria.py
"""

import json
import math
import random

from shapely.geometry import box

from comun import KM_POR_GRADO, PROTOTIPO, buscar, mas_dias, pasadas, zonas

EMS_OFICIALES = {"EMSR900", "EMSR898", "EMSR913"}
LADO = (2500, 1546)
PIXEL_MERCATOR = {"12m": 16.2, "24m": 32.4}
DESPLAZAMIENTO_KM = (6.0, 4.0)
SIN_INCENDIO = [  # (nombre, lon, lat, fecha desde la que se busca)
    ("Tierra de Campos (Valladolid)", -4.95, 41.95, "2026-07-25"),
    ("La Mancha (Albacete)", -2.10, 39.10, "2026-08-10"),
    ("Campiña de Jaén", -3.75, 37.85, "2026-08-25"),
    ("Interior de Lugo", -7.90, 42.90, "2026-09-05"),
    ("Ribatejo (Santarém)", -8.60, 39.30, "2026-07-25"),
    ("Campo de Cartagena (Murcia)", -1.10, 37.75, "2026-08-10"),
    ("Ribera de Navarra", -1.65, 42.10, "2026-08-25"),
    ("Vegas del Guadiana (Badajoz)", -6.60, 38.90, "2026-09-05"),
]


def encuadre(lon: float, lat: float, pixel_mercator: float) -> dict:
    """La caja (O, S, E, N) en grados de un encuadre de Copernicus Browser centrado en (lon, lat)."""
    from pyproj import Transformer

    a_mercator = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    x, y = a_mercator.transform(lon, lat)
    ancho, alto = LADO[0] * pixel_mercator, LADO[1] * pixel_mercator
    o, s = a_mercator.transform(x - ancho / 2, y - alto / 2, direction="INVERSE")
    e, n = a_mercator.transform(x + ancho / 2, y + alto / 2, direction="INVERSE")
    return {"centro_mercator": [round(x, 2), round(y, 2)], "caja": [round(v, 5) for v in (o, s, e, n)]}


def primera(pasos: list[dict], cobertura: float, nubes: tuple[float, float]) -> dict | None:
    for p in pasos:
        if p["cobertura"] >= cobertura and nubes[0] <= p["nubes"] <= nubes[1]:
            return p
    return None


def main() -> None:
    azar = random.Random(35)
    todas = zonas()
    incendios = []
    for z in todas:
        for f in z["incendios"]:
            if f["ems"] and f["ems"] not in EMS_OFICIALES:
                incendios.append((f, z["zona"]))
    portugal = sorted(
        ((f, z["zona"]) for z in todas for f in z["incendios"] if f["lugar"].endswith(", PT)")),
        key=lambda par: -(par[0]["area_ha"] or 0),
    )[:3]
    incendios = sorted(incendios + portugal, key=lambda par: par[0]["fecha"])
    consultas, nubladas = [], 0
    for f, zona in incendios:
        lon, lat = f["centro"]
        dx = azar.uniform(-1, 1) * DESPLAZAMIENTO_KM[0] / (KM_POR_GRADO * math.cos(math.radians(lat)))
        dy = azar.uniform(-1, 1) * DESPLAZAMIENTO_KM[1] / KM_POR_GRADO
        centro = [round(lon + dx, 5), round(lat + dy, 5)]
        grande = encuadre(*centro, PIXEL_MERCATOR["24m"])["caja"]
        pasos = pasadas(buscar(grande, f["fecha"], mas_dias(f["fecha"], 30)), grande)
        dentro_20 = [p for p in pasos if p["fecha"] <= mas_dias(f["fecha"], 20)]
        principal = primera(dentro_20, 0.98, (0, 60))
        base = {"incendio": f["id"], "lugar": f["lugar"], "ems": f["ems"], "fecha_incendio": f["fecha"],
                "zona": zona, "centro": centro, "tipo": "incendio"}  # fmt: skip
        if principal:
            for escala, pixel in PIXEL_MERCATOR.items():
                consultas.append({**base, "id": f"{f['id']}-{escala}", "escala": escala, "pixel_mercator": pixel,
                                  **encuadre(*centro, pixel), "pasada": principal})  # fmt: skip
        variante = primera(pasos, 0.98, (20, 70))
        if variante and nubladas < 5 and variante != principal:
            nubladas += 1
            consultas.append({**base, "id": f"{f['id']}-24m-nubes", "escala": "24m", "nubes": True,
                              "pixel_mercator": PIXEL_MERCATOR["24m"], **encuadre(*centro, PIXEL_MERCATOR["24m"]),
                              "pasada": variante})  # fmt: skip
        if not principal:
            print("sin pasada para", f["id"], f["lugar"])
    cajas = [box(*z["caja"]) for z in todas]
    negativas = 0
    for nombre, lon, lat, desde in SIN_INCENDIO:
        grande = encuadre(lon, lat, PIXEL_MERCATOR["24m"])["caja"]
        if any(box(*grande).intersects(c) for c in cajas) or negativas == 4:
            continue
        pasos = pasadas(buscar(grande, desde, mas_dias(desde, 30)), grande)
        pasada = primera(pasos, 0.98, (0, 20))
        if not pasada:
            continue
        negativas += 1
        slug = nombre.split(" (")[0].lower().replace(" ", "-").replace("í", "i").replace("é", "e")
        for escala, pixel in PIXEL_MERCATOR.items():
            consultas.append({"id": f"sin-incendio-{slug}-{escala}", "tipo": "sin_incendio", "lugar": nombre,
                              "centro": [lon, lat], "escala": escala, "pixel_mercator": pixel,
                              **encuadre(lon, lat, pixel), "pasada": pasada})  # fmt: skip
    manifiesto = {
        "congelada": "2026-10-15, antes de medir ningún registro",
        "regla": __doc__.split("Regla")[1].split("Uso:")[0].strip(),
        "lado_px": LADO,
        "consultas": consultas,
    }
    (PROTOTIPO / "bateria.json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in consultas:
        p = c["pasada"]
        print(f"{c['id']:42s} {c.get('lugar', '')[:38]:38s} {p['fecha']} {p['satelite'][-2:]} nubes {p['nubes']:5.1f} cob {p['cobertura']:.3f}")
    print(len(consultas), "consultas")


if __name__ == "__main__":
    main()
