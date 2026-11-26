# R32, reglas: las fuentes externas como reglas candidatas

Convierte las fuentes de `../fuentes-globales` y `../fuentes-calculadas` en candidatas del arnés (`../arnes/USO.md`),
las mide en las baterías que ya existen y congela las mejores (`CONGELADAS.md`) antes de la batería nueva y del examen.

## Qué hay

- `candidatas.py`: 10 candidatas, todas situadas con `caso.T` y `caso.crs` (`georreferenciada = True`). Cinco zonas
  (`gsw` = JRC GSW max_extent, `osm`, `mdt` = vaso del MDT, `s2` = agua máxima de Sentinel-2, `vaso` = gsw ∪ osm ∪ mdt)
  × dos formas (`_quitar`: quita lo marcado dentro de la zona a más de 500 m del fuego activo; `_franja`: los tres
  pasos de `orilla_estricta` con la zona como agua). `ganchos_quitar_rapido` = `arnes.ganchos_quitar_en_zona` sin
  distancias en toda la rejilla (misma máscara).
- `medir.py`: `arnes.py medir` con dos atajos: `--sin-desplazar` (cribado) y `--desplazar-peor K` (cota directa de
  la pérdida en los 8 desplazamientos y la cadena en los K peores; ver su docstring).
- `tabla.py`: `resultados/tablas.md` con la tabla del arnés, el formato oficial sin escala y los 40 m.
- `test_reglas.py`: la forma rápida da la misma máscara que la del arnés (12 pruebas).
- `humo.py`: compara, caso a caso, la peor pérdida desplazada exacta (los 8 desplazamientos con la cadena) con la
  de `medir.py --desplazar-peor 2` (`resultados/validacion-cota*.jsonl`).
- `lanzar.sh` (g1…g6: las tandas del minipc; g1, g2, g3 y g4 se cortaron y siguieron en g3, g4 y g6),
  `tiempos.sh` (el coste con `arnes.py tiempo`, portátil) y `coste.py` (leer las zonas de Ávila-Madrid entera y
  preparar los ganchos, a 9930×6141 y 3864×2564).
- `resumen.md`, `CONGELADAS.md` y `resultados/` (jsonl del arnés y `tablas.md`). Los `*-debian.jsonl` se midieron
  en el portátil; el resto, en el minipc.
- `lagos.md` e `informe_lagos.py`: las dos congeladas en la batería «lagos», con el arnés exacto en el minipc.
  - La medida está en `resultados/lagos-congeladas.jsonl`, y la referencia del arnés, en `resultados/lagos-referencia.jsonl`.
  - Las tablas caso a caso, en `resultados/lagos-tablas.md` (`informe_lagos.py tablas`, en las dos máquinas).
  - Dónde pierden, en `resultados/lagos-donde.jsonl` (`informe_lagos.py donde`, solo en el minipc).

## Cómo se ejecuta

Desde `backend/` (en el minipc, antes `export PATH=$HOME/.local/bin:$PATH`):

```bash
R=../research/prototipos/r32-agua-externa/reglas
uv run python $R/medir.py <bateria> $R/resultados/<bateria>-x.jsonl --procesos 2 --desplazar-peor 2 --solo gsw_quitar
uv run python ../research/prototipos/r32-agua-externa/arnes/arnes.py medir <bateria> $R/candidatas.py salida.jsonl  # exacto, 8 desplazamientos
uv run python $R/tabla.py
uv run pytest -q $R/test_reglas.py
```

## Dónde están los datos

- Minipc: todas las baterías y fuentes. Registros en `data/external/r32-agua/reglas/logs/`.
  - «lagos» y `fuentes/touvedo-2025-ventana/` (GSW y OSM de la ventana de 10 m de Touvedo) solo están allí.
  - Sus registros son `lagos-*.log`.
- Portátil: sierra y madrid. Para medir madrid aquí copié del minipc `gsw_max_extent.tif`, `osm.geojson` y
  `globales.json` de sus 8 sitios (24 archivos, 1,1 MB) a `data/external/r32-agua/fuentes/<sitio>/`.
  - Efecto: `arnes._fuentes_agua` usa `gsw_max_extent.tif` cuando falta `gsw_occurrence.tif`. Así, la verdad «cerca
    del agua» de madrid en el portátil pasó a incluir GSW y su caché se rehízo a las 13:23.
  - En el minipc, esa GSW es `gsw_occurrence.tif`. La orilla quitada de madrid se parece entre máquinas, pero no es
    idéntica. La pérdida, sí.
  - Para gsw_quitar, la «orilla» con GSW es circular: mira la columna `scl`.

## Decidido (dime si lo cambio)

- Margen 0 m en «_quitar»: cada 20 m de margen duplica la referencia que cae dentro (diagnóstico de
  fuentes-calculadas). Guarda del fuego activo: 500 m, la de `orilla_estricta`. Radios en la escala de la app
  (`filter_scale_m`, 60 m sin escala), como el arnés.
- Fuentes probadas: las cinco zonas. Fuera, por tiempo: worldcover, hrl, hydrolakes, gdw, geodar, miteco e ign
  (lámina o subconjunto del vaso de gsw ∪ osm ∪ mdt; ver los README de las fuentes).
- La puerta con desplazamientos, en las «_quitar»: gsw, s2 y vaso en todas; osm en todas después de congelar; mdt
  solo en madrid. Las «_franja» solo en sierra, sin desplazar: quitan la mitad. Uso la cota directa de `medir.py` en
  los 8 desplazamientos y la cadena en los 2 peores, porque los 8 con la cadena no caben en el tiempo del jueves
  (unos 40 s por caso). La cota es un mínimo de la pérdida y `peor_perdida_pct` toma el máximo de las dos. Contra la
  exacta coincide en 38 de 40 filas; en las otras 2 se queda 0,13 puntos corta.
- madrid en el portátil (el minipc estaba saturado por R33).
- «Atenuar» se mide como si se quitara (la tarea lo pide así): sus cifras son las de «_quitar». s2 y vaso fallan
  también atenuadas (resumen.md).
- Congeladas solo dos (`CONGELADAS.md`): s2 y vaso fallan la puerta, y mdt y las «_franja» no tenían la puerta completa.
