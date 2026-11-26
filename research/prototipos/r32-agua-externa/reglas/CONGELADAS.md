# R32: las reglas congeladas

**Congeladas el 15 oct 2026 a las 13:29 (CEST; los relojes del portátil y del minipc coinciden).** Desde aquí no se
cambian. Se congelan antes de medirlas en la batería nueva («lagos») y en el examen: no he medido nada en ninguno de
los dos ni he abierto sus resultados.

## El código exacto

`research/prototipos/r32-agua-externa/reglas/candidatas.py`, función `candidatas()`, las entradas:

| nombre | zona | cómo se aplica |
|---|---|---|
| `gsw_quitar` | `fg.mascara("gsw_max_extent", caso.crs, caso.T, caso.forma)`: JRC Global Surface Water v1.4 max_extent (1984-2021) == 1, vecino más próximo, la carpeta descargada que más cubre la rejilla (`sitio=None`) | `ganchos_quitar_rapido(zona, caso)`, con `MARGEN_M = 0.0` y `LEJOS_FUEGO_M = 500.0` |
| `osm_quitar` | `fg.mascara("osm", caso.crs, caso.T, caso.forma)`: polígonos de agua de OSM (Geofabrik, `gis_osm_water_a_free_1`) sin humedales ni glaciares, regla del centro del píxel | igual |

`ganchos_quitar_rapido(zona, caso)`: `quitar_pixel` = `no_cerrar` = la zona, salvo lo que está a ≤ 500 m del fuego
activo; los metros, en la escala de los filtros de la app (`bandas["scale_m"]`: la real o, sin escala, 60 m/px). Da
la misma máscara que `arnes.ganchos_quitar_en_zona(zona, caso, margen_m=0, lejos_fuego_m=500)` (`test_reglas.py`,
12 pruebas). Las dos son `georreferenciada = True`: solo usan `caso.T` y `caso.crs`.

Los datos: `data/external/r32-agua/fuentes/<sitio>/gsw_max_extent.tif`, `osm.geojson` y `globales.json`. Para otro
sitio se bajan con `../fuentes-globales/fuentes_globales.py --sitio X --caja O S E N` (necesita internet una vez).

## sha256

```
1c7c5496f7eb81faf36648d4e314f7de7435cbd53892a737c5dc511603de8efd  reglas/candidatas.py
8e7f1723c6347da26bbf0622c1ac9b675d7dd74389ef58c63ca28b9ed0c21795  fuentes-globales/fuentes_globales.py
dc91aa2ac919660c84319f4784e8d1e4eeb42361e74efa71d815f95db643aaf6  fuentes-calculadas/fuentes_calculadas.py
2ca10377f10776377d7a90dbe2bfd0f182c31e4fcfb5b8ce41075607fc364e28  arnes/arnes.py
```

(rutas relativas a `research/prototipos/r32-agua-externa/`; los mismos en el portátil y en el minipc).

Medir en «lagos» (minipc, desde `backend/`):
`uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir lagos ../research/prototipos/r32-agua-externa/reglas/candidatas.py salida.jsonl --solo gsw_quitar --solo osm_quitar`
(exacto: los 8 desplazamientos con la cadena).

## Por qué estas dos (lo medido a la hora de congelar)

La puerta: ningún caso con incendio pierde más del 1 % del quemado que la base acierta, tampoco con la zona
desplazada 20 y 40 m. Las cifras, en `resultados/tablas.md`.

- `gsw_quitar`: 0 casos por encima del 1 % en madrid (96 filas con incendio por modo), oficial (76), r16 (22 de 48,
  en marcha) y nubladas (3 de 12, en marcha). Peor sin desplazar 0,32 %; peor desplazada 0,61 % (Toledo,
  oficial-10m, N40). Es la que menos pierde de todas en sierra (0,08 %).
- `osm_quitar`: segunda fuente, global e independiente de GSW (los embalses dibujados llenos). A esa hora, solo sierra
  (diseño: 0,22 %, 117,8 ha de orilla en 7 casos) y madrid a medias (64 de 96 filas, 0 por encima del 1 %, peor
  desplazada 0,21 %). Su puerta en oficial, r16 y nubladas se mide después de congelar (`lanzar.sh g4`). **Si falla
  ahí, queda fuera**, sin tocar el código.

No se congelan:

- `s2_quitar`: falla en madrid, Toledo 1 jul 2019 a 60 m (con escala y sin ella): 1,27 % sin desplazar, 1,56 %
  desplazada 40 m.
- `vaso_quitar` (gsw ∪ osm ∪ mdt): falla en r16, Huelva a 60 m: 1,12 %, 1,32 % desplazada; y desplazada 40 m en
  madrid (Toledo, hasta 1,11 %) y en oficial (Toledo oficial-10m, 1,01 %).
- `mdt_quitar`: sin la puerta completa; es la parte del vaso que más arriesga (sierra 0,44 %).
- Las cinco «_franja»: quitan la mitad de orilla que las «_quitar» y no se midieron desplazadas.
- «Atenuar» (pasar al nivel bajo en vez de quitar) se mide igual que quitar: `s2` y `vaso` atenuadas perderían lo
  mismo del quemado seguro (hasta 1,56 % y 1,32 %), aunque esos píxeles seguirían como posibles.
